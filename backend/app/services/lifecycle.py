"""A week's life: opened (taking picks) → locked (running) → final or void.

- Cole opens the first week once (cli.py open-first-week). After that the lock job keeps
  the chain going: locking a week opens the one after it.
- At a week's lock_at its picks freeze; players without a pick are missing (a missing pick
  is a pick row that doesn't exist, so nothing is written for them).
- Finalizing is in services/results.py.
"""

from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Week
from app.domain.calendar import WeekSpan, next_week, to_eastern, week_containing
from app.services.errors import ConflictError, InvalidInputError


def _add(session: Session, span: WeekSpan) -> Week:
    return repo.add_week(
        session,
        start_date=span.start_date,
        end_date=span.end_date,
        lock_at=span.lock_at,
        month_key=span.month_key,
    )


def open_first_week(session: Session, day: date, now: datetime) -> Week:
    """Open the week containing `day` as the game's first week. Refused if any week exists
    (history starts fresh with the first week) or if that week's lock has already passed."""
    if session.scalar(select(Week.id).limit(1)) is not None:
        raise ConflictError("weeks_exist", "The first week is already open.")
    span = week_containing(day)
    if span.lock_at <= now:
        raise InvalidInputError(
            "week_already_locked",
            f"The week of {span.start_date} locked at "
            f"{to_eastern(span.lock_at):%a %b %-d %Y, %-I:%M %p} ET; "
            "pick a week whose lock is still ahead.",
        )
    return _add(session, span)


@dataclass(frozen=True)
class LockedWeek:
    week_id: int
    start_date: date
    missing: list[str] = field(default_factory=list)  # names of players without a pick


@dataclass(frozen=True)
class LockResult:
    locked: list[LockedWeek]
    opened: list[date]  # start dates of weeks opened for picks

    def __str__(self) -> str:
        if not self.locked:
            return "nothing to lock"
        parts = [
            f"locked week {w.week_id} ({w.start_date})"
            + (f", missing: {', '.join(w.missing)}" if w.missing else ", nobody missing")
            for w in self.locked
        ]
        parts += [f"opened the week of {d}" for d in self.opened]
        return "; ".join(parts)


def lock_due_weeks(session: Session, now: datetime) -> LockResult:
    """Lock every open week whose lock_at has passed, oldest first, and open the week after
    each one. If the worker was down across several locks, the skipped weeks are opened and
    locked in turn (nobody could pick them, so they finalize as void). Idempotent."""
    locked: list[LockedWeek] = []
    opened: list[date] = []
    while True:
        week = session.scalar(
            select(Week)
            .where(Week.status == "open", Week.lock_at <= now)
            .order_by(Week.start_date)
            .limit(1)
        )
        if week is None:
            break
        week.status = "locked"
        picked = {p.participant_id for p in repo.list_picks(session, week.id)}
        missing = [p.name for p in repo.list_participants(session) if p.id not in picked]
        locked.append(LockedWeek(week.id, week.start_date, missing))

        after = next_week(week_containing(week.start_date))
        if repo.get_week_by_start(session, after.start_date) is None:
            _add(session, after)
            opened.append(after.start_date)
        session.flush()
    return LockResult(locked, opened)
