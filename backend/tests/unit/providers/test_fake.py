from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from app.config import Settings
from app.domain.calendar import trading_days
from app.providers import build_provider
from app.providers.base import DailyBar, TickerNotFoundError
from app.providers.fake import FakeProvider
from app.providers.tiingo import TiingoProvider


def test_synthetic_prices_are_deterministic_and_on_trading_days_only():
    first, last = date(2026, 11, 23), date(2026, 12, 4)
    a = FakeProvider().daily_bars("AAPL", first, last)
    b = FakeProvider().daily_bars("aapl", first, last)
    assert a == b
    assert [x.trade_date for x in a] == list(trading_days(first, last))  # no Thanksgiving
    assert all(isinstance(x.close, Decimal) and x.close > 0 for x in a)
    assert FakeProvider().daily_bars("MSFT", first, last) != a


def test_synthetic_prices_do_not_depend_on_requested_range():
    week = FakeProvider().daily_bars("NVDA", date(2026, 12, 7), date(2026, 12, 11))
    wider = FakeProvider().daily_bars("NVDA", date(2026, 11, 1), date(2026, 12, 31))
    assert week == [x for x in wider if date(2026, 12, 7) <= x.trade_date <= date(2026, 12, 11)]


def test_given_bars_win_over_synthetic():
    bar = DailyBar(date(2026, 12, 8), Decimal("10"), Decimal("11"), Decimal("1"), 5)
    fake = FakeProvider(bars={"zzz": [bar]})
    assert fake.daily_bars("ZZZ", date(2026, 12, 1), date(2026, 12, 31)) == [bar]
    assert fake.calls[-1] == ("daily_bars", "ZZZ", "2026-12-01", "2026-12-31")


def test_unknown_ticker():
    with pytest.raises(TickerNotFoundError):
        FakeProvider().daily_bars("NOPE", date(2026, 12, 1), date(2026, 12, 2))


def test_default_listing_includes_rejects_for_dev():
    listings = FakeProvider().supported_tickers()
    kinds = {lst.ticker: (lst.asset_type, lst.exchange) for lst in listings}
    assert kinds["SPY"] == ("ETF", "NYSE")
    assert kinds["NSRGY"][1] == "PINK"
    assert kinds["AAPL"] == ("Stock", "NASDAQ")


def test_live_quotes_given_or_latest_close():
    now = datetime(2026, 12, 9, 15, tzinfo=UTC)
    fake = FakeProvider(quotes={"AAPL": Decimal("200.5")}, clock=lambda: now)
    quotes = {q.ticker: q for q in fake.live_quotes(["AAPL", "MSFT", "NOPE"])}
    assert quotes["AAPL"].price == Decimal("200.5")
    (msft_today,) = fake.daily_bars("MSFT", date(2026, 12, 9), date(2026, 12, 9))
    assert quotes["MSFT"].price == msft_today.close
    assert "NOPE" not in quotes


def test_factory_picks_provider_from_settings():
    assert isinstance(build_provider(Settings(_env_file=None, price_provider="fake")), FakeProvider)
    tiingo = build_provider(Settings(_env_file=None, price_provider="tiingo", tiingo_api_key="k"))
    assert isinstance(tiingo, TiingoProvider)
