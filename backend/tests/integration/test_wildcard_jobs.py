"""The Wildcard WC1 (context/WILDCARD_PLAN.md): the draw, re-rolls, scoring, points, and
that the game never waits for it or changes because of it.

Week 1: Tue 2026-12-08 .. Mon 2026-12-14 (trading days 8, 9, 10, 11, 14); picks lock
Mon Dec 7, 4:00 PM ET. The draw happens while the week takes picks (before the lock).

Hand-checked week (the "Done when" test):
- Regular: Cole AAPL 100 → 110 (+10%), Jon MSFT 100 → 105 (+5%), Aditya NVDA 100 → 98 (−2%).
- Wildcard "Four-letter tickers": Cole AMZN 50 → 55 (+10%, wager 5), Jon GOOG 20 → 21
  (+5%, wager 3), Aditya META 10 → 9.5 (−5%, wager 2).
  Places 1, 2, 3 → Cole +5, Jon 0, Aditya −2.
"""

from datetime import date, datetime
from decimal import Decimal
from random import Random
from string import ascii_uppercase

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app import cli
from app.config import Settings
from app.db import repositories as repo
from app.db.models import (
    DailyPrice,
    LiveQuote,
    Security,
    Week,
    WeekResult,
    WheelPick,
    WildcardPick,
    WildcardRule,
)
from app.db.seed import seed_participants
from app.domain import wildcard as wc
from app.domain.calendar import EASTERN, week_for_anchor
from app.jobs.runner import JOBS, run_job
from app.providers.base import DailyBar
from app.providers.fake import FakeProvider, _listing
from app.services import wheel, wildcard
from app.services.errors import ConflictError, NotFoundError
from app.services.fetching import price_needs
from app.services.live import running_securities
from app.services.results import finalize_due_weeks, recompute_all

W1 = date(2026, 12, 8)
LETTERS = ascii_uppercase
WEEK = [(12, 8), (12, 9), (12, 10), (12, 11), (12, 14)]
TICKER_KINDS = {wc.TICKER_STARTS, wc.TICKER_LENGTH}


def et(month, day, hh=12, mm=0) -> datetime:
    return datetime(2026, month, day, hh, mm, tzinfo=EASTERN)


def week_bars(open_, close) -> list[DailyBar]:
    """Flat at `open_` all week, closing at `close` on the last day."""
    o, c = Decimal(open_), Decimal(close)
    return [
        DailyBar(date(2026, m, d), o, c if (m, d) == WEEK[-1] else o, Decimal(1), 1000)
        for m, d in WEEK
    ]


BARS = {
    "AAPL": week_bars("100", "110"),
    "MSFT": week_bars("100", "105"),
    "NVDA": week_bars("100", "98"),
    "AMZN": week_bars("50", "55"),
    "GOOG": week_bars("20", "21"),
    "META": week_bars("10", "9.5"),
}


def universe(length=4, n=150) -> list[str]:
    """`n` made-up tickers of one length with first letters spread out, so the only ticker
    rule with at least 150 stocks is the length rule."""
    return [f"{LETTERS[i % 26]}{LETTERS[i // 26]}{'Z' * (length - 2)}" for i in range(n)]


@pytest.fixture
def players(db):
    seed_participants(db, Settings(_env_file=None))
    return {p.name: p for p in repo.list_participants(db)}


@pytest.fixture(autouse=True)
def predictable(monkeypatch):
    monkeypatch.setattr(wildcard, "RNG", Random(1))
    monkeypatch.setattr(wheel, "RNG", Random(1))
    # No Finnhub key, whatever the developer's .env says (WC-D15).
    monkeypatch.setattr(wildcard, "get_settings", lambda: Settings(_env_file=None))


def stock(db, ticker) -> Security:
    return repo.add_security(db, ticker=ticker, exchange="NASDAQ", asset_type="Stock")


def stocks(db, tickers):
    return {t: stock(db, t) for t in tickers}


def week_row(db, anchor=W1, status="open") -> Week:
    span = week_for_anchor(anchor)
    return repo.add_week(
        db,
        start_date=span.start_date,
        end_date=span.end_date,
        lock_at=span.lock_at,
        month_key=span.month_key,
        status=status,
    )


def rule(db, week, r: wc.Rule, at=None) -> WildcardRule:
    return repo.save_wildcard_rule(
        db, week_id=week.id, kind=r.kind, params=dict(r.params), label=r.label, at=at or et(12, 4)
    )


