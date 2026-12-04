"""Tiingo client against recorded responses (tests/fixtures/tiingo). No network."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import respx

from app.providers.base import ProviderError, RateLimitedError, TickerNotFoundError
from app.providers.rate_limit import RateLimiter
from app.providers.tiingo import API_URL, SUPPORTED_TICKERS_URL, TiingoProvider

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "tiingo"
KEY = "test-key-not-real"


def recorded(name: str) -> httpx.Response:
    body = json.loads((FIXTURES / name).read_text())
    return httpx.Response(body["status_code"], json=body["json"])


@pytest.fixture
def api():
    with respx.mock(assert_all_called=True) as router:
        yield router


@pytest.fixture
def tiingo():
    return TiingoProvider(KEY, RateLimiter(40, 900))


def test_daily_bars_split_week_parsed_exactly(api, tiingo):
    route = api.get(f"{API_URL}/tiingo/daily/nvda/prices").mock(
        return_value=recorded("daily_nvda_split.json")
    )
    bars = tiingo.daily_bars("NVDA", date(2024, 6, 5), date(2024, 6, 14))

    request = route.calls.last.request
    assert request.headers["Authorization"] == f"Token {KEY}"
    assert request.url.params["startDate"] == "2024-06-05"
    assert request.url.params["endDate"] == "2024-06-14"

    assert [b.trade_date for b in bars][:4] == [
        date(2024, 6, 5),
        date(2024, 6, 6),
        date(2024, 6, 7),
        date(2024, 6, 10),
    ]
    first, split_day = bars[0], bars[3]
    assert first.open == Decimal("1183.71")  # exact: parsed as Decimal, never float
    assert isinstance(first.open, Decimal)
    assert first.split_factor == Decimal("1.0")
    assert split_day.split_factor == Decimal("10.0")
    assert split_day.open == Decimal("120.37")

    # The plan's weekly return formula on raw prices gives NVDA's real gain for the week.
    growth = bars[-1].close
    for b in bars[1:]:
        growth *= b.split_factor
    assert (growth / first.open - 1).quantize(Decimal("0.0001")) == Decimal("0.1141")


def test_stale_bar_after_stock_stops_trading_has_zero_volume(api, tiingo):
    api.get(f"{API_URL}/tiingo/daily/twtr/prices").mock(
        return_value=recorded("daily_twtr_last_days.json")
    )
    bars = tiingo.daily_bars("TWTR", date(2022, 10, 24), date(2022, 11, 4))
    last_real, stale = bars[-2], bars[-1]
    assert last_real.trade_date == date(2022, 10, 27)
    assert last_real.volume > 0
    assert stale.trade_date == date(2022, 10, 28)
    assert stale.volume == 0
    assert stale.open == stale.close == last_real.close


def test_unknown_ticker(api, tiingo):
    api.get(f"{API_URL}/tiingo/daily/notarealtickerxyz/prices").mock(
        return_value=recorded("daily_unknown_ticker.json")
    )
    with pytest.raises(TickerNotFoundError) as exc:
        tiingo.daily_bars("NOTAREALTICKERXYZ", date(2024, 6, 5), date(2024, 6, 5))
    assert exc.value.ticker == "NOTAREALTICKERXYZ"


def test_ticker_meta_uses_tiingo_dash_form(api, tiingo):
    api.get(f"{API_URL}/tiingo/daily/brk-b").mock(return_value=recorded("meta_brk_b.json"))
    meta = tiingo.ticker_meta("BRK-B")
    assert meta.ticker == "BRK-B"
    assert meta.exchange == "NYSE"
    assert meta.name.startswith("Berkshire Hathaway")
    assert meta.start_date == date(1996, 5, 9)


def test_live_quotes_fall_back_to_tngo_last_after_hours(api, tiingo):
    route = api.get(f"{API_URL}/iex/").mock(return_value=recorded("iex_aapl_msft.json"))
    quotes = {q.ticker: q for q in tiingo.live_quotes(["AAPL", "MSFT"])}
    assert route.calls.last.request.url.params["tickers"] == "aapl,msft"
    assert set(quotes) == {"AAPL", "MSFT"}
    assert quotes["AAPL"].price == Decimal("346.85")
    assert quotes["AAPL"].as_of == datetime(2026, 12, 3, 21, 0, tzinfo=UTC)


def test_live_quotes_empty_list_makes_no_request(tiingo):
    with respx.mock(assert_all_called=False):
        assert tiingo.live_quotes([]) == []


def test_supported_tickers_from_zip_without_auth(api, tiingo):
    route = api.get(SUPPORTED_TICKERS_URL).mock(
        return_value=httpx.Response(
            200, content=(FIXTURES / "supported_tickers_sample.zip").read_bytes()
        )
    )
    rows = {r.ticker: r for r in tiingo.supported_tickers()}
    assert "Authorization" not in route.calls.last.request.headers
    assert rows["SPY"].asset_type == "ETF"
    assert rows["BRK-B"].exchange == "NYSE"
    assert rows["NSRGY"].exchange == "PINK"
    assert rows["TWTR"].end_date == date(2022, 10, 28)
    assert rows["AAPL"].start_date == date(1980, 12, 12)


def test_http_429_is_rate_limited(api, tiingo):
    api.get(f"{API_URL}/tiingo/daily/aapl").mock(return_value=httpx.Response(429, json={}))
    with pytest.raises(RateLimitedError):
        tiingo.ticker_meta("AAPL")


def test_allocation_message_is_rate_limited(api, tiingo):
    api.get(f"{API_URL}/tiingo/daily/aapl").mock(
        return_value=httpx.Response(
            200, json={"detail": "Error: You have run over your hourly request allocation."}
        )
    )
    with pytest.raises(RateLimitedError):
        tiingo.ticker_meta("AAPL")


def test_server_error_and_network_error(api, tiingo):
    api.get(f"{API_URL}/tiingo/daily/aapl").mock(
        side_effect=[httpx.Response(500, text="oops"), httpx.ConnectError("down")]
    )
    with pytest.raises(ProviderError):
        tiingo.ticker_meta("AAPL")
    with pytest.raises(ProviderError, match="ConnectError"):
        tiingo.ticker_meta("AAPL")


def test_our_cap_stops_requests_before_they_are_sent(tiingo):
    capped = TiingoProvider(KEY, RateLimiter(hourly_cap=1, daily_cap=900))
    with respx.mock(assert_all_called=True) as router:
        route = router.get(f"{API_URL}/tiingo/daily/brk-b").mock(
            return_value=recorded("meta_brk_b.json")
        )
        capped.ticker_meta("BRK-B")
        with pytest.raises(RateLimitedError, match="hourly"):
            capped.ticker_meta("BRK-B")
        assert route.call_count == 1


def test_missing_key_refused():
    with pytest.raises(ValueError, match="TIINGO_API_KEY"):
        TiingoProvider("", RateLimiter(40, 900))
