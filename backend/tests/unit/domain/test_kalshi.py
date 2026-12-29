"""KX-D13: impossible numbers are refused, real ones never are. KX-D15: only NBA
markets for the game they are sent with."""

import math
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from app.domain.kalshi import (
    RecordBet,
    event_code,
    market_problem,
    max_fee,
    number_problem,
    paper_result,
    parse_decimal,
    record,
    text_problem,
    timing,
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


# --- K2: paper results and the record, worked out by hand -----------------------------------


@pytest.mark.parametrize(
    "contracts,side,cost,value,payout,profit,outcome",
    [
        # 3 YES at 61¢ + $0.05 fee = $1.88; YES wins: 3 × $1 − 1.88 = +1.12
        (3, "yes", "1.8800", "1", "3", "1.1200", "won"),
        # 3 NO at 50¢ + $0.0525 fee = $1.5525; YES wins, so NO pays 0: −1.5525
        (3, "no", "1.5525", "1", "0", "-1.5525", "lost"),
        # 4 NO at 45¢ + $0.0693 = $1.8693; NO wins (value 0): 4 × $1 − 1.8693 = +2.1307
        (4, "no", "1.8693", "0", "4", "2.1307", "won"),
        # Settled at 12.3456¢ for YES: 4 × 0.123456 = 0.493824; − 1.8693 = −1.375476
        (4, "yes", "1.8693", "0.123456", "0.493824", "-1.375476", "settled_partway"),
        # The same market as a NO: 4 × 0.876544 = 3.506176; − 1.8693 = +1.636876
        (4, "no", "1.8693", "0.123456", "3.506176", "1.636876", "settled_partway"),
    ],
)
def test_paper_result_by_hand(contracts, side, cost, value, payout, profit, outcome):
    r = paper_result(contracts, side, D(cost), D(value))
    assert (r.payout, r.profit, r.outcome) == (D(payout), D(profit), outcome)


def test_timing():
    t = datetime(2026, 12, 29, 0, 0, tzinfo=UTC)
    tip = datetime(2026, 12, 29, 0, 30, tzinfo=UTC)
    assert timing(False, t, tip) == "on_time"
    assert timing(False, tip, tip) == "late"  # at the start is already late
    assert timing(False, t, None) == "unchecked"
    assert timing(True, t, None) == "imported"


def rb(strategy, timing_, contracts, side, cost, value):
    return RecordBet(strategy, timing_, contracts, side, D(cost), D(value) if value else None)


def test_record_by_hand():
    """Moneyline: +1.12 (won) and −1.5525 (lost) → 2 bets, $3.4325 in, −$0.4325, return
    −0.4325 / 3.4325 = −0.12600 → −0.1260. Props: +2.1307 (won), −1.375476 (partway), one
    pending → 2 bets, $3.7386 in, +$0.755224, return 0.2020. Together: 4 bets, $7.1711 in,
    +$0.322724, return 0.0450 (0.04500…). Imported: +1.12 on its own line. One late and one
    unchecked bet are left out, settled or not."""
    r = record(
        [
            rb("moneyline", "on_time", 3, "yes", "1.8800", "1"),
            rb("moneyline", "on_time", 3, "no", "1.5525", "1"),
            rb("props", "on_time", 4, "no", "1.8693", "0"),
            rb("props", "on_time", 4, "yes", "1.8693", "0.123456"),
            rb("props", "on_time", 2, "yes", "1.0000", None),
            rb("props", "late", 4, "no", "1.8693", "0"),
            rb("moneyline", "unchecked", 3, "yes", "1.8800", "1"),
            rb("moneyline", "imported", 3, "yes", "1.8800", "1"),
        ]
    )
    ml, pr, tot, imp = r.moneyline, r.props, r.total, r.imported
    assert (ml.bets, ml.won, ml.lost, ml.settled_partway, ml.pending) == (2, 1, 1, 0, 0)
    assert (ml.money_in, ml.profit, ml.return_on_cost) == (D("3.4325"), D("-0.4325"), D("-0.1260"))
    assert (pr.bets, pr.won, pr.lost, pr.settled_partway, pr.pending) == (2, 1, 0, 1, 1)
    assert (pr.money_in, pr.profit, pr.return_on_cost) == (D("3.7386"), D("0.755224"), D("0.2020"))
    assert (tot.bets, tot.won, tot.lost, tot.settled_partway, tot.pending) == (4, 2, 1, 1, 1)
    assert (tot.money_in, tot.profit, tot.return_on_cost) == (
        D("7.1711"),
        D("0.322724"),
        D("0.0450"),
    )
    assert (imp.bets, imp.won, imp.profit) == (1, 1, D("1.1200"))
    assert (r.late, r.unchecked) == (1, 1)


def test_empty_record():
    r = record([])
    assert r.total.bets == 0 and r.total.return_on_cost is None
