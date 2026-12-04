"""Reading the Wheel (context/WHEEL_PLAN.md W2): its stock and result in a week, each
player's record against it, and its own $1-per-spin portfolio. Computed on request from
wheel_picks, week_results and stored prices; never stored.

The Wheel never wins a week or ranks (W-D1). A player's week against it compares their
effective return (a missed pick's penalty included) with the Wheel's; a void week, a week
it didn't spin, and a week its stock sat out have no comparison.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Participant, Security, Week, WheelPick
from app.domain.calendar import last_closed_session
from app.domain.wheel import Outcome, Scoreboard, WheelWeek, scoreboard
from app.services.errors import InvalidInputError
from app.services.prices import current_security, last_trade_date, stored_bars
from app.services.valuation import LegInfo, value_positions

FINALIZED = ("final", "void")
MONTH_KEY = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


# --- one week -------------------------------------------------------------------------------


@dataclass(frozen=True)
class WheelWeekView:
    # waiting: not spun yet (spins at the lock; retried until the week is final)
    # spun: it has a stock; result once the week is final and scored
    # sat_out: its stock stopped trading before the week started (no result)
    # no_spin: the week went final without a spin (no result)
    status: str
    spins_at: datetime  # the week's lock (UTC)
    ticker: str | None  # its stock's ticker today (after any renames)
    pool_size: int | None
    spun_at: datetime | None
    start_price: Decimal | None  # official, once scored
    end_price: Decimal | None
    return_pct: Decimal | None


def _stopped_before(session: Session, week: Week, row: WheelPick) -> bool:
    end = last_trade_date(session, session.get_one(Security, row.security_id))
    return end is not None and end < week.start_date


def wheel_week(session: Session, week: Week) -> WheelWeekView:
    row = repo.get_wheel_pick(session, week.id)
    if row is None:
        status = "no_spin" if week.status in FINALIZED else "waiting"
        return WheelWeekView(status, week.lock_at, None, None, None, None, None, None)
    security = session.get_one(Security, row.security_id)
    return WheelWeekView(
        status="sat_out" if _stopped_before(session, week, row) else "spun",
        spins_at=week.lock_at,
        ticker=current_security(session, security).ticker,
        pool_size=row.pool_size,
        spun_at=row.spun_at,
        start_price=row.start_price,
        end_price=row.end_price,
        return_pct=row.return_pct,
    )


def _wheel_week_facts(session: Session, week: Week) -> WheelWeek:
    results = repo.list_week_results(session, week.id)
    row = repo.get_wheel_pick(session, week.id)
    return WheelWeek(
        week_id=week.id,
        void=week.status == "void",
        effective={
            r.participant_id: r.effective_return_pct
            for r in results
            if r.effective_return_pct is not None
        },
        wheel=(
            row.return_pct if row is not None and not _stopped_before(session, week, row) else None
        ),
    )


def week_outcomes(session: Session, week: Week) -> dict[int, Outcome]:
    """participant id → beat / lost / tied for a finalized week; empty when not compared."""
    if week.status not in FINALIZED:
        return {}
    return _wheel_week_facts(session, week).outcomes()


# --- the scoreboard -------------------------------------------------------------------------


@dataclass(frozen=True)
class ScoreboardView:
    scope: str  # "overall" or a YYYY-MM month
    weeks: list[Week]  # compared, oldest first
    not_compared: list[tuple[Week, str]]  # finalized weeks in scope: (week, why)
    board: Scoreboard
    participants: dict[int, Participant]


def _why_not(session: Session, week: Week, facts: WheelWeek) -> str:
    if facts.void:
        return "void"
    row = repo.get_wheel_pick(session, week.id)
    if row is None:
        return "no_spin"
    if _stopped_before(session, week, row):
        return "sat_out"
    return "not_scored"  # score_wheel hasn't run yet, or a price is missing


def wheel_scoreboard(session: Session, scope: str = "overall") -> ScoreboardView:
    """Every player's record against the Wheel over the finalized weeks: all of them
    ("overall"), or those ending in one month (YYYY-MM; a week's month is its end's)."""
    if scope != "overall" and not MONTH_KEY.match(scope):
        raise InvalidInputError("invalid_scope", f"{scope!r} isn't 'overall' or a month (YYYY-MM).")
    weeks = [
        w
        for w in repo.list_weeks_by_status(session, *FINALIZED)
        if scope == "overall" or w.month_key == scope
    ]
    facts = [(w, _wheel_week_facts(session, w)) for w in weeks]
    players = {p.id: p for p in repo.list_participants(session)}
    board = scoreboard(players, (f for _, f in facts))
    return ScoreboardView(
        scope=scope,
        weeks=[w for w, f in facts if f.week_id in board.weeks],
        not_compared=[
            (w, _why_not(session, w, f)) for w, f in facts if f.week_id not in board.weeks
        ],
        board=board,
        participants=players,
    )


# --- the Wheel's portfolio ------------------------------------------------------------------


@dataclass(frozen=True)
class WheelPosition:
    """$1 in the Wheel's stock for one week, bought at the week's first open, held forever.
    No rollovers (W-D6): a stock that stops trading stays cash."""

    week: Week
    leg: LegInfo

    @property
    def key(self) -> int:
        return self.week.id

    @property
    def legs(self) -> tuple[LegInfo, ...]:
        return (self.leg,)

    @property
    def bought_on(self) -> date:
        return self.leg.bought_on


def wheel_positions(session: Session) -> list[WheelPosition]:
    """Every week the Wheel spun (locked, final or void), oldest first, minus a stock that
    stopped before its week (never bought)."""
    weeks = {w.id: w for w in repo.list_weeks_by_status(session, "locked", *FINALIZED)}
    out = []
    for row in repo.list_wheel_picks(session, weeks):
        week = weeks[row.week_id]
        if _stopped_before(session, week, row):
            continue
        security = session.get_one(Security, row.security_id)
        first = stored_bars(session, security, week.start_date, week.start_date).get(
            week.start_date
        )
        leg = LegInfo(
            security=security,
            ticker=current_security(session, security).ticker,
            bought_on=week.start_date,
            start_price=first.open if first else None,
            last_trade_date=last_trade_date(session, security),
        )
        out.append(WheelPosition(week, leg))
    return sorted(out, key=lambda p: p.week.start_date)


@dataclass(frozen=True)
class WheelHolding:
    position: WheelPosition
    status: str  # held | cash (its stock stopped trading)
    cost: Decimal
    value: Decimal

    @property
    def gain(self) -> Decimal:
        return self.value - self.cost


@dataclass(frozen=True)
class WheelPortfolio:
    as_of: date | None
    holdings: list[WheelHolding]
    not_yet_priced: list[WheelPosition]  # bought after as_of

    @property
    def dollars_in(self) -> Decimal:
        return sum((h.cost for h in self.holdings), Decimal(0))

    @property
    def value(self) -> Decimal:
        return sum((h.value for h in self.holdings), Decimal(0))

    @property
    def gain(self) -> Decimal:
        return self.value - self.dollars_in

    @property
    def cash(self) -> Decimal:
        return sum((h.value for h in self.holdings if h.status == "cash"), Decimal(0))


def wheel_portfolio(session: Session, now: datetime) -> WheelPortfolio:
    """$1 in every stock the Wheel landed on, valued at the latest stored close. Never part
    of the shared portfolio (W-D10)."""
    positions = wheel_positions(session)
    valuation = value_positions(session, positions, last_closed_session(now))
    holdings = []
    for p in positions:
        if p.key not in valuation.values:
            continue
        stopped = p.leg.last_trade_date is not None and p.leg.last_trade_date <= valuation.as_of  # type: ignore[operator]
        holdings.append(
            WheelHolding(p, "cash" if stopped else "held", Decimal(1), valuation.values[p.key])
        )
    return WheelPortfolio(valuation.as_of, holdings, list(valuation.not_yet_priced))
