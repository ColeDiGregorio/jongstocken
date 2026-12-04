"""Personal and shared portfolios (context/PLAN.md, "The money"). Computed from picks,
rollovers and stored prices; never stored.

- Personal: $1 in each stock the player picked, held forever.
- Shared: the real holdings, $1 × 3 people in every pick. It holds only stocks someone
  actually picked (a missed pick's picks-value credit is for scoring only).

A stock that stopped trading is cash at its last close until its picker rolls it over;
a rollover waiting for its open is still cash.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.db.models import Participant, Security
from app.domain.calendar import last_closed_session
from app.services.errors import NotFoundError
from app.services.valuation import LegInfo, Position, held_positions, value_positions

PLAYERS_PER_PICK = Decimal(3)  # each of the three puts $1 into every pick


@dataclass(frozen=True)
class PositionView:
    position: Position
    participant: Participant
    picked_ticker: str  # the stock as picked
    holding: LegInfo  # what the position holds at as_of (the pick's stock or a rollover)
    status: str  # held | cash (stopped trading, can be rolled) | rolling (cash until the open)
    rolling_into: LegInfo | None  # status rolling: the stock it buys at its next open
    cost: Decimal
    value: Decimal

    @property
    def gain(self) -> Decimal:
        return self.value - self.cost


@dataclass(frozen=True)
class PendingView:
    """A pick bought after as_of (its first open isn't stored yet): not valued yet."""

    position: Position
    participant: Participant
    ticker: str


@dataclass(frozen=True)
class PortfolioView:
    participant: Participant | None  # None for the shared portfolio
    as_of: date | None
    positions: list[PositionView]
    not_yet_priced: list[PendingView]

    @property
    def dollars_in(self) -> Decimal:
        return sum((p.cost for p in self.positions), Decimal(0))

    @property
    def value(self) -> Decimal:
        return sum((p.value for p in self.positions), Decimal(0))

    @property
    def gain(self) -> Decimal:
        return self.value - self.dollars_in

    @property
    def cash(self) -> Decimal:
        return sum((p.value for p in self.positions if p.status != "held"), Decimal(0))


def _view(
    session: Session, position: Position, as_of: date, cost: Decimal, value: Decimal
) -> PositionView:
    bought = [leg for leg in position.legs if leg.bought_on <= as_of]
    holding = bought[-1]
    later = position.legs[len(bought) :]
    stopped = holding.last_trade_date is not None and holding.last_trade_date <= as_of
    if later:
        status = "rolling"
    elif stopped:
        status = "cash"
    else:
        status = "held"
    return PositionView(
        position=position,
        participant=session.get_one(Participant, position.pick.participant_id),
        picked_ticker=session.get_one(Security, position.pick.security_id).ticker,
        holding=holding,
        status=status,
        rolling_into=later[0] if later else None,
        cost=cost,
        value=value,
    )


def _portfolio(
    session: Session, now: datetime, participant: Participant | None, amount: Decimal
) -> PortfolioView:
    positions = held_positions(session, participant.id if participant else None)
    valuation = value_positions(session, positions, last_closed_session(now), amount)
    views = [
        _view(session, p, valuation.as_of, amount, valuation.values[p.pick.id])  # type: ignore[arg-type]
        for p in positions
        if p.pick.id in valuation.values
    ]
    pending = [
        PendingView(
            p,
            session.get_one(Participant, p.pick.participant_id),
            session.get_one(Security, p.pick.security_id).ticker,
        )
        for p in valuation.not_yet_priced
    ]
    return PortfolioView(participant, valuation.as_of, views, pending)


def personal(session: Session, participant_id: int, now: datetime) -> PortfolioView:
    """$1 in each stock the player picked."""
    participant = session.get(Participant, participant_id)
    if participant is None:
        raise NotFoundError("unknown_participant", f"There is no player {participant_id}.")
    return _portfolio(session, now, participant, Decimal(1))


def shared(session: Session, now: datetime) -> PortfolioView:
    """The real holdings: $3 in every pick anyone made."""
    return _portfolio(session, now, None, PLAYERS_PER_PICK)