def pick(db, week, player, security):
    return repo.save_pick(
        db, week_id=week.id, participant_id=player.id, security_id=security.id, at=et(12, 4, 12)
    )


def wild(db, week, player, security, wager):
    return repo.save_wildcard_pick(
        db,
        week_id=week.id,
        participant_id=player.id,
        security_id=security.id,
        wager=wager,
        check=None,
        at=et(12, 4, 12),
    )


def provider(tickers=(), **extra) -> FakeProvider:
    bars = {**BARS, **extra}
    return FakeProvider(bars=bars, listings=[_listing(t) for t in {*bars, *tickers}])


def requests(fake) -> list[str]:
    return [c[1] for c in fake.calls if c[0] == "daily_bars"]


# --- the draw -------------------------------------------------------------------------------


def test_the_week_taking_picks_is_drawn_once(db):
    stocks(db, universe())
    week = week_row(db)
    result = wildcard.draw_due_weeks(db, et(12, 4, 12), finnhub=False, rng=Random(3))
    assert str(result) == f"week {week.id}: the Wildcard is “Four-letter tickers”"
    row = repo.get_wildcard_rule(db, week.id)
    assert (row.kind, row.params, row.drawn_at) == (wc.TICKER_LENGTH, {"length": 4}, et(12, 4, 12))
    assert wildcard.draw_due_weeks(db, et(12, 4, 13), finnhub=False) is None


def test_locked_final_and_past_lock_weeks_are_not_drawn(db):
    stocks(db, universe())
    week_row(db, status="locked")
    week_row(db, anchor=date(2026, 12, 1), status="final")
    late = week_row(db, anchor=date(2026, 12, 15))  # open, but its lock (Dec 14) has passed
    assert wildcard.draw_due_weeks(db, et(12, 14, 16, 5), finnhub=False) is None
    assert repo.get_wildcard_rule(db, late.id) is None


def test_never_last_weeks_kind(db):
    stocks(db, universe(4) + universe(3, 150))
    before = week_row(db, anchor=date(2026, 12, 1), status="final")
    rule(db, before, wc.market_cap_rule("under_2b"))
    week = week_row(db)
    kinds = set()
    for seed in range(40):
        wildcard.draw_week(db, week, et(12, 4), finnhub=True, rng=Random(seed))
        kinds.add(repo.get_wildcard_rule(db, week.id).kind)
    assert kinds == {wc.TICKER_LENGTH, wc.SECTOR}  # no market_cap; no letter has 150 stocks


def test_without_finnhub_only_ticker_rules(db):
    stocks(db, universe(4) + universe(3))
    week = week_row(db)
    for seed in range(30):
        wildcard.draw_week(db, week, et(12, 4), finnhub=False, rng=Random(seed))
        assert repo.get_wildcard_rule(db, week.id).kind in TICKER_KINDS


def test_the_job_draws_ticker_rules_without_a_finnhub_key(db):
    stocks(db, universe())
    week = week_row(db)
    result = run_job("draw_wildcard", session=db, provider=provider(), now=et(12, 4, 12))
    assert result.drawn == [(week.id, "Four-letter tickers")]


def test_a_letter_needs_150_stocks(db):
    stocks(db, [f"Q{a}{b}" for a in LETTERS for b in LETTERS[:6]][:149])  # 149 three-letter Qs
    week = week_row(db)
    result = wildcard.draw_due_weeks(db, et(12, 4), finnhub=False)
    assert result.not_drawn == [(week.id, "no rule to draw from")]
    stock(db, "QZZ")
    result = wildcard.draw_due_weeks(db, et(12, 4), finnhub=False, rng=Random(2))
    assert repo.get_wildcard_rule(db, week.id).label in {
        "Tickers starting with Q",
        "Three-letter tickers",
    }


def test_stopped_and_renamed_stocks_dont_count_toward_the_floor(db):
    tickers = universe()
    stocks(db, tickers)
    week_row(db)
    gone = repo.get_active_security(db, tickers[0])
    gone.last_trade_date = date(2026, 12, 1)
    db.flush()
    assert wildcard.draw_due_weeks(db, et(12, 4), finnhub=False).not_drawn


# --- re-rolls -------------------------------------------------------------------------------


def test_reroll_draws_a_different_rule(db):
    stocks(db, universe(4) + universe(3))
    week = week_row(db)
    first = rule(db, week, wc.ticker_length_rule(4))
    row = wildcard.reroll(db, week.id, et(12, 5), finnhub=False, rng=Random(1))
    assert row is first  # same row, replaced
    assert (row.label, row.drawn_at) == ("Three-letter tickers", et(12, 5))


