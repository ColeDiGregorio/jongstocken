"""Valuing $1 positions from stored prices: picks value (standings) and portfolios.

A position is one pick, held forever: the pick's stock bought at its week's first open,
then each rollover in order (domain/portfolio.py does the math). The Wheel's positions
(services/wheel_board.py) are valued the same way; anything with `key`, `legs` and
`bought_on` can be.

Every position in one answer is valued as of the same day, `as_of`: the latest trading day,
up to the day asked for, on which every needed price is stored. Prices arrive after each
close (fetch_prices at 6:00 PM ET, then evening batches), so between the close and the
fetch `as_of` is the day before. A stock that keeps failing (reconcile flags it) holds
`as_of` back until Cole marks it renamed or delisted.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol

from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Pick, Security, Week
from app.domain.calendar import previous_trading_day
from app.domain.portfolio import Leg, position_value
from app.domain.scoring import Bar, MissingPriceError
from app.services.prices import current_security, last_trade_date, stored_bars

VALUE_PLACES = Decimal("0.00000001")


def round_value(value: Decimal) -> Decimal:
    return value.quantize(VALUE_PLACES, ROUND_HALF_UP)


@dataclass(frozen=True)
class LegInfo:
    security: Security  # the row the pick or rollover points to
    ticker: str  # its ticker today (after any renames)
    bought_on: date  # bought at this trading day's open
    start_price: Decimal | None  # the buy-day open; None until it is stored
    last_trade_date: date | None  # set once the stock stopped trading


@dataclass(frozen=True)
class Position:
    pick: Pick
    week: Week
    legs: tuple[LegInfo, ...]  # the pick's stock, then each rollover

    @property
    def bought_on(self) -> date:
        return self.legs[0].bought_on

    @property
    def key(self) -> int:
        """Values are keyed by this: the pick's id."""
        return self.pick.id


class Valued(Protocol):
    """What value_positions needs from a position."""

    @property
    def key(self) -> int: ...

    @property
    def legs(self) -> tuple[LegInfo, ...]: ...

    @property
    def bought_on(self) -> date: ...


def stopped_before_week(session: Session, pick: Pick, week: Week) -> bool:
    """The pick's stock stopped trading before its week began: never bought, counts as a
    missed pick (decided by Cole 2026-12-03, phase 7)."""
    end = last_trade_date(session, session.get_one(Security, pick.security_id))
    return end is not None and end < week.start_date


def _leg(session: Session, security: Security, bought_on: date, price: Decimal | None) -> LegInfo:
    return LegInfo(
        security=security,
        ticker=current_security(session, security).ticker,
        bought_on=bought_on,
        start_price=price,
        last_trade_date=last_trade_date(session, security),
    )


def load_position(session: Session, pick: Pick, week: Week) -> Position:
    picked = session.get_one(Security, pick.security_id)
    first = stored_bars(session, picked, week.start_date, week.start_date).get(week.start_date)
    legs = [_leg(session, picked, week.start_date, first.open if first else None)]
    for r in repo.list_rollovers(session, pick.id):
        legs.append(
            _leg(session, session.get_one(Security, r.to_security_id), r.rolled_on, r.start_price)
        )
    return Position(pick, week, tuple(legs))


def held_positions(session: Session, participant_id: int | None = None) -> list[Position]:
    """Every pick bought so far or about to be (locked and final weeks), oldest week first;
    one player's only if `participant_id` is given. Picks whose stock stopped before their
    week are left out (never bought)."""
    weeks = {w.id: w for w in repo.list_weeks_by_status(session, "locked", "final")}
    out = []
    for pick in repo.list_picks_in_weeks(session, weeks):
        if participant_id is not None and pick.participant_id != participant_id:
            continue
        week = weeks[pick.week_id]
        if not stopped_before_week(session, pick, week):
            out.append(load_position(session, pick, week))
    return sorted(out, key=lambda p: (p.week.start_date, p.pick.participant_id))


Bars = dict[int, dict[date, Bar]]


def _value(position: Valued, bars: Bars, as_of: date, amount: Decimal) -> Decimal:
    legs = []
    for info in position.legs:
        if info.bought_on > as_of:
            break  # still cash, waiting for this rollover's open
        price = info.start_price
        if price is None:
            raise MissingPriceError(info.bought_on)
        legs.append(Leg(info.security.id, info.bought_on, price, info.last_trade_date))
    return position_value(legs, bars, as_of, amount)


@dataclass(frozen=True)
class Valuation:
    as_of: date | None  # None when there was nothing to value
    values: dict[int, Decimal]  # position key (pick id) → value at as_of's close, 8 places
    not_yet_priced: list  # positions bought after as_of (e.g. this week's picks before 6 PM)


def value_positions(
    session: Session, positions: Iterable[Valued], target: date, amount: Decimal = Decimal(1)
) -> Valuation:
    """Value `amount` in each position as of `target` (a trading day), or the latest earlier
    trading day on which every price needed is stored."""
    positions = list(positions)
    if not positions:
        return Valuation(None, {}, [])
    firsts: dict[int, tuple[Security, date]] = {}
    for p in positions:
        for leg in p.legs:
            old = firsts.get(leg.security.id)
            first = leg.bought_on if old is None else min(old[1], leg.bought_on)
            firsts[leg.security.id] = (leg.security, first)
    bars: Bars = {
        sid: stored_bars(session, sec, first, target) if first <= target else {}
        for sid, (sec, first) in firsts.items()
    }
    as_of = target
    while True:
        try:
            values = {
                p.key: round_value(_value(p, bars, as_of, amount))
                for p in positions
                if p.bought_on <= as_of
            }
        except MissingPriceError as exc:
            as_of = previous_trading_day(min(exc.day, as_of))
            continue
        later = [p for p in positions if p.bought_on > as_of]
        return Valuation(as_of, values, later)
