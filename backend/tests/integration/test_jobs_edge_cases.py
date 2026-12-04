"""Phase 7 edge cases: catching up after downtime, batches within the rate cap, a stock that
stops trading (flag → delist), a ticker change, missing prices, and recompute."""

from datetime import date, datetime
from decimal import Decimal

import pytest

from app import cli
from app.config import Settings
from app.db import repositories as repo
from app.db.models import Week
from app.db.seed import seed_participants
from app.domain.calendar import EASTERN, week_for_anchor
from app.providers.base import DailyBar
from app.providers.fake import FakeProvider
from app.services import admin
from app.services.errors import ConflictError, InvalidInputError
from app.services.fetching import fetch_needed_prices, find_flags, price_needs, reconcile
from app.services.lifecycle import lock_due_weeks, open_first_week
from app.services.results import finalize_due_weeks, recompute_all

W1 = date(2026, 12, 8)  # Tue; trading days 8, 9, 10, 11, 14; locks Mon Dec 7 4 PM ET


def et(month, day, hh, mm=0) -> datetime:
    return datetime(2026, month, day, hh, mm, tzinfo=EASTERN)


def bar(day, o, c, split="1", volume=1000, month=12) -> DailyBar:
    return DailyBar(date(2026, month, day), Decimal(o), Decimal(c), Decimal(split), volume)


def steady(ticker_days, start="10") -> list[DailyBar]:
    """A bar each day, close = open + 1 (so no bar looks stale)."""
    out, price = [], Decimal(start)
    for d in ticker_days:
        out.append(bar(d, price, price + 1))
        price += 1
    return out


@pytest.fixture
def players(db):
    seed_participants(db, Settings(_env_file=None))
    return {p.name: p for p in repo.list_participants(db)}


def stock(db, ticker):
    return repo.add_security(db, ticker=ticker, exchange="NASDAQ", asset_type="Stock")


def week_row(db, anchor=W1, status="locked") -> Week:
    span = week_for_anchor(anchor)
    return repo.add_week(
        db,
        start_date=span.start_date,
        end_date=span.end_date,
        lock_at=span.lock_at,
        month_key=span.month_key,
        status=status,
    )


def pick(db, week, player, security):
    return repo.save_pick(
        db, week_id=week.id, participant_id=player.id, security_id=security.id, at=et(12, 4, 12)
    )


# --- opening and locking ----------------------------------------------------------------------


def test_open_first_week_rules(db):
    with pytest.raises(InvalidInputError) as exc:
        open_first_week(db, W1, et(12, 7, 16))  # its lock has passed
    assert exc.value.code == "week_already_locked"
    week = open_first_week(db, date(2026, 12, 10), et(12, 3, 10))  # any day in the week
    assert (week.start_date, week.status) == (W1, "open")
    with pytest.raises(ConflictError) as exc:
        open_first_week(db, date(2026, 12, 15), et(12, 3, 10))
    assert exc.value.code == "weeks_exist"


def test_lock_catches_up_after_downtime(db, players):
    """Worker down from Dec 4 to Tue Dec 22: three locks passed. Each week is locked and the
    next opened in turn; the two nobody could pick finalize as void."""
    open_first_week(db, W1, et(12, 3, 10))
    pick(db, repo.get_week_by_start(db, W1), players["cole"], stock(db, "ZZZ"))
    result = lock_due_weeks(db, et(12, 22, 12))
    assert [w.start_date.day for w in result.locked] == [8, 15, 22]
    assert [d.day for d in result.opened] == [15, 22, 29]
    assert result.locked[1].missing == ["cole", "jon", "aditya"]
    assert [(w.start_date.day, w.status) for w in repo.list_weeks(db)] == [
        (29, "open"),
        (22, "locked"),
        (15, "locked"),
        (8, "locked"),
    ]
    assert lock_due_weeks(db, et(12, 22, 12)).locked == []  # rerun: nothing

    done = finalize_due_weeks(db, None, et(12, 22, 12))
    assert done.finalized == [(repo.get_week_by_start(db, date(2026, 12, 15)).id, "void")]
    assert done.not_ready[0][1] == "no price for ZZZ on 2026-12-08"  # week 1 waits


