"""Checks on a paper bet's numbers (context/KALSHI_PLAN.md KX-D13, added by Cole 2026-12-23).

Price and cost come from the trader. These checks only refuse values that can't be real;
they don't recompute the fee exactly, because some Kalshi markets charge their own rate.

Pure: no database, network or clock.
"""

from decimal import ROUND_CEILING, Decimal

STRATEGIES = ("moneyline", "props")
SIDES = ("yes", "no")

# Kalshi's standard taker fee: 0.07 × contracts × price × (1 − price), rounded up to $0.0001.
TAKER_RATE = Decimal("0.07")
CENT_HUNDREDTH = Decimal("0.0001")


def max_fee(contracts: int, price: Decimal) -> Decimal:
    """The highest fee a bet of this size and price can carry."""
    raw = TAKER_RATE * contracts * price * (1 - price)
    return raw.quantize(CENT_HUNDREDTH, rounding=ROUND_CEILING)


def number_problem(price: Decimal, chance: Decimal, contracts: int, cost: Decimal) -> str | None:
    """Why these numbers can't belong to a real bet, or None when they can."""
    if not 0 < price < 1:
        return "price must be between 0 and 1"
    if not 0 < chance < 1:
        return "chance must be between 0 and 1"
    if contracts < 1:
        return "contracts must be at least 1"
    paid = contracts * price
    if cost < paid:
        return f"cost {cost} is less than contracts × price ({paid})"
    if cost > paid + max_fee(contracts, price):
        return f"cost {cost} is more than contracts × price plus the highest fee"
    return None
