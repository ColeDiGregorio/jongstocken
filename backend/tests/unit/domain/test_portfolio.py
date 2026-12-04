"""Value of a $1 position: splits, a stock that stops trading (cash), rollovers."""

from datetime import date
from decimal import Decimal as Dec

import pytest

from app.domain.calendar import trading_days
from app.domain.portfolio import Leg, position_value
from app.domain.scoring import Bar, MissingPriceError

A, B = 1, 2


def series(first: date, last: date, buy_open: str, closes: dict[date, str], splits=None):
    """A bar for every trading day first..last; each close is the latest given."""
    out, close = {}, None
    for d in trading_days(first, last):
        close = closes.get(d, close)
        open_ = buy_open if d == first else close
        out[d] = Bar(d, Dec(open_), Dec(close), Dec((splits or {}).get(d, 1)))
    return out


DEC8, DEC10, DEC11, DEC14, DEC15, DEC18, DEC31 = (
    date(2026, 12, d) for d in (8, 10, 11, 14, 15, 18, 31)
)


def test_plain_holding():
    bars = {A: series(DEC8, DEC31, "100", {DEC8: "110"})}
    assert position_value([Leg(A, DEC8, Dec("100"))], bars, DEC31) == Dec("1.1")


def test_split_while_held():
    # 2-for-1 on Dec 15, then trades at 55: 55 × 2 / 100 = 1.10
    bars = {A: series(DEC8, DEC31, "100", {DEC8: "110", DEC15: "55"}, {DEC15: "2"})}
    assert position_value([Leg(A, DEC8, Dec("100"))], bars, DEC31) == Dec("1.1")
    assert position_value([Leg(A, DEC8, Dec("100"))], bars, DEC14) == Dec("1.1")


def test_weekend_uses_last_close_before_it():
    bars = {A: series(DEC8, DEC11, "100", {DEC8: "101", DEC11: "104"})}
    saturday = date(2026, 12, 12)
    assert position_value([Leg(A, DEC8, Dec("100"))], bars, saturday) == Dec("1.04")


def test_stopped_stock_is_cash_at_last_close():
    bars = {A: series(DEC8, DEC10, "100", {DEC8: "120"})}  # no bars after Dec 10
    legs = [Leg(A, DEC8, Dec("100"), last_trade_date=DEC10)]
    assert position_value(legs, bars, DEC31) == Dec("1.2")


def test_rollover_into_new_stock():
    """A stops Dec 10 at 120 → $1.20 cash. Rolled into B at Dec 14's open of 40, which
    closes at 50 on Dec 18: 1.20 × 50 / 40 = 1.50."""
    bars = {
        A: series(DEC8, DEC10, "100", {DEC8: "120"}),
        B: series(DEC14, DEC18, "40", {DEC14: "45", DEC18: "50"}),
    }
    legs = [Leg(A, DEC8, Dec("100"), last_trade_date=DEC10), Leg(B, DEC14, Dec("40"))]
    assert position_value(legs, bars, DEC18) == Dec("1.5")
    assert position_value(legs, bars, DEC11) == Dec("1.2")  # cash, before the rollover


def test_shared_portfolio_holds_three_dollars():
    bars = {A: series(DEC8, DEC31, "100", {DEC8: "110"})}
    assert position_value([Leg(A, DEC8, Dec("100"))], bars, DEC31, amount=Dec(3)) == Dec("3.3")


def test_missing_price_is_an_error():
    bars = {A: series(DEC8, DEC31, "100", {DEC8: "110"})}
    del bars[A][DEC15]
    with pytest.raises(MissingPriceError):
        position_value([Leg(A, DEC8, Dec("100"))], bars, DEC31)


def test_invalid_positions():
    bars = {A: series(DEC8, DEC31, "100", {DEC8: "110"})}
    with pytest.raises(ValueError, match="after the previous stock stopped"):
        position_value([Leg(A, DEC8, Dec("100")), Leg(B, DEC14, Dec("40"))], bars, DEC31)
    with pytest.raises(ValueError, match="bought on"):
        position_value([Leg(A, DEC10, Dec("100"))], bars, DEC8)
    with pytest.raises(ValueError, match="at least one leg"):
        position_value([], bars, DEC31)