# --- fetching ---------------------------------------------------------------------------------


def test_running_picks_first_and_batches(db, players):
    """Held positions from a final week are refreshed after running picks, and a run stops
    at its batch size; the next run carries on."""
    old = week_row(db, date(2026, 12, 1), "final")
    running = week_row(db, W1, "locked")
    days = [1, 2, 3, 4, 7, 8, 9]
    fake = FakeProvider(
        bars={"AAA": steady(days), "BBB": steady(days), "ZZZ": steady(days), "YYY": steady(days)}
    )
    pick(db, old, players["cole"], stock(db, "AAA"))
    pick(db, old, players["jon"], stock(db, "BBB"))
    pick(db, running, players["cole"], stock(db, "ZZZ"))
    pick(db, running, players["jon"], stock(db, "YYY"))

    needs = price_needs(db)
    assert [(n.security.ticker, n.first.day, n.running) for n in needs] == [
        ("YYY", 8, True),
        ("ZZZ", 8, True),
        ("AAA", 1, False),
        ("BBB", 1, False),
    ]
    first = fetch_needed_prices(db, fake, et(12, 9, 18), max_requests=3)
    assert first.fetched == ["YYY", "ZZZ", "AAA"]
    assert first.left == 1
    second = fetch_needed_prices(db, fake, et(12, 9, 19), max_requests=3)
    assert (second.fetched, second.up_to_date, second.left) == (["BBB"], 3, 0)
    assert fake.calls[-1] == ("daily_bars", "BBB", "2026-12-01", "2026-12-09")


def test_no_price_asked_for_before_the_close(db, players):
    running = week_row(db, W1)
    pick(db, running, players["cole"], stock(db, "ZZZ"))
    fake = FakeProvider(bars={"ZZZ": steady([8])})
    result = fetch_needed_prices(db, fake, et(12, 8, 15, 59))
    assert (result.requests, result.up_to_date) == (0, 1)


def test_rate_cap_stops_the_run_and_keeps_what_was_fetched(db, players):
    from app.providers.base import RateLimitedError

    class Capped(FakeProvider):
        def daily_bars(self, ticker, first, last):
            if ticker == "ZZZ":
                raise RateLimitedError("hourly cap", retry_after=60)
            return super().daily_bars(ticker, first, last)

    running = week_row(db, W1)
    pick(db, running, players["cole"], stock(db, "YYY"))
    pick(db, running, players["jon"], stock(db, "ZZZ"))
    result = fetch_needed_prices(db, Capped(bars={"YYY": steady([8])}), et(12, 8, 18))
    assert (result.fetched, result.left) == (["YYY"], 1)
    assert len(repo.get_prices(db, repo.get_active_security(db, "YYY").id, W1, W1)) == 1


# --- a stock that stops trading ---------------------------------------------------------------


