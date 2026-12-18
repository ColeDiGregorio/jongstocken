"""GET /weeks/current, /weeks/running, /weeks, /weeks/{id}: week dates, lock time, picks,
who's missing, and the running week's returns so far."""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, status
from pydantic import BaseModel

from app.api.deps import NowDep, SessionDep
from app.api.errors import ApiError
from app.api.schemas import (
    ParticipantOut,
    WeekOut,
    WeekSummaryOut,
    WheelWeekOut,
    WildcardPickOut,
    WildcardWeekOut,
)
from app.domain.calendar import to_eastern
from app.services import weeks as svc
from app.services.running import running
from app.services.wildcard_board import wildcard_week

router = APIRouter(tags=["weeks"])


@router.get("/weeks/current", response_model=WeekOut)
def current_week(session: SessionDep, now: NowDep) -> WeekOut:
    """The week taking picks now (from the previous week's lock to its own lock)."""
    return WeekOut.of_view(svc.week_view(session, svc.current_week(session, now), now))


class LivePickOut(BaseModel):
    participant: ParticipantOut
    ticker: str
    start_price: Decimal | None  # the week's first open; null until stored (after 6 PM ET)
    latest_price: Decimal | None
    return_pct: Decimal | None  # so far (0.05 = +5%); provisional until the week is final
    as_of: datetime | None
    source: Literal["live", "close"] | None


class RunningWheelOut(WheelWeekOut):
    """The Wheel's stock this week with its return so far, like a pick's."""

    latest_price: Decimal | None
    return_so_far: Decimal | None  # provisional, like the picks' return_pct
    as_of: datetime | None
    source: Literal["live", "close"] | None


class RunningWildcardPickOut(WildcardPickOut):
    """A Wildcard pick with its return so far, like a pick's."""

    latest_price: Decimal | None
    return_so_far: Decimal | None  # provisional
    as_of: datetime | None
    source: Literal["live", "close"] | None


class RunningWildcardOut(WildcardWeekOut):
    picks: list[RunningWildcardPickOut]  # type: ignore[assignment]


class RunningWeekOut(BaseModel):
    week: WeekSummaryOut
    started: bool
    ended: bool  # past its last close; official results once finalize_week runs
    picks: list[LivePickOut]  # best return so far first
    missing: list[ParticipantOut]
    wheel: RunningWheelOut
    wildcard: RunningWildcardOut


def _with_live_start(fields: dict, live) -> dict:
    """The week's first open from stored prices until the official one is scored."""
    if fields["start_price"] is None and live is not None:
        fields["start_price"] = live.start_price
    return fields


# Declared before /weeks/{week_id} so "running" isn't read as an id.
@router.get("/weeks/running", response_model=RunningWeekOut)
def running_week(session: SessionDep, now: NowDep) -> RunningWeekOut:
    """The week in play (locked) with each pick's return so far: the latest stored close,
    moved by the latest live quote when newer. Display only. 404 `no_running_week` before
    the first week locks."""
    view = running(session, now)
    if view is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "no_running_week", "No week is running yet.")
    live = view.wheel_row
    wild = wildcard_week(session, view.week, now)
    base = WildcardWeekOut.of(wild)
    wheel = WheelWeekOut.of(view.wheel).model_dump()
    if live is not None and wheel["start_price"] is None:
        wheel["start_price"] = live.start_price
    return RunningWeekOut(
        week=WeekSummaryOut.of(view.week),
        started=view.started,
        ended=view.ended,
        picks=[
            LivePickOut(
                participant=ParticipantOut.of(r.participant),  # type: ignore[arg-type]
                ticker=r.ticker,
                start_price=r.start_price,
                latest_price=r.latest_price,
                return_pct=r.return_pct,
                as_of=to_eastern(r.as_of) if r.as_of else None,
                source=r.source,  # type: ignore[arg-type]
            )
            for r in view.rows
        ],
        missing=[ParticipantOut.of(p) for p in view.missing],
        wheel=RunningWheelOut(
            **wheel,
            latest_price=live.latest_price if live else None,
            return_so_far=live.return_pct if live else None,
            as_of=to_eastern(live.as_of) if live and live.as_of else None,
            source=live.source if live else None,  # type: ignore[arg-type]
        ),
        wildcard=RunningWildcardOut(
            status=base.status,
            rule=base.rule,
            picks=[
                RunningWildcardPickOut(
                    **_with_live_start(WildcardPickOut.fields(p), p.live),
                    latest_price=p.live.latest_price if p.live else None,
                    return_so_far=p.live.return_pct if p.live else None,
                    as_of=to_eastern(p.live.as_of) if p.live and p.live.as_of else None,
                    source=p.live.source if p.live else None,  # type: ignore[arg-type]
                )
                for p in wild.picks
            ],
        ),
    )


@router.get("/weeks", response_model=list[WeekSummaryOut])
def list_weeks(session: SessionDep) -> list[WeekSummaryOut]:
    """All weeks, newest first."""
    return [WeekSummaryOut.of(w) for w in svc.list_weeks(session)]


@router.get("/weeks/{week_id}", response_model=WeekOut)
def get_week(week_id: int, session: SessionDep, now: NowDep) -> WeekOut:
    return WeekOut.of_view(svc.week_view(session, svc.get_week(session, week_id), now))
