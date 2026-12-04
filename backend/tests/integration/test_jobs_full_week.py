"""Phase 7 done-when: frozen-time tests run a full fake week end to end; reruns change nothing.

The week of Tue 2026-12-08 .. Mon 2026-12-14 (trading days 8, 9, 10, 11, 14). Picks lock
Mon 2026-12-07 4:00 PM ET; the week ends Mon 2026-12-14 at the close.

Hand-checked results:
- Cole, AAPL: open 100 on Dec 8, close 110 on Dec 14 → 110 / 100 − 1 = +10%.
- Jon, MSFT: open 200, 2-for-1 split on Dec 10, close 95 on Dec 14 → 95 × 2 / 200 − 1 = −5%.
- Aditya: no pick → missed, gets the worst submitted return (−5%), can't win.
Cole wins.

The Wheel (context/WHEEL_PLAN.md) spins at the lock. The fake lists only AAPL, MSFT and
NVDA, so with AAPL and MSFT picked it can only land on NVDA (a pool of 1):
- NVDA: open 50 on Dec 8, close 52 on Dec 14 → 52 / 50 − 1 = +4%. Never changes the game's
  results: Cole beat it, Jon and Aditya lost to it (that comparison is W2's).
The test's wheel always takes the lowest id left, so week 2 (locked Dec 14, nobody picked)
tries AAPL and MSFT first: neither has a bar on Dec 7, so both fail the 5-day check and it
lands on NVDA on its third try.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from random import Random

import pytest
import time_machine
from sqlalchemy import select

from app import cli
from app.config import Settings
from app.db import repositories as repo
from app.db.models import DailyPrice, LiveQuote, Week, WeekResult, WheelPick
from app.db.seed import seed_participants
from app.domain.calendar import EASTERN, trading_days
from app.jobs.runner import JOBS, run_job
from app.providers.base import DailyBar
from app.providers.fake import FakeProvider, _listing
from app.services import wheel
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
NVDA = [
    DailyBar(date(2026, 11, 30), Decimal("48"), Decimal("49"), Decimal("1"), 500_000),
    *bars(
        [
            (1, "49", "48", "1"),
            (2, "48", "49", "1"),
            (3, "49", "50", "1"),
            (4, "50", "49", "1"),
            (7, "49", "50", "1"),
            (8, "50", "51", "1"),
            (9, "51", "53", "1"),
            (10, "53", "52", "1"),
            (11, "52", "51", "1"),
            (14, "51", "52", "1"),
        ]
    ),
]


class LowestFirst(Random):
    """A wheel that always lands on the lowest id left (the pool comes sorted)."""

    def choice(self, seq):
        return seq[0]


@pytest.fixture(autouse=True)
def predictable_wheel(monkeypatch):
    monkeypatch.setattr(wheel, "RNG", LowestFirst())


@pytest.fixture
def fake():
    return FakeProvider(
        bars={"AAPL": AAPL, "MSFT": MSFT, "NVDA": NVDA},
        listings=[_listing("AAPL"), _listing("MSFT"), _listing("NVDA")],
        quotes={"AAPL": Decimal("103.25"), "MSFT": Decimal("207.5"), "NVDA": Decimal("52.5")},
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
        "wheel": [
            (w.week_id, w.security_id, w.pool_size, w.tries, w.start_price, w.return_pct)
            for w in db.scalars(select(WheelPick).order_by(WheelPick.week_id))
        ],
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
        # 4:05 PM: the Wheel spins (one request: NVDA traded on Nov 30 .. Dec 4).
        spun = run_job("spin_wheel", session=db, provider=fake)
        assert str(spun) == f"week {week.id}: the Wheel landed on NVDA"
        assert fake.calls[-1] == ("daily_bars", "NVDA", "2026-11-30", "2026-12-04")
        locked = state(db)
        run_all(db, fake)
        assert state(db) == locked
    assert state(db)["weeks"] == [(date(2026, 12, 8), "locked"), (date(2026, 12, 15), "open")]

    # Wed Dec 9, 11:00 AM: live prices for the running picks (display only).
    with time_machine.travel(et(12, 9, 11), tick=False):
        assert str(run_job("snapshot_live", session=db, provider=fake)) == "3 of 3 quote(s) stored"
    assert sorted(q[1] for q in state(db)["quotes"]) == [
        Decimal("52.5"),
        Decimal("103.25"),
        Decimal("207.5"),
    ]

    # Each trading day: fetch at 6:00 PM, reconcile at 6:30 PM, each run twice.
    for day in trading_days(date(2026, 12, 8), date(2026, 12, 14)):
        for hh, mm in ((18, 0), (18, 30)):
            with time_machine.travel(et(12, day.day, hh, mm), tick=False):
                run_all(db, fake)
                after_first = state(db)
                run_all(db, fake)
                assert state(db) == after_first
        stored = [p[1] for p in state(db)["prices"]]
        assert stored.count(day) == 3  # both picks and the Wheel's stock have the day's bar
    # One request per stock per day, plus one check for week 1's spin and three for week 2's
    # (locked at Dec 14's 6:00 PM run); reruns and reconcile found nothing missing.
    assert price_requests(fake) == 3 * 5 + 1 + 3

    # Mon Dec 14, 4:00 PM: the next week locks (nobody picked it).
    with time_machine.travel(et(12, 14, 16), tick=False):
        run_job("lock_week", session=db, provider=fake)
    # 7:00 PM: finalize. The week needs every price, and has them.
    with time_machine.travel(et(12, 14, 19), tick=False):
        result = run_job("finalize_week", session=db, provider=fake)
        assert result.finalized == [(week.id, "final")]
        # 7:10 PM: the Wheel's result, after the game's.
        scored = run_job("score_wheel", session=db, provider=fake)
        assert str(scored) == f"week {week.id}: the Wheel returned 0.04000000"

        final = state(db)
        calls = len(fake.calls)
        run_all(db, fake)
        run_all(db, fake)
        assert state(db) == final
        assert price_requests(fake) == 3 * 5 + 1 + 3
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
    nvda = repo.get_active_security(db, "NVDA")
    assert final["wheel"] == [
        (week.id, nvda.id, 1, 1, Decimal("50.0000"), Decimal("0.04000000")),
        (week.id + 1, nvda.id, 3, 3, None, None),  # running; scored once final
    ]

    # cli.py recompute rebuilds the same results.
    with time_machine.travel(et(12, 14, 20), tick=False):
        assert cli.main(["recompute"], session=db, provider=fake) == 0
    out = capsys.readouterr().out
    assert "rebuilt 1 week(s); changed: none" in out
    assert "the Wheel: rebuilt 1 week(s); changed: none" in out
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