def test_stopped_stock_is_flagged_then_delisted(db, players, capsys):
    """ZZZ last trades Wed Dec 9 (close 105). Tiingo then sends one stale bar (Dec 10:
    volume 0, repeats 105) and nothing after. Reconcile flags it on Dec 11, the second
    failing day; Cole delists it; the week ends ZZZ at Dec 9's close."""
    running = week_row(db, W1)
    zzz, aaa = stock(db, "ZZZ"), stock(db, "AAA")
    pick(db, running, players["cole"], zzz)
    pick(db, running, players["jon"], aaa)
    fake = FakeProvider(
        bars={
            "ZZZ": [bar(8, "100", "102"), bar(9, "102", "105"), bar(10, "105", "105", volume=0)],
            "AAA": steady([8, 9, 10, 11, 14], start="50"),
        }
    )
    for day in (8, 9, 10):
        result = reconcile(db, fake, et(12, day, 18, 30))
        assert result.flags == []
    result = reconcile(db, fake, et(12, 11, 18, 30))
    assert [(f.ticker, f.days, f.reason) for f in result.flags] == [
        ("ZZZ", (date(2026, 12, 10), date(2026, 12, 11)), "did not trade")
    ]
    assert cli.main(["flags"], session=db, provider=fake, now=et(12, 11, 19)) == 0
    assert "ZZZ: did not trade on 2026-12-10 and 2026-12-11" in capsys.readouterr().out

    # Finalize can't run without Dec 11 and 14 for ZZZ: the week waits.
    fetch_needed_prices(db, fake, et(12, 14, 18))
    assert finalize_due_weeks(db, fake, et(12, 14, 19)).not_ready

    assert cli.main(["delist", "zzz", "2026-12-09"], session=db, provider=fake) == 0
    assert "ZZZ delisted after 2026-12-09 at 105.0000" in capsys.readouterr().out
    assert find_flags(db, fake, et(12, 14, 19)) == []

    done = finalize_due_weeks(db, fake, et(12, 14, 19))
    assert done.finalized == [(running.id, "final")]
    rows = {r.participant_id: r for r in repo.list_week_results(db, running.id)}
    cole = rows[players["cole"].id]
    assert (cole.end_price, cole.return_pct) == (Decimal("105.0000"), Decimal("0.05000000"))
    # AAA: open 50 on Dec 8, close 55 on Dec 14 → +10%, the winner.
    assert rows[players["jon"].id].is_winner


def test_ticker_not_found_is_flagged(db, players):
    running = week_row(db, W1)
    pick(db, running, players["cole"], stock(db, "GONE"))
    fake = FakeProvider(listings=[])
    result = reconcile(db, fake, et(12, 10, 18, 30))
    assert result.fetch.failed == ["GONE: not found"]
    assert [f.reason for f in result.flags] == ["not found at the provider"]


def test_pick_stopped_before_the_week_counts_as_missed(db, players):
    """Delisted after Fri Dec 4, before the week's first day; Cole never picked again."""
    zzz, aaa = stock(db, "ZZZ"), stock(db, "AAA")
    fake = FakeProvider(bars={"ZZZ": [bar(4, "9", "10")], "AAA": steady([8, 9, 10, 11, 14])})
    open_week = week_row(db, W1, "open")
    pick(db, open_week, players["cole"], zzz)
    pick(db, open_week, players["jon"], aaa)
    done = admin.delist_ticker(db, fake, "ZZZ", date(2026, 12, 4))
    assert done.must_repick == [(open_week.id, "cole")]

    lock_due_weeks(db, et(12, 7, 16))
    fetch_needed_prices(db, fake, et(12, 14, 18))
    assert finalize_due_weeks(db, fake, et(12, 14, 19)).finalized == [(open_week.id, "final")]
    rows = {r.participant_id: r for r in repo.list_week_results(db, open_week.id)}
    assert rows[players["cole"].id].missed
    assert rows[players["cole"].id].effective_return_pct == rows[players["jon"].id].return_pct


def test_delist_needs_a_trading_day_and_a_price(db):
    stock(db, "ZZZ")
    fake = FakeProvider(bars={"ZZZ": []})
    with pytest.raises(InvalidInputError, match="not an NYSE trading day"):
        admin.delist_ticker(db, fake, "ZZZ", date(2026, 12, 5))
    with pytest.raises(InvalidInputError) as exc:
        admin.delist_ticker(db, fake, "ZZZ", date(2026, 12, 4))
    assert exc.value.code == "no_price"


# --- a ticker change --------------------------------------------------------------------------


