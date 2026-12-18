"""Reading weeks: which week takes picks now, its picks, and who hasn't picked."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Participant, Pick, Security, Week
from app.domain.calendar import previous_week, to_eastern, week_containing, week_open_for_picks
from app.services.errors import ConflictError, NotFoundError
from app.services.wheel_board import WheelWeekView, wheel_week
from app.services.wildcard_board import WildcardWeekView, wildcard_week


@dataclass(frozen=True)
class PickView:
    participant: Participant
    ticker: str
    submitted_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class WeekView:
    week: Week
    picks_open_at: datetime  # the previous week's lock (UTC)
    accepting_picks: bool
    picks: list[PickView]
    missing: list[Participant]  # active players without a pick
    wheel: WheelWeekView  # the Wheel's stock, once spun (context/WHEEL_PLAN.md)
    wildcard: WildcardWeekView  # the Wildcard's rule and picks (context/WILDCARD_PLAN.md)


def picks_open_at(week: Week) -> datetime:
    """Picks for a week open at the previous week's lock."""
    return previous_week(week_containing(week.start_date)).lock_at


def check_accepting_picks(week: Week, now: datetime) -> None:
    """Raise unless `week` takes picks at `now`: from the previous week's lock up to (not
    including) its own lock (context/PLAN.md, "Submission" and "Lock")."""
    if week.status != "open" or now >= week.lock_at:
        raise ConflictError(
            "pick_locked",
            f"Picks for the week of {week.start_date} locked at "
            f"{to_eastern(week.lock_at):%a %b %-d, %-I:%M %p} ET.",
        )
    if week_open_for_picks(now).start_date != week.start_date:
        raise ConflictError(
            "week_not_open",
            f"Picks for the week of {week.start_date} open at "
            f"{to_eastern(picks_open_at(week)):%a %b %-d, %-I:%M %p} ET.",
        )


def accepting_picks(week: Week, now: datetime) -> bool:
    try:
        check_accepting_picks(week, now)
    except ConflictError:
        return False
    return True


def get_week(session: Session, week_id: int) -> Week:
    week = repo.get_week(session, week_id)
    if week is None:
        raise NotFoundError("week_not_found", f"There is no week {week_id}.")
    return week


def current_week(session: Session, now: datetime) -> Week:
    """The week taking picks at `now`. It exists once it has been opened (the first week by
    Cole's CLI, later ones by the lock job)."""
    span = week_open_for_picks(now)
    week = repo.get_week_by_start(session, span.start_date)
    if week is None:
        raise NotFoundError(
            "no_current_week", f"The week starting {span.start_date} hasn't been opened yet."
        )
    return week


def list_weeks(session: Session) -> Sequence[Week]:
    return repo.list_weeks(session)


def pick_view(session: Session, pick: Pick) -> PickView:
    return PickView(
        participant=session.get_one(Participant, pick.participant_id),
        ticker=session.get_one(Security, pick.security_id).ticker,
        submitted_at=pick.submitted_at,
        updated_at=pick.updated_at,
    )


def week_view(session: Session, week: Week, now: datetime) -> WeekView:
    """Everyone's pick shows as soon as it is submitted (context/PLAN.md, "Pick visibility")."""
    picks = [pick_view(session, p) for p in repo.list_picks(session, week.id)]
    picked = {p.participant.id for p in picks}
    missing = [p for p in repo.list_participants(session) if p.id not in picked]
    return WeekView(
        week=week,
        picks_open_at=picks_open_at(week),
        accepting_picks=accepting_picks(week, now),
        picks=picks,
        missing=missing,
        wheel=wheel_week(session, week),
        wildcard=wildcard_week(session, week),
    )
