"""The Wheel (context/WHEEL_PLAN.md W1): the spin, its 5-day check, scoring its week, the CLI,
and that the game's own results never depend on it.

Week 1: Tue 2026-12-08 .. Mon 2026-12-14 (trading days 8, 9, 10, 11, 14); locks Mon Dec 7,
4:00 PM ET. The 5-day check covers the trading days before the lock day: Nov 30 .. Dec 4.
"""

from datetime import date, datetime
from decimal import Decimal
from random import Random

import pytest

from app import cli
from app.config import Settings
from app.db import repositories as repo
from app.db.models import Security, Week
from app.db.seed import seed_participants
from app.domain.calendar import EASTERN, week_for_anchor
from app.jobs.runner import run_job
from app.providers.base import DailyBar, RateLimitedError
from app.providers.fake import FakeProvider, _listing
from app.services import admin, wheel
from app.services.errors import ConflictError, NotFoundError
from app.services.fetching import price_needs
from app.services.live import running_securities
from app.services.results import finalize_due_weeks

W1 = date(2026, 12, 8)
CHECK = [(11, 30), (12, 1), (12, 2), (12, 3), (12, 4)]  # (month, day) before the lock day
WEEK = [(12, 8), (12, 9), (12, 10), (12, 11), (12, 14)]


def et(month, day, hh, mm=0) -> datetime:
    return datetime(2026, month, day, hh, mm, tzinfo=EASTERN)


def bar(month, day, o, c, volume=1000, split="1") -> DailyBar:
    return DailyBar(date(2026, month, day), Decimal(o), Decimal(c), Decimal(split), volume)


def flat(days, price="10", volume=1000) -> list[DailyBar]:
    return [bar(m, d, price, price, volume) for m, d in days]


class Always(Random):
    """A wheel that lands on the given tickers in order (then the lowest id left)."""

    def __init__(self, session, *tickers):
        super().__init__()
        self.session, self.tickers = session, list(tickers)

    def choice(self, seq):
        while self.tickers:
            sec = repo.get_active_security(self.session, self.tickers.pop(0))
            if sec is not None and sec.id in seq:
                return sec.id
        return seq[0]


@pytest.fixture
def players(db):
    seed_participants(db, Settings(_env_file=None))
    return {p.name: p for p in repo.list_participants(db)}


def stock(db, ticker) -> Security:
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


def provider(**bars) -> FakeProvider:
    return FakeProvider(bars=bars, listings=[_listing(t) for t in bars])


def requests(fake) -> list[str]:
    return [c[1] for c in fake.calls if c[0] == "daily_bars"]


# --- the spin -------------------------------------------------------------------------------


def test_check_window_is_the_five_trading_days_before_the_lock_day(db):
    week = week_row(db)
    assert wheel.check_window(week) == tuple(date(2026, m, d) for m, d in CHECK)
    # Thanksgiving week: locks Mon Nov 30; Thu Nov 26 was a holiday.
    thanksgiving = week_row(db, anchor=date(2026, 12, 1))
    assert wheel.check_window(thanksgiving) == (
        date(2026, 11, 20),
        date(2026, 11, 23),
        date(2026, 11, 24),
        date(2026, 11, 25),
        date(2026, 11, 27),
    )


def test_pool_is_every_pickable_stock_minus_the_weeks_picks(db, players):
    week = week_row(db)
    aapl, msft, nvda, gone = (stock(db, t) for t in ("AAPL", "MSFT", "NVDA", "GONE"))
    old = stock(db, "OLD")
    admin.rename_ticker(db, "OLD", "NEW")  # OLD is renamed; NEW is active
    new = repo.get_active_security(db, "NEW")
    gone.last_trade_date, gone.final_price = date(2026, 12, 1), Decimal("5")
    pick(db, week, players["cole"], aapl)
    pick(db, week, players["jon"], old)  # picked under its old ticker: NEW is taken too
    db.flush()
    assert wheel.spin_pool(db, week) == [msft.id, nvda.id]
    assert new.id not in wheel.spin_pool(db, week)


def test_spin_after_the_lock_and_only_once(db, players):
    week = week_row(db)
    stock(db, "NVDA")
    fake = provider(NVDA=flat(CHECK))
    result = wheel.spin_due_weeks(db, fake, et(12, 7, 16, 5), Random(3))
    assert str(result) == f"week {week.id}: the Wheel landed on NVDA"
    row = repo.get_wheel_pick(db, week.id)
    assert (row.pool_size, row.tries, row.return_pct) == (1, 1, None)
    assert requests(fake) == ["NVDA"]
    # Again: nothing to do, nothing asked.
    assert wheel.spin_due_weeks(db, fake, et(12, 7, 17, 5), Random(3)) is None
    assert requests(fake) == ["NVDA"]