def test_reroll_refusals(db, players):
    s = stocks(db, ["AMZN", *universe()])
    with pytest.raises(NotFoundError):
        wildcard.reroll(db, 999, et(12, 4), finnhub=False)
    week = week_row(db)
    rule(db, week, wc.ticker_length_rule(4))
    with pytest.raises(ConflictError) as exc:
        wildcard.reroll(db, week.id, et(12, 7, 16), finnhub=False)
    assert exc.value.code == "pick_locked"
    wild(db, week, players["cole"], s["AMZN"], 2)
    with pytest.raises(ConflictError) as exc:
        wildcard.reroll(db, week.id, et(12, 4), finnhub=False)
    assert exc.value.code == "wildcard_has_picks"


def test_cli_reroll(db, capsys, monkeypatch):
    stocks(db, universe(4) + universe(3))
    week = week_row(db)
    rule(db, week, wc.ticker_length_rule(4))
    code = cli.main(
        ["wildcard", "reroll", str(week.id)], session=db, provider=provider(), now=et(12, 4)
    )
    assert code == 0
    assert capsys.readouterr().out.strip() == (
        f"week {week.id}: the Wildcard is now “Three-letter tickers”"
    )
    assert cli.main(["wildcard", "reroll", "999"], session=db, provider=provider()) == 1


# --- picks in the database ------------------------------------------------------------------


def test_wildcard_pick_history_and_constraints(db, players):
    s = stocks(db, ["AMZN", "GOOG", "META"])
    week = week_row(db)
    rule(db, week, wc.ticker_length_rule(4))
    cole = players["cole"]
    first = wild(db, week, cole, s["AMZN"], 2)
    assert wild(db, week, cole, s["AMZN"], 2) is first  # no change, no history
    wild(db, week, cole, s["AMZN"], 5)
    wild(db, week, cole, s["GOOG"], 5)
    history = repo.list_wildcard_pick_history(db, first.id)
    assert [(h.old_wager, h.new_wager) for h in history] == [(None, 2), (2, 5), (5, 5)]
    assert history[-1].new_security_id == s["GOOG"].id
    with pytest.raises(IntegrityError), db.begin_nested():
        wild(db, week, players["jon"], s["GOOG"], 1)  # taken for the Wildcard
    with pytest.raises(IntegrityError), db.begin_nested():
        wild(db, week, players["jon"], s["META"], 6)  # wager out of range


def test_no_wildcard_pick_without_a_rule(db, players):
    s = stocks(db, ["AMZN"])
    week = week_row(db)
    with pytest.raises(IntegrityError), db.begin_nested():
        wild(db, week, players["cole"], s["AMZN"], 1)


# --- the full week ("Done when") ------------------------------------------------------------


def play(db, players, *, with_wildcard: bool):
    """Draw → picks → lock → prices → finalize → score, by the jobs, at their times.
    Returns the game's week_results and the Wildcard's points."""
    s = stocks(db, [*BARS, *universe()])
    fake = provider(universe())
    week = week_row(db)
    if with_wildcard:
        drawn = run_job("draw_wildcard", session=db, provider=fake, now=et(12, 4, 12))
        assert drawn.drawn == [(week.id, "Four-letter tickers")]
    for name, regular, wildcard_ticker, wager in (
        ("cole", "AAPL", "AMZN", 5),
        ("jon", "MSFT", "GOOG", 3),
        ("aditya", "NVDA", "META", 2),
    ):
        pick(db, week, players[name], s[regular])
        if with_wildcard:
            wild(db, week, players[name], s[wildcard_ticker], wager)
    run_job("lock_week", session=db, provider=fake, now=et(12, 7, 16))
    run_job("spin_wheel", session=db, provider=fake, now=et(12, 7, 16, 5))
    run_job("fetch_prices", session=db, provider=fake, now=et(12, 14, 18))
    assert run_job("finalize_week", session=db, provider=fake, now=et(12, 14, 19)).finalized == [
        (week.id, "final")
    ]
    run_job("score_wheel", session=db, provider=fake, now=et(12, 14, 19, 10))
    run_job("score_wildcard", session=db, provider=fake, now=et(12, 14, 19, 15))
    db.expire_all()
    results = [
        (r.participant_id, r.start_price, r.end_price, r.return_pct, r.missed)
        + (r.effective_return_pct, r.is_winner)
        for r in db.scalars(
            select(WeekResult).where(WeekResult.week_id == week.id).order_by("participant_id")
        )
    ]
    return week, fake, results


