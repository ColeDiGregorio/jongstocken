"""Response models shared by the feature routers. Times are shown in America/New_York."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.db.models import Participant, Week
from app.domain.calendar import to_eastern
from app.services.weeks import PickView, WeekView
from app.services.wheel_board import WheelWeekView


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


class WheelWeekOut(BaseModel):
    """The Wheel in one week (context/WHEEL_PLAN.md): a random stock nobody picked, drawn
    right after the lock. A benchmark: it never wins or ranks."""

    # waiting (spins at spins_at) | spun | sat_out (its stock stopped before the week) |
    # no_spin (the week went final without one)
    status: Literal["waiting", "spun", "sat_out", "no_spin"]
    spins_at: datetime  # the week's lock
    ticker: str | None
    pool_size: int | None  # stocks it could have landed on
    spun_at: datetime | None
    start_price: Decimal | None  # official, once the week is final and scored
    end_price: Decimal | None
    return_pct: Decimal | None

    @classmethod
    def of(cls, v: WheelWeekView) -> "WheelWeekOut":
        return cls(
            status=v.status,  # type: ignore[arg-type]
            spins_at=to_eastern(v.spins_at),
            ticker=v.ticker,
            pool_size=v.pool_size,
            spun_at=to_eastern(v.spun_at) if v.spun_at else None,
            start_price=v.start_price,
            end_price=v.end_price,
            return_pct=v.return_pct,
        )


class WeekOut(WeekSummaryOut):
    picks_open_at: datetime
    accepting_picks: bool
    picks: list[PickOut]
    missing: list[ParticipantOut]
    wheel: WheelWeekOut

    @classmethod
    def of_view(cls, v: WeekView) -> "WeekOut":
        return cls(
            **WeekSummaryOut.of(v.week).model_dump(),
            picks_open_at=to_eastern(v.picks_open_at),
            accepting_picks=v.accepting_picks,
            picks=[PickOut.of(p) for p in v.picks],
            missing=[ParticipantOut.of(p) for p in v.missing],
            wheel=WheelWeekOut.of(v.wheel),
        )
