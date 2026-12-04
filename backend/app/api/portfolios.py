"""GET /portfolios/shared, GET /portfolios/{participant_id},
POST /portfolios/{participant_id}/rollovers.

Dollar values are decimal strings (never floats).
"""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, status
from pydantic import BaseModel, Field

from app.api.deps import NowDep, PlayerDep, SessionDep
from app.api.schemas import ParticipantOut
from app.services import portfolios as svc
from app.services.rollovers import RolloverView, request_rollover
from app.services.valuation import LegInfo

router = APIRouter(tags=["portfolios"])


class LegOut(BaseModel):
    ticker: str  # today's ticker (after any renames)
    bought_on: date  # at that day's open
    buy_price: Decimal | None  # null until that open is stored
    last_trade_date: date | None  # set once the stock stopped trading

    @classmethod
    def of(cls, leg: LegInfo) -> "LegOut":
        return cls(
            ticker=leg.ticker,
            bought_on=leg.bought_on,
            buy_price=leg.start_price,
            last_trade_date=leg.last_trade_date,
        )


class PositionOut(BaseModel):
    week_id: int
    participant: ParticipantOut
    picked_ticker: str
    status: str  # held | cash (stopped trading; can be rolled over) | rolling (cash until the open)
    holding: LegOut  # what it holds now
    rolling_into: LegOut | None
    rollovers: list[LegOut]  # every rollover, oldest first
    cost: Decimal
    value: Decimal
    gain: Decimal

    @classmethod
    def of(cls, v: svc.PositionView) -> "PositionOut":
        return cls(
            week_id=v.position.week.id,
            participant=ParticipantOut.of(v.participant),
            picked_ticker=v.picked_ticker,
            status=v.status,
            holding=LegOut.of(v.holding),
            rolling_into=LegOut.of(v.rolling_into) if v.rolling_into else None,
            rollovers=[LegOut.of(leg) for leg in v.position.legs[1:]],
            cost=v.cost,
            value=v.value,
            gain=v.gain,
        )


class PendingOut(BaseModel):
    week_id: int
    participant: ParticipantOut
    ticker: str
    bought_on: date


class PortfolioOut(BaseModel):
    participant: ParticipantOut | None  # null for the shared portfolio
    valued_as_of: date | None  # the close values are measured at
    dollars_in: Decimal
    value: Decimal
    gain: Decimal
    cash: Decimal  # part of value held as cash (stopped stocks, rollovers waiting)
    positions: list[PositionOut]  # oldest week first
    not_yet_priced: list[PendingOut]  # bought after valued_as_of; not in the totals yet

    @classmethod
    def of(cls, v: svc.PortfolioView) -> "PortfolioOut":
        return cls(
            participant=ParticipantOut.of(v.participant) if v.participant else None,
            valued_as_of=v.as_of,
            dollars_in=v.dollars_in,
            value=v.value,
            gain=v.gain,
            cash=v.cash,
            positions=[PositionOut.of(p) for p in v.positions],
            not_yet_priced=[
                PendingOut(
                    week_id=p.position.week.id,
                    participant=ParticipantOut.of(p.participant),
                    ticker=p.ticker,
                    bought_on=p.position.bought_on,
                )
                for p in v.not_yet_priced
            ],
        )


class RolloverIn(BaseModel):
    week_id: int = Field(description="The week of the pick whose position is rolled")
    ticker: str = Field(min_length=1, max_length=30, examples=["AAPL"])


class RolloverOut(BaseModel):
    week_id: int
    participant: ParticipantOut
    sold_ticker: str  # the stock that stopped trading
    ticker: str  # the stock bought
    rolled_on: date  # bought at this day's open
    start_price: Decimal | None  # null until that open is stored (after 6:00 PM ET that day)

    @classmethod
    def of(cls, v: RolloverView) -> "RolloverOut":
        return cls(
            week_id=v.week_id,
            participant=ParticipantOut.of(v.participant),
            sold_ticker=v.sold_ticker,
            ticker=v.ticker,
            rolled_on=v.rollover.rolled_on,
            start_price=v.rollover.start_price,
        )


# Declared before /portfolios/{participant_id} so "shared" isn't read as an id.
@router.get("/portfolios/shared", response_model=PortfolioOut)
def shared_portfolio(session: SessionDep, now: NowDep) -> PortfolioOut:
    """The real holdings: $1 × 3 people in every pick, held forever."""
    return PortfolioOut.of(svc.shared(session, now))


@router.get("/portfolios/{participant_id}", response_model=PortfolioOut)
def personal_portfolio(participant_id: int, session: SessionDep, now: NowDep) -> PortfolioOut:
    """$1 in each stock the player picked, held forever; stopped stocks shown as cash."""
    return PortfolioOut.of(svc.personal(session, participant_id, now))


@router.post(
    "/portfolios/{participant_id}/rollovers",
    response_model=RolloverOut,
    status_code=status.HTTP_201_CREATED,
)
def post_rollover(
    participant_id: int,
    body: RolloverIn,
    session: SessionDep,
    player: PlayerDep,
    now: NowDep,
) -> RolloverOut:
    """Roll your frozen position (its stock stopped trading) into a new stock, bought at the
    next trading day's open. Refused for someone else's position, a stock still trading,
    a position already rolling, and a ticker that isn't an allowed US common stock."""
    view = request_rollover(
        session,
        participant_id=participant_id,
        player=player,
        week_id=body.week_id,
        raw_ticker=body.ticker,
        now=now,
    )
    session.commit()
    return RolloverOut.of(view)