def everything(db) -> dict:
    """Everything the jobs write, for comparing before and after a rerun."""
    db.expire_all()
    return {
        "weeks": [(w.start_date, w.status) for w in db.scalars(select(Week).order_by(Week.id))],
        "results": [
            (r.week_id, r.participant_id, r.return_pct, r.effective_return_pct, r.is_winner)
            for r in db.scalars(select(WeekResult).order_by("week_id", "participant_id"))
        ],
        "prices": [
            (p.security_id, p.trade_date, p.close)
            for p in db.scalars(select(DailyPrice).order_by("security_id", "trade_date"))
        ],
        "quotes": [(q.security_id, q.price) for q in db.scalars(select(LiveQuote))],
        "wheel": [(w.week_id, w.security_id, w.return_pct) for w in db.scalars(select(WheelPick))],
        "rules": [(r.week_id, r.kind, r.label) for r in db.scalars(select(WildcardRule))],
        "wild": [
            (w.week_id, w.participant_id, w.wager, w.start_price, w.end_price, w.return_pct)
            for w in db.scalars(select(WildcardPick).order_by("week_id", "participant_id"))
        ],
    }


def test_full_week_with_the_wildcard(db, players):
    week, fake, results = play(db, players, with_wildcard=True)
    cole, jon, aditya = (players[n].id for n in ("cole", "jon", "aditya"))
    # The game's results, hand-checked: exactly what they are without the Wildcard.
    assert results == [
        (cole, Decimal(100), Decimal(110), Decimal("0.1"), False, Decimal("0.1"), True),
        (jon, Decimal(100), Decimal(105), Decimal("0.05"), False, Decimal("0.05"), False),
        (aditya, Decimal(100), Decimal(98), Decimal("-0.02"), False, Decimal("-0.02"), False),
    ]

    points = wildcard.week_points(db, week)
    assert points.status == "scored"
    got = {p.participant_id: (p.return_pct, p.place, p.points) for p in points.picks}
    assert got == {
        players["cole"].id: (Decimal("0.10000000"), 1, 5),
        players["jon"].id: (Decimal("0.05000000"), 2, 0),
        players["aditya"].id: (Decimal("-0.05000000"), 3, -2),
    }

    # Rerunning every job (at every time) changes nothing.
    before = everything(db)
    for now in (et(12, 4, 12), et(12, 7, 16, 5), et(12, 14, 18), et(12, 14, 19, 15)):
        for name in JOBS:
            run_job(name, session=db, provider=fake, now=now)
    after = everything(db)
    # Only the new week opened at the lock and drawn at its first run may differ.
    week2 = [w for w in db.scalars(select(Week)) if w.id != week.id]
    for key in ("results", "wheel", "wild", "rules"):
        assert [r for r in after[key] if r[0] == week.id] == [
            r for r in before[key] if r[0] == week.id
        ]
    assert all(w.status in ("open", "locked") for w in week2)

    # Take the Wildcard away entirely: recomputing the game changes nothing.
    db.execute(delete(WildcardPick))
    db.execute(delete(WildcardRule))
    assert recompute_all(db).changed == []
    assert everything(db)["results"] == after["results"]


def test_the_game_week_without_a_wildcard(db, players):
    """Same week, no Wildcard at all: the same week_results as above."""
    _, _, results = play(db, players, with_wildcard=False)
    assert [r[3] for r in results] == [Decimal("0.1"), Decimal("0.05"), Decimal("-0.02")]
    assert [r[-1] for r in results] == [True, False, False]


def test_finalize_never_waits_for_a_wildcard_price(db, players):
    s = stocks(db, [*BARS, "NODA"])
    fake = provider()  # NODA has no bars at all
    week = week_row(db, status="locked")
    rule(db, week, wc.ticker_length_rule(4))
    pick(db, week, players["cole"], s["AAPL"])
    pick(db, week, players["jon"], s["MSFT"])
    wild(db, week, players["cole"], s["NODA"], 5)
    wild(db, week, players["jon"], s["AMZN"], 1)
    assert finalize_due_weeks(db, fake, et(12, 14, 19)).finalized == [(week.id, "final")]
    result = wildcard.score_due_weeks(db, fake, et(12, 14, 19, 15))
    assert result.scored == [(week.id, "AMZN", "0.10000000")]
    assert result.not_ready == [(week.id, "price fetch failed for NODA: ticker not found: NODA")]
    assert wildcard.week_points(db, week).status == "scoring"
    assert week.status == "final"