def test_open_and_final_weeks_are_not_spun_by_the_job(db):
    week_row(db, status="open")
    week_row(db, anchor=date(2026, 12, 1), status="final")
    stock(db, "NVDA")
    fake = provider(NVDA=flat(CHECK))
    assert wheel.spin_due_weeks(db, fake, et(12, 7, 16, 5), Random()) is None
    assert fake.calls == []


@pytest.mark.parametrize(
    "bars",
    [
        flat(CHECK[1:]),  # no bar on Nov 30
        flat(CHECK[:2]) + flat(CHECK[2:3], volume=0) + flat(CHECK[3:]),  # no trades Dec 2
    ],
    ids=["missing-day", "no-volume"],
)
def test_a_stock_that_didnt_trade_every_day_is_spun_again(db, bars):
    week = week_row(db)
    stock(db, "THIN")
    stock(db, "GOOD")
    fake = provider(THIN=bars, GOOD=flat(CHECK))
    result = wheel.spin_due_weeks(db, fake, et(12, 7, 16, 5), Always(db, "THIN", "GOOD"))
    assert result.spun == [(week.id, "GOOD")]
    assert repo.get_wheel_pick(db, week.id).tries == 2
    assert requests(fake) == ["THIN", "GOOD"]


def test_an_unknown_ticker_is_spun_again(db):
    week = week_row(db)
    stock(db, "LOST")  # in securities, unknown to the provider
    stock(db, "GOOD")
    fake = provider(GOOD=flat(CHECK))
    result = wheel.spin_due_weeks(db, fake, et(12, 7, 16, 5), Always(db, "LOST", "GOOD"))
    assert result.spun == [(week.id, "GOOD")]


def test_gives_up_after_five_tries_and_retries_next_run(db):
    week = week_row(db)
    for i in range(6):
        stock(db, f"T{i}")
    fake = provider(**{f"T{i}": flat(CHECK[1:]) for i in range(6)})  # none traded Nov 30
    result = wheel.spin_due_weeks(db, fake, et(12, 7, 16, 5), Random(0))
    assert result.not_spun == [
        (week.id, f"{wheel.MAX_TRIES} draws in a row hadn't traded every day before the lock")
    ]
    assert len(requests(fake)) == wheel.MAX_TRIES
    assert repo.get_wheel_pick(db, week.id) is None


def test_provider_trouble_saves_nothing_and_stops_the_run(db):
    week = week_row(db)
    week_row(db, anchor=date(2026, 12, 15))
    stock(db, "NVDA")

    class Limited(FakeProvider):
        def daily_bars(self, ticker, first, last):
            self.calls.append(("daily_bars", ticker))
            raise RateLimitedError("hourly cap", retry_after=60)

    fake = Limited(listings=[_listing("NVDA")])
    result = wheel.spin_due_weeks(db, fake, et(12, 14, 16, 5), Random())
    assert [w for w, _ in result.not_spun] == [week.id]  # the second week isn't tried
    assert len(fake.calls) == 1
    assert repo.list_wheel_picks(db) == []


def test_nothing_left_to_spin(db, players):
    week = week_row(db)
    pick(db, week, players["cole"], stock(db, "AAPL"))
    result = wheel.spin_due_weeks(db, provider(), et(12, 7, 16, 5), Random())
    assert result.not_spun == [(week.id, "no stock to spin from")]


# --- the Wheel's result ---------------------------------------------------------------------


def spun_week(db, ticker, week_bars, status="locked"):
    week = week_row(db, status=status)
    sec = stock(db, ticker)
    fake = provider(**{ticker: flat(CHECK) + week_bars})
    row = wheel.spin_by_hand(db, fake, week.id, et(12, 7, 16, 5), Random())
    return week, sec, row, fake


def test_scored_once_the_week_is_final_never_before(db, players):
    week, sec, row, fake = spun_week(
        db,
        "NVDA",
        [bar(12, 8, "50", "51"), *flat(WEEK[1:4], "52"), bar(12, 14, "51", "26", split="2")],
    )
    # Locked: the job has nothing to do.
    assert wheel.score_wheel(db, fake, et(12, 14, 19, 10)) is None
    # The game's week goes final without any thought for the Wheel.
    pick(db, week, players["cole"], stock(db, "AAPL"))
    db.flush()
    aapl_bars = provider(AAPL=flat(WEEK, "100"))
    assert finalize_due_weeks(db, aapl_bars, et(12, 14, 19)).finalized == [(week.id, "final")]
    assert row.return_pct is None
    # Then the Wheel: fetches its week, 26 × 2 (split on Dec 14) / 50 − 1 = +4%.
    result = wheel.score_wheel(db, fake, et(12, 14, 19, 10))
    assert str(result) == f"week {week.id}: the Wheel returned 0.04000000"
    assert (row.start_price, row.end_price) == (Decimal("50"), Decimal("26"))
    assert wheel.score_wheel(db, fake, et(12, 14, 20, 10)) is None  # done, idempotent


