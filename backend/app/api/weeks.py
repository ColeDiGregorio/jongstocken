"""GET /weeks/current, /weeks, /weeks/{id}: week dates, lock time, picks, who's missing."""

from fastapi import APIRouter

from app.api.deps import NowDep, SessionDep
from app.api.schemas import WeekOut, WeekSummaryOut
from app.services import weeks as svc

router = APIRouter(tags=["weeks"])


@router.get("/weeks/current", response_model=WeekOut)
def current_week(session: SessionDep, now: NowDep) -> WeekOut:
    """The week taking picks now (from the previous week's lock to its own lock)."""
    return WeekOut.of_view(svc.week_view(session, svc.current_week(session, now), now))


@router.get("/weeks", response_model=list[WeekSummaryOut])
def list_weeks(session: SessionDep) -> list[WeekSummaryOut]:
    """All weeks, newest first."""
    return [WeekSummaryOut.of(w) for w in svc.list_weeks(session)]


@router.get("/weeks/{week_id}", response_model=WeekOut)
def get_week(week_id: int, session: SessionDep, now: NowDep) -> WeekOut:
    return WeekOut.of_view(svc.week_view(session, svc.get_week(session, week_id), now))
