"""Response models shared by the feature routers. Times are shown in America/New_York."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.db.models import Participant, Week
from app.domain.calendar import to_eastern
from app.services.weeks import PickView, WeekView
from app.services.wheel_board import WheelWeekView
from app.services.wildcard import Seen
from app.services.wildcard_board import WildcardPickView, WildcardWeekView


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


class WildcardRuleOut(BaseModel):
    kind: Literal["ticker_starts", "ticker_length", "sector", "market_cap"]
    label: str  # what players see, e.g. "Four-letter tickers"
    params: dict  # e.g. {"letter": "A"}, {"length": 4}, {"group": "technology"}
    drawn_at: datetime


class SeenOut(BaseModel):
    """What Finnhub said when the stock was checked (sector and market-cap rules)."""

    industry: str | None
    market_cap: Decimal | None  # dollars
    as_of: datetime | None

    @classmethod
    def of(cls, s: Seen | None) -> "SeenOut | None":
        return (
            None if s is None else cls(industry=s.industry, market_cap=s.market_cap, as_of=s.as_of)
        )


class WildcardPickOut(BaseModel):
    participant: ParticipantOut
    ticker: str
    wager: int
    seen: SeenOut | None  # None for a ticker rule
    submitted_at: datetime
    updated_at: datetime
    entered: bool | None  # null until the week is final
    why_not: Literal["missed_regular_pick", "stopped_before_week"] | None
    start_price: Decimal | None  # official, once scored
    end_price: Decimal | None
    return_pct: Decimal | None
    place: int | None  # among entrants, once scored
    points: int | None  # once scored; 0 when not entered

    @classmethod
    def fields(cls, v: WildcardPickView) -> dict:
        return dict(
            participant=ParticipantOut.of(v.participant),
            ticker=v.ticker,
            wager=v.wager,
            seen=SeenOut.of(v.seen),
            submitted_at=to_eastern(v.submitted_at),
            updated_at=to_eastern(v.updated_at),
            entered=v.entered,
            why_not=v.why_not,
            start_price=v.start_price,
            end_price=v.end_price,
            return_pct=v.return_pct,
            place=v.place,
            points=v.points,
        )


class WildcardWeekOut(BaseModel):
    """The Wildcard in one week (context/WILDCARD_PLAN.md): an optional side game. Its
    points never count in Standings."""

    # not_drawn: no rule yet | open: taking picks | running: locked | scoring: final, a
    # return missing | scored: points are final
    status: Literal["not_drawn", "open", "running", "scoring", "scored"]
    rule: WildcardRuleOut | None
    picks: list[WildcardPickOut]

    @classmethod
    def of(cls, v: WildcardWeekView) -> "WildcardWeekOut":
        return cls(
            status=v.status,  # type: ignore[arg-type]
            rule=WildcardRuleOut(
                kind=v.rule.kind,  # type: ignore[arg-type]
                label=v.rule.label,
                params=dict(v.rule.params),
                drawn_at=to_eastern(v.rule.drawn_at),
            )
            if v.rule
            else None,
            picks=[WildcardPickOut(**WildcardPickOut.fields(p)) for p in v.picks],
        )


class WeekOut(WeekSummaryOut):
    picks_open_at: datetime
    accepting_picks: bool
    picks: list[PickOut]
    missing: list[ParticipantOut]
    wheel: WheelWeekOut
    wildcard: WildcardWeekOut

    @classmethod
    def of_view(cls, v: WeekView) -> "WeekOut":
        return cls(
            **WeekSummaryOut.of(v.week).model_dump(),
            picks_open_at=to_eastern(v.picks_open_at),
            accepting_picks=v.accepting_picks,
            picks=[PickOut.of(p) for p in v.picks],
            missing=[ParticipantOut.of(p) for p in v.missing],
            wheel=WheelWeekOut.of(v.wheel),
            wildcard=WildcardWeekOut.of(v.wildcard),
        )
