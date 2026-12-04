"""Weekly, monthly and overall standings, from stored week_results (context/PLAN.md,
"Scoring"). Only finalized weeks count: final (scored) and void (count for nothing).

The math is pure (domain/standings.py); this file loads the stored facts and values the
picks for the picks-value metric:
- Monthly: $1 in each pick of the weeks ending that month, valued at the month's last
  trading day (or the latest stored day, while the month is still running).
- Overall: $1 in every pick, valued at the latest stored day.
- A missed pick is credited with $1 in the pick the missed-pick rule names. That isn't
  stored, so it is worked out again from the stored returns with the same rule.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Participant, Pick, Security, Week, WeekResult
from app.domain.calendar import last_closed_session, to_eastern, trading_days
from app.domain.missed_pick_rule import missed_pick_penalty
from app.domain.standings import (
    Metrics,
    Ranked,
    ScoredWeek,
    metrics,
    rank_by_picks_value,
    rank_by_sum,
    rank_by_wins,
)
from app.domain.wheel import Outcome
from app.services.errors import ConflictError, InvalidInputError
from app.services.results import finalize_after
from app.services.valuation import load_position, value_positions
from app.services.weeks import get_week
from app.services.wheel_board import WheelWeekView, week_outcomes, wheel_week

FINALIZED = ("final", "void")


def _credited_from(rows: Sequence[WeekResult]) -> int | None:
    """Whose pick a missing player holds $1 of (the missed-pick rule on stored returns)."""
    submitted = {r.participant_id: r.return_pct for r in rows if not r.missed}
    penalty = missed_pick_penalty(submitted)  # type: ignore[arg-type]
    return None if penalty is None else penalty.credited_from


# --- weekly -------------------------------------------------------------------------------


@dataclass(frozen=True)
class WeeklyRow:
    participant: Participant
    ticker: str | None  # as picked; None when there was no pick
    result: WeekResult
    credited_from: Participant | None  # missed pick: whose pick their $1 is credited in
    vs_wheel: Outcome | None  # beat / lost / tied vs the Wheel; None when not compared


@dataclass(frozen=True)
class WeeklyStandings:
    week: Week
    rows: list[WeeklyRow]
    wheel: WheelWeekView  # a benchmark beside the results; never a winner (WHEEL_PLAN W-D1)

    @property
    def void(self) -> bool:
        return self.week.status == "void"


def weekly(session: Session, week_id: int) -> WeeklyStandings:
    week = get_week(session, week_id)
    if week.status not in FINALIZED:
        raise ConflictError(
            "week_not_final",
            f"Results for the week of {week.start_date} come after its last close, from "
            f"{to_eastern(finalize_after(week)):%a %b %-d, %-I:%M %p} ET.",
        )
    results = repo.list_week_results(session, week.id)
    picks = {p.participant_id: p for p in repo.list_picks(session, week.id)}
    credited = _credited_from(results)
    outcomes = week_outcomes(session, week)
    rows = []
    for r in results:
        pick = picks.get(r.participant_id)
        rows.append(
            WeeklyRow(
                participant=session.get_one(Participant, r.participant_id),
                ticker=session.get_one(Security, pick.security_id).ticker if pick else None,
                result=r,
                credited_from=(
                    session.get_one(Participant, credited)
                    if r.missed and credited is not None
                    else None
                ),
                vs_wheel=outcomes.get(r.participant_id),
            )
        )
    return WeeklyStandings(week, rows, wheel_week(session, week))


# --- monthly and overall ------------------------------------------------------------------


@dataclass(frozen=True)
class Table:
    weeks: list[Week]  # weeks counted (final or void), oldest first
    not_final: list[Week]  # weeks in scope still waiting for results
    valued_as_of: date | None  # the day picks value is measured at; None if nothing to value
    metrics: dict[int, Metrics]
    participants: dict[int, Participant]

    def _ranked(self, rank) -> list[tuple[Ranked, Participant]]:
        ranked = rank(self.metrics.values())
        return [(r, self.participants[r.metrics.participant_id]) for r in ranked]

    @property
    def by_sum(self) -> list[tuple[Ranked, Participant]]:
        return self._ranked(rank_by_sum)

    @property
    def by_wins(self) -> list[tuple[Ranked, Participant]]:
        return self._ranked(rank_by_wins)

    @property
    def by_picks_value(self) -> list[tuple[Ranked, Participant]]:
        return self._ranked(rank_by_picks_value)


def _table(session: Session, weeks: Sequence[Week], target: date | None) -> Table:
    """All three metrics over `weeks` (any status; only final and void count), with each
    pick valued as of `target`."""
    counted = [w for w in weeks if w.status in FINALIZED]
    scored: list[ScoredWeek] = []
    wanted: dict[tuple[int, int], int] = {}  # (week id, participant id) → pick id valued
    positions = {}
    for week in counted:
        results = repo.list_week_results(session, week.id)
        scored.append(
            ScoredWeek(
                week_id=week.id,
                month_key=week.month_key,
                void=week.status == "void",
                effective={
                    r.participant_id: r.effective_return_pct
                    for r in results
                    if r.effective_return_pct is not None
                },
                winners=frozenset(r.participant_id for r in results if r.is_winner),
            )
        )
        if week.status == "void":
            continue
        picks: dict[int, Pick] = {p.participant_id: p for p in repo.list_picks(session, week.id)}
        credited = _credited_from(results)
        for r in results:
            holder = credited if r.missed else r.participant_id
            pick = picks[holder]  # type: ignore[index]
            wanted[(week.id, r.participant_id)] = pick.id
            positions.setdefault(pick.id, load_position(session, pick, week))

    valuation = value_positions(session, positions.values(), target) if target else None
    values = valuation.values if valuation else {}
    if any(pick_id not in values for pick_id in wanted.values()):
        raise ConflictError(
            "prices_pending",
            f"Some prices up to {target} aren't stored yet; try again after the evening fetch.",
        )
    everyone = {p.id: p for p in repo.list_participants(session, active_only=False)}
    active = [p.id for p in everyone.values() if p.active]
    return Table(
        weeks=counted,
        not_final=[w for w in weeks if w.status not in FINALIZED],
        valued_as_of=valuation.as_of if valuation and wanted else None,
        metrics=metrics(active, scored, {k: values[v] for k, v in wanted.items()}),
        participants=everyone,
    )


MONTH_KEY = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def month_end(month_key: str) -> date:
    """The last trading day of a YYYY-MM month."""
    year, month = (int(x) for x in month_key.split("-"))
    first = date(year, month, 1)
    last = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return trading_days(first, last)[-1]


def monthly(session: Session, month_key: str, now: datetime) -> Table:
    """Weeks ending in `month_key` (context/PLAN.md: the month of a week is the month it
    ends in), picks valued at that month's end, or now if the month is still running."""
    if not MONTH_KEY.match(month_key):
        raise InvalidInputError("invalid_month", f"{month_key!r} isn't a month (YYYY-MM).")
    weeks = [
        w
        for w in repo.list_weeks_by_status(session, *FINALIZED, "locked")
        if w.month_key == month_key
    ]
    target = None
    if any(w.status == "final" for w in weeks):
        target = min(month_end(month_key), last_closed_session(now))
    return _table(session, weeks, target)


def overall(session: Session, now: datetime) -> Table:
    """Every week so far; picks valued at the latest stored day."""
    weeks = repo.list_weeks_by_status(session, *FINALIZED, "locked")
    target = last_closed_session(now) if any(w.status == "final" for w in weeks) else None
    return _table(session, weeks, target)