def test_a_missing_price_waits_for_the_next_run(db):
    week, sec, row, fake = spun_week(db, "NVDA", flat(WEEK[:4]), status="locked")
    week.status = "final"
    db.flush()
    result = wheel.score_wheel(db, fake, et(12, 14, 19, 10))
    assert result.not_ready == [(week.id, "no price for NVDA on 2026-12-14")]
    assert row.return_pct is None


def test_void_week_still_records_the_wheel(db):
    week, sec, row, fake = spun_week(db, "NVDA", flat(WEEK, "20"))
    week.status = "void"  # all three players missed
    db.flush()
    assert wheel.score_wheel(db, fake, et(12, 14, 19, 10)).scored == [(week.id, "0.00000000")]
    assert row.return_pct == 0


def test_stock_stopping_mid_week_ends_at_its_last_close(db):
    week, sec, row, fake = spun_week(db, "GONE", [bar(12, 8, "10", "11"), bar(12, 9, "11", "12")])
    sec.last_trade_date, sec.final_price = date(2026, 12, 9), Decimal("12")
    week.status = "final"
    db.flush()
    wheel.score_wheel(db, fake, et(12, 14, 19, 10))
    assert (row.end_price, row.return_pct) == (Decimal("12"), Decimal("0.20000000"))


def test_stock_stopping_before_the_week_sits_it_out(db):
    week, sec, row, fake = spun_week(db, "GONE", [])
    sec.last_trade_date, sec.final_price = date(2026, 12, 7), Decimal("10")
    week.status = "final"
    db.flush()
    assert wheel.score_wheel(db, fake, et(12, 14, 19, 10)) is None
    assert row.return_pct is None
    assert wheel.rescore_all(db).changed == []


def test_rescore_rebuilds_from_stored_prices(db):
    week, sec, row, fake = spun_week(db, "NVDA", flat(WEEK, "20"))
    week.status = "final"
    db.flush()
    wheel.score_wheel(db, fake, et(12, 14, 19, 10))
    row.return_pct, row.start_price, row.end_price = Decimal("0.5"), Decimal("1"), Decimal("1")
    db.flush()
    calls = len(fake.calls)
    result = wheel.rescore_all(db)
    assert (result.weeks, result.changed) == (1, [week.id])
    assert row.return_pct == 0
    assert len(fake.calls) == calls  # stored prices only


# --- prices and live quotes -----------------------------------------------------------------


def test_the_wheels_stocks_get_prices_and_live_quotes(db):
    running, sec, _, _ = spun_week(db, "NVDA", [])
    needs = {n.security.ticker: n for n in price_needs(db)}
    assert (needs["NVDA"].first, needs["NVDA"].running) == (W1, True)
    assert [s.ticker for s in running_securities(db, et(12, 9, 11))] == ["NVDA"]
    running.status = "void"  # held forever, like a pick
    db.flush()
    assert needs["NVDA"].first == price_needs(db)[0].first
    assert price_needs(db)[0].running is False
    assert running_securities(db, et(12, 9, 11)) == []


# --- by hand --------------------------------------------------------------------------------


def test_cli_spins_a_week_the_job_missed(db, capsys, monkeypatch):
    week = week_row(db, status="final")
    stock(db, "NVDA")
    fake = provider(NVDA=flat(CHECK) + flat(WEEK, "30"))
    monkeypatch.setattr(wheel, "RNG", Random(5))
    assert cli.main(["spin", str(week.id)], session=db, provider=fake) == 0
    assert f"week {week.id}: the Wheel landed on NVDA (1 of 1, try 1)" in capsys.readouterr().out
    assert cli.main(["spin", str(week.id)], session=db, provider=fake) == 1
    assert "error already_spun" in capsys.readouterr().err
    # score_wheel (job) picks it up.
    result = run_job("score_wheel", session=db, provider=fake, now=et(12, 14, 20, 10))
    assert result.scored == [(week.id, "0.00000000")]


def test_spin_by_hand_refusals(db):
    with pytest.raises(NotFoundError):
        wheel.spin_by_hand(db, provider(), 999, et(12, 7, 16))
    open_week = week_row(db, status="open")
    with pytest.raises(ConflictError) as exc:
        wheel.spin_by_hand(db, provider(), open_week.id, et(12, 7, 16))
    assert exc.value.code == "week_not_locked"
    locked = week_row(db, anchor=date(2026, 12, 15))
    stock(db, "THIN")
    with pytest.raises(ConflictError) as exc:
        wheel.spin_by_hand(db, provider(THIN=[]), locked.id, et(12, 14, 16))
    assert exc.value.code == "spin_failed"