def test_renamed_ticker_keeps_its_position(db, players):
    """OLD becomes NEW after Dec 9. Days already stored stay on OLD; later days are fetched
    under NEW; the week is scored across both."""
    running = week_row(db, W1)
    old = stock(db, "OLD")
    pick(db, running, players["cole"], old)
    fake = FakeProvider(
        bars={
            "OLD": [bar(8, "20", "21"), bar(9, "21", "22")],
            "NEW": [bar(d, "22", "23") for d in (8, 9, 10, 11)] + [bar(14, "23", "25")],
        }
    )
    fetch_needed_prices(db, fake, et(12, 9, 18))
    new = admin.rename_ticker(db, "old", "NEW")
    assert (old.status, old.successor_id, new.ticker) == ("renamed", new.id, "NEW")
    assert [n.security.ticker for n in price_needs(db)] == ["NEW"]

    fetch_needed_prices(db, fake, et(12, 14, 18))
    assert fake.calls[-1] == ("daily_bars", "NEW", "2026-12-10", "2026-12-14")
    finalize_due_weeks(db, fake, et(12, 14, 19))
    (row,) = [r for r in repo.list_week_results(db, running.id) if not r.missed]
    assert (row.start_price, row.end_price, row.return_pct) == (
        Decimal("20.0000"),
        Decimal("25.0000"),
        Decimal("0.25000000"),
    )
    with pytest.raises(Exception, match="No active stock with ticker OLD"):
        admin.rename_ticker(db, "OLD", "NEW")


# --- recompute and refetch --------------------------------------------------------------------


def test_refetch_then_recompute_applies_a_corrected_price(db, players, capsys):
    running = week_row(db, W1)
    pick(db, running, players["cole"], stock(db, "AAA"))
    pick(db, running, players["jon"], stock(db, "BBB"))
    fake = FakeProvider(
        bars={
            "AAA": steady([8, 9, 10, 11, 14], start="10"),  # 10 → 15: +50%
            "BBB": steady([8, 9, 10, 11, 14], start="20"),  # 20 → 25: +25%
        }
    )
    finalize_due_weeks(db, fake, et(12, 14, 19))
    assert recompute_all(db).changed == []

    # Tiingo corrects BBB's last close to 40: BBB now wins.
    fake._bars["BBB"][-1] = bar(14, "24", "40")
    args = ["refetch", "BBB", "2026-12-14"]
    assert cli.main(args, session=db, provider=fake, now=et(12, 15, 9)) == 0
    assert "1 bar(s) stored for BBB" in capsys.readouterr().out
    assert recompute_all(db).changed == [running.id]
    winners = [r.participant_id for r in repo.list_week_results(db, running.id) if r.is_winner]
    assert winners == [players["jon"].id]
    assert recompute_all(db).changed == []


# --- cli --------------------------------------------------------------------------------------


def test_cli_reports_errors(db, capsys):
    fake = FakeProvider()
    assert cli.main(["delist", "NOPE", "2026-12-04"], session=db, provider=fake) == 1
    assert "error unknown_ticker" in capsys.readouterr().err
    assert cli.main(["weeks"], session=db, provider=fake) == 0
    assert "no weeks yet" in capsys.readouterr().out
    assert cli.main(["run", "lock_week"], session=db, provider=fake, now=et(12, 3, 9)) == 0
    assert "nothing to lock" in capsys.readouterr().out


def test_cli_now_is_dev_only(db, capsys, monkeypatch):
    from app.config import get_settings

    fake = FakeProvider()
    args = ["--now", "2026-12-07T16:00-05:00", "run", "lock_week"]
    monkeypatch.setenv("ENV", "prod")
    get_settings.cache_clear()
    try:
        assert cli.main(args, session=db, provider=fake) == 2
        assert "only works with ENV=dev" in capsys.readouterr().err
        monkeypatch.setenv("ENV", "dev")
        get_settings.cache_clear()
        open_first_week(db, W1, et(12, 3, 10))
        assert cli.main(args, session=db, provider=fake) == 0
        assert "locked week" in capsys.readouterr().out
    finally:
        get_settings.cache_clear()
