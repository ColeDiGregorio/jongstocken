"""What a $1 position is worth on a given day (context/PLAN.md, "The money"). Pure.

A position starts as $1 in the picked stock, bought at the week's first open, and is held
forever. If the stock stops trading it is frozen as cash at its last close; its picker may
roll that cash into a new stock, bought at a later day's open (a rollover). So a position is
a chain of legs: the pick's stock, then each rollover in order.

Used for the picks-value metric (standings.py) and, in phase 8, the personal ($1 per pick)
and shared ($3 per pick) portfolios.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.domain.calendar import trading_days
from app.domain.scoring import Bar, growth


@dataclass(frozen=True)
class Leg:
    security_id: int
    bought_on: date  # trading day bought, at that day's open
    buy_price: Decimal  # that open
    last_trade_date: date | None = None  # set once the stock stopped trading


def check_legs(legs: Sequence[Leg]) -> None:
    if not legs:
        raise ValueError("a position needs at least one leg")
    for prev, nxt in zip(legs, legs[1:], strict=False):
        if prev.last_trade_date is None or nxt.bought_on <= prev.last_trade_date:
            raise ValueError("a rollover must come after the previous stock stopped trading")


def position_value(
    legs: Sequence[Leg],
    bars: Mapping[int, Mapping[date, Bar]],
    as_of: date,
    amount: Decimal = Decimal(1),
) -> Decimal:
    """Value at the close of `as_of` (or the last trading day before it) of `amount` put
    into legs[0]. `bars` maps security id → trading day → stored bar and must cover every
    trading day each leg was held up to `as_of`. Not rounded."""
    check_legs(legs)
    if as_of < legs[0].bought_on:
        raise ValueError(f"position bought on {legs[0].bought_on}, after {as_of}")
    value = amount
    for leg in legs:
        if leg.bought_on > as_of:
            break  # still cash, waiting for this rollover
        last = as_of if leg.last_trade_date is None else min(as_of, leg.last_trade_date)
        days = trading_days(leg.bought_on, last)
        value *= growth(bars.get(leg.security_id, {}), days, leg.buy_price)
    return value
