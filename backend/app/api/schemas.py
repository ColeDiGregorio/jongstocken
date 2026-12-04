"""Response models shared by the feature routers. Times are shown in America/New_York."""

from datetime import date, datetime

from pydantic import BaseModel

from app.db.models import Participant, Week
from app.domain.calendar import to_eastern
from app.services.weeks import PickView, WeekView


class ParticipantOut(BaseModel):
    id: int
    name: str
    display_name: str

    @classmethod
    def of(cls, p: Participant) -> "ParticipantOut":
        return cls(id=p.id, name=p.name, display_name=p.display_name)


class PickOut(BaseModel):
    participant: ParticipantOut
    ticker: str
    submitted_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, v: PickView) -> "PickOut":
        return cls(
            participant=ParticipantOut.of(v.participant),
            ticker=v.ticker,
            submitted_at=to_eastern(v.submitted_at),
            updated_at=to_eastern(v.updated_at),
        )


class WeekSummaryOut(BaseModel):
    id: int
    start_date: date
    end_date: date
    lock_at: datetime
    month_key: str
    status: str

    @classmethod
    def of(cls, w: Week) -> "WeekSummaryOut":
        return cls(
            id=w.id,
            start_date=w.start_date,
            end_date=w.end_date,
            lock_at=to_eastern(w.lock_at),
            month_key=w.month_key,
            status=w.status,
        )


class WeekOut(WeekSummaryOut):
    picks_open_at: datetime
    accepting_picks: bool
    picks: list[PickOut]
    missing: list[ParticipantOut]

    @classmethod
    def of_view(cls, v: WeekView) -> "WeekOut":
        return cls(
            **WeekSummaryOut.of(v.week).model_dump(),
            picks_open_at=to_eastern(v.picks_open_at),
            accepting_picks=v.accepting_picks,
            picks=[PickOut.of(p) for p in v.picks],
            missing=[ParticipantOut.of(p) for p in v.missing],
        )