def test_a_missing_bar_waits_for_the_next_run(db, players):
    s = stocks(db, [*BARS])
    week = week_row(db, status="locked")
    rule(db, week, wc.ticker_length_rule(4))
    pick(db, week, players["cole"], s["AAPL"])
    wild(db, week, players["cole"], s["AMZN"], 5)
    short = provider(AMZN=week_bars("50", "55")[:-1])
    finalize_due_weeks(db, short, et(12, 14, 19))
    result = wildcard.score_due_weeks(db, short, et(12, 14, 19, 15))
    assert result.not_ready == [(week.id, "no price for AMZN on 2026-12-14")]
    full = provider()
    assert wildcard.score_due_weeks(db, full, et(12, 14, 20, 15)).scored == [
        (week.id, "AMZN", "0.10000000")
    ]
    assert wildcard.score_due_weeks(db, full, et(12, 14, 21, 15)) is None


def test_only_entered_picks_are_scored(db, players):
    """Aditya has no regular pick (missed), so his Wildcard isn't entered (WC-D17). Two
    entrants left: 1st wins the wager, 2nd loses it."""
    s = stocks(db, [*BARS])
    week = week_row(db, status="locked")
    rule(db, week, wc.ticker_length_rule(4))
    pick(db, week, players["cole"], s["AAPL"])
    pick(db, week, players["jon"], s["MSFT"])
    wild(db, week, players["cole"], s["GOOG"], 4)
    wild(db, week, players["jon"], s["AMZN"], 2)
    wild(db, week, players["aditya"], s["META"], 5)
    fake = provider()
    finalize_due_weeks(db, fake, et(12, 14, 19))
    wildcard.score_due_weeks(db, fake, et(12, 14, 19, 15))
    assert "META" not in requests(fake)
    got = {
        p.participant_id: (p.entered, p.why_not, p.place, p.points)
        for p in wildcard.week_points(db, week).picks
    }
    assert got == {
        players["cole"].id: (True, None, 2, -4),
        players["jon"].id: (True, None, 1, 2),
        players["aditya"].id: (False, "missed_regular_pick", None, 0),
    }


def test_a_void_week_has_no_wildcard(db, players):
    s = stocks(db, [*BARS])
    week = week_row(db, status="locked")
    rule(db, week, wc.ticker_length_rule(4))
    wild(db, week, players["cole"], s["AMZN"], 5)
    fake = provider()
    assert finalize_due_weeks(db, fake, et(12, 14, 19)).finalized == [(week.id, "void")]
    assert wildcard.score_due_weeks(db, fake, et(12, 14, 19, 15)) is None
    points = wildcard.week_points(db, week)
    assert points.status == "scored"
    assert [(p.entered, p.why_not, p.points) for p in points.picks] == [
        (False, "missed_regular_pick", 0)
    ]


def test_one_entrant_scores_nothing(db, players):
    s = stocks(db, [*BARS])
    week = week_row(db, status="locked")
    rule(db, week, wc.ticker_length_rule(4))
    pick(db, week, players["cole"], s["AAPL"])
    wild(db, week, players["cole"], s["AMZN"], 5)
    fake = provider()
    finalize_due_weeks(db, fake, et(12, 14, 19))
    wildcard.score_due_weeks(db, fake, et(12, 14, 19, 15))
    [p] = wildcard.week_points(db, week).picks
    assert (p.entered, p.place, p.points) == (True, 1, 0)


def test_points_wait_until_the_week_is_final(db, players):
    s = stocks(db, [*BARS])
    week = week_row(db, status="locked")
    rule(db, week, wc.ticker_length_rule(4))
    pick(db, week, players["cole"], s["AAPL"])
    wild(db, week, players["cole"], s["AMZN"], 5)
    points = wildcard.week_points(db, week)
    assert points.status == "waiting"
    assert [(p.entered, p.why_not, p.points) for p in points.picks] == [
        (False, "week_not_final", None)
    ]
    assert wildcard.score_due_weeks(db, provider(), et(12, 14, 16)) is None


