"""Phase 7 done-when: frozen-time tests run a full fake week end to end; reruns change nothing.

The week of Tue 2026-12-08 .. Mon 2026-12-14 (trading days 8, 9, 10, 11, 14). Picks lock
Mon 2026-12-07 4:00 PM ET; the week ends Mon 2026-12-14 at the close.

Hand-checked results:
- Cole, AAPL: open 100 on Dec 8, close 110 on Dec 14 → 110 / 100 − 1 = +10%.
- Jon, MSFT: open 200, 2-for-1 split on Dec 10, close 95 on Dec 14 → 95 × 2 / 200 − 1 = −5%.
- Aditya: no pick → missed, gets the worst submitted return (−5%), can't win.
Cole wins.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
import time_machine
from sqlalchemy import select

from app import cli
from app.config import Settings
from app.db import repositories as repo
from app.db.models import DailyPrice, LiveQuote, Week, WeekResult
from app.db.seed import seed_participants
from app.domain.calendar import EASTERN, trading_days
from app.jobs.runner import JOBS, run_job
from app.providers.base import DailyBar
from app.providers.fake import FakeProvider
from app.services.picks import submit_pick


def et(month, day, hh, mm=0) -> datetime:
    return datetime(2026, month, day, hh, mm, tzinfo=EASTERN)


def bars(rows) -> list[DailyBar]:
    return [
        DailyBar(date(2026, 12, d), Decimal(o), Decimal(c), Decimal(s), 1_000_000)
        for d, o, c, s in rows
    ]


AAPL = bars(
    [
        (8, "100", "102", "1"),
        (9, "102", "104", "1"),
        (10, "104", "103", "1"),
        (11, "103", "106", "1"),
        (14, "106", "110", "1"),
    ]
)
MSFT = bars(
    [
        (8, "200", "205", "1"),
        (9, "205", "210", "1"),
        (10, "105", "104", "2"),
        (11, "104", "100", "1"),
        (14, "100", "95", "1"),
    ]
)


@pytest.fixture
def fake():
    return FakeProvider(
        bars={"AAPL": AAPL, "MSFT": MSFT},
        quotes={"AAPL": Decimal("103.25"), "MSFT": Decimal("207.5")},
    )


@pytest.fixture
def players(db):
    seed_participants(db, Settings(_env_file=None))
    return {p.name: p for p in repo.list_participants(db)}


def state(db) -> dict:
    """Everything the jobs write, for comparing before and after a rerun."""
    db.expire_all()
    return {
        "weeks": [(w.start_date, w.status) for w in db.scalars(select(Week).order_by(Week.id))],
        "results": [
            (
                r.week_id,
                r.participant_id,
                r.start_price,
                r.end_price,
                r.return_pct,
                r.missed,
                r.effective_return_pct,
                r.is_winner,
            )
            for r in db.scalars(select(WeekResult).order_by(WeekResult.week_id, "participant_id"))
        ],
        "prices": [
            (p.security_id, p.trade_date, p.open, p.close, p.split_factor)
            for p in db.scalars(select(DailyPrice).order_by("security_id", "trade_date"))
        ],
        "quotes": [(q.security_id, q.price) for q in db.scalars(select(LiveQuote))],
    }


def run_all(db, fake) -> None:
    for name in JOBS:
        run_job(name, session=db, provider=fake)


def price_requests(fake) -> int:
    return sum(c[0] == "daily_bars" for c in fake.calls)


def test_full_fake_week(db, fake, players, capsys):
    cole, jon = players["cole"], players["jon"]

    # Thu Dec 3: Cole opens the first week with the CLI.
    with time_machine.travel(et(12, 3, 10), tick=False):
        assert cli.main(["open-first-week", "2026-12-08"], session=db, provider=fake) == 0
    assert "picks lock Mon Dec 7, 4:00 PM ET" in capsys.readouterr().out
    week = repo.get_week_by_start(db, date(2026, 12, 8))
    assert week.status == "open"

    # Fri Dec 4: Cole and Jon pick; Aditya forgets. Jobs running now change nothing.
    with time_machine.travel(et(12, 4, 12), tick=False):
        now = et(12, 4, 12)
        for player, ticker in ((cole, "AAPL"), (jon, "MSFT")):
            submit_pick(
                db,
                week_id=week.id,
                participant_id=player.id,
                player=player,
                raw_ticker=ticker,
                now=now,
            )
        db.commit()
        before = state(db)
        run_all(db, fake)
        assert state(db) == before
    assert price_requests(fake) == 0

    # Mon Dec 7, 4:00 PM ET: the lock. The week runs; the next one opens for picks.
    with time_machine.travel(et(12, 7, 16), tick=False):
        result = run_job("lock_week", session=db, provider=fake)
        assert [(w.start_date, w.missing) for w in result.locked] == [
            (date(2026, 12, 8), ["aditya"])
        ]
        assert result.opened == [date(2026, 12, 15)]
        locked = state(db)
        run_all(db, fake)
        assert state(db) == locked
    assert state(db)["weeks"] == [(date(2026, 12, 8), "locked"), (date(2026, 12, 15), "open")]

    # Wed Dec 9, 11:00 AM: live prices for the running picks (display only).
    with time_machine.travel(et(12, 9, 11), tick=False):
        assert str(run_job("snapshot_live", session=db, provider=fake)) == "2 of 2 quote(s) stored"
    assert sorted(q[1] for q in state(db)["quotes"]) == [Decimal("103.25"), Decimal("207.5")]

    # Each trading day: fetch at 6:00 PM, reconcile at 6:30 PM, each run twice.
    for day in trading_days(date(2026, 12, 8), date(2026, 12, 14)):
        for hh, mm in ((18, 0), (18, 30)):
            with time_machine.travel(et(12, day.day, hh, mm), tick=False):
                run_all(db, fake)
                after_first = state(db)
                run_all(db, fake)
                assert state(db) == after_first
        stored = [p[1] for p in state(db)["prices"]]
        assert stored.count(day) == 2  # both stocks have the day's bar
    # One request per stock per day; reruns and reconcile found nothing missing.
    assert price_requests(fake) == 2 * 5

    # Mon Dec 14, 4:00 PM: the next week locks (nobody picked it).
    with time_machine.travel(et(12, 14, 16), tick=False):
        run_job("lock_week", session=db, provider=fake)
    # 7:00 PM: finalize. The week needs every price, and has them.
    with time_machine.travel(et(12, 14, 19), tick=False):
        result = run_job("finalize_week", session=db, provider=fake)
        assert result.finalized == [(week.id, "final")]

        final = state(db)
        calls = len(fake.calls)
        run_all(db, fake)
        run_all(db, fake)
        assert state(db) == final
        assert price_requests(fake) == 2 * 5
        assert len(fake.calls) == calls

    assert [w for w in final["weeks"]] == [
        (date(2026, 12, 8), "final"),
        (date(2026, 12, 15), "locked"),
        (date(2026, 12, 22), "open"),
    ]
    r = {row[1]: row for row in final["results"]}
    aditya = players["aditya"]
    assert r[cole.id][2:] == (
        Decimal("100.0000"),
        Decimal("110.0000"),
        Decimal("0.10000000"),
        False,
        Decimal("0.10000000"),
        True,
    )
    assert r[jon.id][2:] == (
        Decimal("200.0000"),
        Decimal("95.0000"),
        Decimal("-0.05000000"),
        False,
        Decimal("-0.05000000"),
        False,
    )
    assert r[aditya.id][2:] == (None, None, None, True, Decimal("-0.05000000"), False)

    # cli.py recompute rebuilds the same results.
    with time_machine.travel(et(12, 14, 20), tick=False):
        assert cli.main(["recompute"], session=db, provider=fake) == 0
    assert "changed: none" in capsys.readouterr().out
    assert state(db) == final


def test_jobs_skip_weekends_and_off_hours(db, fake, players):
    with time_machine.travel(et(12, 3, 10), tick=False):
        cli.main(["open-first-week", "2026-12-08"], session=db, provider=fake)
    saturday = et(12, 12, 18) + timedelta(minutes=1)
    with time_machine.travel(saturday, tick=False):
        assert run_job("fetch_prices", session=db, provider=fake) is None
        assert run_job("reconcile", session=db, provider=fake) is None
        assert run_job("snapshot_live", session=db, provider=fake) is None
    with time_machine.travel(et(12, 9, 9, 29), tick=False):  # before the open
        assert run_job("snapshot_live", session=db, provider=fake) is None
