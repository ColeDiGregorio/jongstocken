"""KX-D13: impossible numbers are refused, real ones never are. KX-D15: only NBA
markets for the game they are sent with."""

import math
from datetime import date
from decimal import Decimal

import pytest

from app.domain.kalshi import (
    event_code,
    market_problem,
    max_fee,
    number_problem,
    parse_decimal,
    text_problem,
)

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


# --- KX-D15: the market, and numbers as the trader sends them -------------------------------

DEC28 = date(2026, 12, 28)


def test_event_code_matches_the_trader():
    """113 and 115 build it as f"{day:%y%b%d}".upper() + away + home."""
    assert event_code(DEC28, "LAL", "BOS") == "26DEC28LALBOS"
    assert event_code(date(2027, 1, 5), "NYK", "MIA") == "27JAN05NYKMIA"


@pytest.mark.parametrize(
    "market,strategy",
    [
        ("KXNBAGAME-26DEC28LALBOS-BOS", "moneyline"),
        ("KXNBAGAME-26DEC28LALBOS-LAL", "moneyline"),
        ("KXNBAPTS-26DEC28LALBOS-BOSJTATUM0-25", "props"),
        ("KXNBAREB-26DEC28LALBOS-LALAREAVES15-8", "props"),
        ("KXNBAAST-26DEC28LALBOS-BOSX-5", "props"),
        ("KXNBA3PT-26DEC28LALBOS-LALX-3", "props"),
    ],
)
def test_real_shaped_markets_pass(market, strategy):
    assert market_problem(market, strategy, "LAL@BOS", DEC28) is None


@pytest.mark.parametrize(
    "market,strategy",
    [
        ("KXNBAPTS-26DEC28NYKMIA-MIAX-20", "props"),  # another game
        ("KXNBAPTS-26DEC29LALBOS-BOSX-20", "props"),  # another day
        ("KXBTCD-26DEC2817-T95000", "props"),  # not the NBA
        ("KXNBAGAME-26DEC28LALBOS-BOS", "props"),  # series and strategy disagree
        ("KXNBAPTS-26DEC28LALBOS-BOSX-20", "moneyline"),
        ("KXNBAGAME-26DEC28LALBOS-BOS-1", "moneyline"),
        ("KXNBAPTS-26DEC28LALBOS--20", "props"),
        ("kxnbapts-26dec28lalbos-bosx-20", "props"),
    ],
)
def test_other_markets_refused(market, strategy):
    assert market_problem(market, strategy, "LAL@BOS", DEC28) is not None


@pytest.mark.parametrize(
    "text,places,want",
    [
        ("0.5", 4, "0.5"),
        ("0.5000", 4, "0.5000"),
        ("12", 4, "12"),
        ("0.12345678", 8, "0.12345678"),
        ("0.12345", 4, None),
        ("-0.5", 4, None),
        ("+0.5", 4, None),
        ("1e-1", 4, None),
        ("NaN", 4, None),
        (".5", 4, None),
        ("0.", 4, None),
        ("", 4, None),
        ("0.5 ", 4, None),
    ],
)
def test_parse_decimal(text, places, want):
    got = parse_decimal(text, places)
    assert (str(got) if got is not None else None) == want


def test_control_characters_refused():
    assert text_problem("ok", None) is None
    assert text_problem("a\x00b") is not None
    assert text_problem("fine", "tab\there") is not None


def test_contract_limit():
    assert number_problem(D("0.5"), D("0.5"), 100_001, D("50000.5")) is not None