def test_stock_stopping_before_the_week_isnt_entered_mid_week_ends_at_last_close(db, players):
    s = stocks(db, [*BARS, "GONE"])
    week = week_row(db, status="locked")
    rule(db, week, wc.ticker_length_rule(4))
    for name, ticker in (("cole", "AAPL"), ("jon", "MSFT"), ("aditya", "NVDA")):
        pick(db, week, players[name], s[ticker])
    wild(db, week, players["cole"], s["GONE"], 5)
    wild(db, week, players["jon"], s["AMZN"], 3)
    wild(db, week, players["aditya"], s["META"], 1)
    fake = provider()
    gone = s["GONE"]
    gone.last_trade_date, gone.final_price = date(2026, 12, 4), Decimal("7")
    # META stops after Wed Dec 10: its week ends at that close (10 → 10, 0%).
    meta = s["META"]
    meta.last_trade_date, meta.final_price = date(2026, 12, 10), Decimal("10")
    db.flush()
    finalize_due_weeks(db, fake, et(12, 14, 19))
    wildcard.score_due_weeks(db, fake, et(12, 14, 19, 15))
    got = {
        p.participant_id: (p.entered, p.why_not, p.return_pct, p.points)
        for p in wildcard.week_points(db, week).picks
    }
    assert got == {
        players["cole"].id: (False, "stopped_before_week", None, 0),
        players["jon"].id: (True, None, Decimal("0.10000000"), 3),
        players["aditya"].id: (True, None, Decimal("0E-8"), -1),
    }


def test_recompute_rebuilds_the_wildcard(db, players, capsys):
    s = stocks(db, [*BARS])
    week = week_row(db, status="locked")
    rule(db, week, wc.ticker_length_rule(4))
    pick(db, week, players["cole"], s["AAPL"])
    pick(db, week, players["jon"], s["MSFT"])
    cole = wild(db, week, players["cole"], s["AMZN"], 5)
    fake = provider()
    finalize_due_weeks(db, fake, et(12, 14, 19))
    wildcard.score_due_weeks(db, fake, et(12, 14, 19, 15))
    cole.return_pct, cole.start_price, cole.end_price = Decimal("0.5"), Decimal(1), Decimal(1)
    db.flush()
    result = wildcard.rescore_all(db)
    assert (result.picks, result.changed) == (1, [week.id])
    assert cole.return_pct == Decimal("0.10000000")
    assert cli.main(["recompute"], session=db, provider=fake) == 0
    assert "the Wildcard: rebuilt 1 pick(s); changed weeks: none" in capsys.readouterr().out


def test_recompute_clears_a_pick_no_longer_entered(db, players):
    s = stocks(db, [*BARS])
    week = week_row(db, status="locked")
    rule(db, week, wc.ticker_length_rule(4))
    regular = pick(db, week, players["cole"], s["AAPL"])
    pick(db, week, players["jon"], s["MSFT"])
    cole = wild(db, week, players["cole"], s["AMZN"], 5)
    fake = provider()
    finalize_due_weeks(db, fake, et(12, 14, 19))
    wildcard.score_due_weeks(db, fake, et(12, 14, 19, 15))
    assert cole.return_pct is not None
    # Cole's regular stock turns out to have stopped before the week: his pick counts as
    # missed after a recompute, so his Wildcard isn't entered any more.
    aapl = db.get(Security, regular.security_id)
    aapl.last_trade_date, aapl.final_price = date(2026, 12, 4), Decimal("100")
    db.flush()
    recompute_all(db)
    wildcard.rescore_all(db)
    assert cole.return_pct is None


# --- prices and live quotes -----------------------------------------------------------------


def test_running_wildcard_stocks_are_fetched_last_and_never_held(db, players):
    s = stocks(db, [*BARS])
    week = week_row(db, status="locked")
    rule(db, week, wc.ticker_length_rule(4))
    pick(db, week, players["cole"], s["MSFT"])
    pick(db, week, players["jon"], s["NVDA"])
    wild(db, week, players["cole"], s["AAPL"], 1)
    wild(db, week, players["jon"], s["MSFT"], 1)  # also Cole's regular pick: stays running
    needs = [(n.security.ticker, n.running, n.wildcard_only) for n in price_needs(db)]
    assert needs == [("MSFT", True, False), ("NVDA", True, False), ("AAPL", True, True)]
    assert [x.ticker for x in running_securities(db, et(12, 9, 11))] == ["AAPL", "MSFT", "NVDA"]
    week.status = "final"
    db.flush()
    assert [n.security.ticker for n in price_needs(db)] == ["MSFT", "NVDA"]
    assert running_securities(db, et(12, 9, 11)) == []
