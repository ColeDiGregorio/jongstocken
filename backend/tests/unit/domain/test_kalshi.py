"""KX-D13: impossible numbers are refused, real ones never are."""

import math
from decimal import Decimal

import pytest

from app.domain.kalshi import max_fee, number_problem

D = Decimal


def trader_fee(n: int, p: float) -> float:
    """The trader's own fee (script 113), floats and all."""
    return math.ceil(round(700 * n * p * (1 - p), 6)) / 10000


def test_max_fee_matches_kalshi_examples():
    assert max_fee(3, D("0.5")) == D("0.0525")  # the plan's example: cost 1.5525
    assert max_fee(10, D("0.5")) == D("0.1750")
    assert max_fee(2, D("0.92")) == D("0.0104")  # rounded up, never down


def test_every_bet_the_trader_can_make_passes():
    """Every price from 1¢ to 99¢ and every size up to 40 contracts, with the cost the
    trader computes, is accepted."""
    for cents in range(1, 100):
        p = cents / 100
        for n in range(1, 41):
            cost = D(str(round(n * p + trader_fee(n, p), 4)))
            assert number_problem(D(str(p)), D("0.55"), n, cost) is None, (n, p, cost)


@pytest.mark.parametrize(
    "price,chance,contracts,cost,why",
    [
        ("0", "0.5", 1, "0", "price"),
        ("1", "0.5", 1, "1", "price"),
        ("1.2", "0.5", 1, "1.2", "price"),
        ("0.5", "0", 1, "0.5", "chance"),
        ("0.5", "1", 1, "0.5", "chance"),
        ("0.5", "0.5", 0, "0", "contracts"),
        ("0.5", "0.5", 3, "1.4999", "less than"),
        ("0.5", "0.5", 3, "1.5526", "more than"),
        ("0.5", "0.5", 3, "15.0000", "more than"),
    ],
)
def test_impossible_numbers_refused(price, chance, contracts, cost, why):
    problem = number_problem(D(price), D(chance), contracts, D(cost))
    assert problem is not None and why in problem


def test_cost_bounds_are_inclusive():
    assert number_problem(D("0.5"), D("0.5"), 3, D("1.5")) is None  # no fee at all
    assert number_problem(D("0.5"), D("0.5"), 3, D("1.5525")) is None  # the full fee
