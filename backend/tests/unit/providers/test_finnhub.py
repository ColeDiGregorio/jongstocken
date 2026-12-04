"""Finnhub client and its call limiter, against recorded responses (tests/fixtures/finnhub).
No network."""

import json
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import respx

from app.providers.base import ProviderError, RateLimitedError
from app.providers.finnhub import (
    API_URL,
    FinnhubClient,
    FinnhubForbiddenError,
    WindowLimiter,
    finnhub_symbol,
)

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "finnhub"
KEY = "test-key-not-real"


def recorded(name: str) -> httpx.Response:
    body = json.loads((FIXTURES / name).read_text())
    return httpx.Response(body["status_code"], json=body["json"])


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def api():
    with respx.mock(assert_all_called=True) as router:
        yield router


@pytest.fixture
def client():
    return FinnhubClient(KEY, WindowLimiter())


def test_key_goes_in_header_not_url(api, client):
    route = api.get(f"{API_URL}/quote").mock(return_value=recorded("quote_aapl.json"))
    client.quote("AAPL")
    request = route.calls.last.request
    assert request.headers["X-Finnhub-Token"] == KEY
    assert KEY not in str(request.url)
    assert request.url.params["symbol"] == "AAPL"


def test_numbers_parsed_as_decimal(api, client):
    api.get(f"{API_URL}/quote").mock(return_value=recorded("quote_aapl.json"))
    quote = client.quote("AAPL")
    assert isinstance(quote["c"], Decimal)
    raw = json.loads((FIXTURES / "quote_aapl.json").read_text())["json"]
    assert quote["c"] == Decimal(str(raw["c"]))


def test_class_shares_use_finnhub_dot_form(api, client):
    route = api.get(f"{API_URL}/quote").mock(return_value=recorded("quote_brk_b.json"))
    client.quote("BRK-B")
    assert route.calls.last.request.url.params["symbol"] == "BRK.B"
    assert finnhub_symbol(" brk-b ") == "BRK.B"


def test_paid_endpoint_is_forbidden(api, client):
    api.get(f"{API_URL}/stock/candle").mock(return_value=recorded("candle_forbidden.json"))
    with pytest.raises(FinnhubForbiddenError):
        client.get("/stock/candle", {"symbol": "AAPL"})


def test_429_is_rate_limited(api, client):
    api.get(f"{API_URL}/quote").mock(return_value=httpx.Response(429, json={"error": "limit"}))
    with pytest.raises(RateLimitedError):
        client.quote("AAPL")


def test_server_error_and_network_error_are_provider_errors(api, client):
    api.get(f"{API_URL}/quote").mock(
        side_effect=[httpx.Response(502, text="bad gateway"), httpx.ConnectError("down")]
    )
    with pytest.raises(ProviderError):
        client.quote("AAPL")
    with pytest.raises(ProviderError):
        client.quote("AAPL")


def test_non_json_is_provider_error(api, client):
    api.get(f"{API_URL}/quote").mock(return_value=httpx.Response(200, text="<html>"))
    with pytest.raises(ProviderError):
        client.quote("AAPL")


def test_no_key_refused():
    with pytest.raises(ValueError):
        FinnhubClient("", WindowLimiter())


def test_limiter_per_second_cap():
    clock = FakeClock()
    limiter = WindowLimiter(per_minute=50, per_second=2, clock=clock)
    limiter.acquire()
    limiter.acquire()
    with pytest.raises(RateLimitedError) as err:
        limiter.acquire()
    assert 0 < err.value.retry_after <= 1
    clock.t += 1.0
    limiter.acquire()


def test_limiter_per_minute_cap_and_window():
    clock = FakeClock()
    limiter = WindowLimiter(per_minute=3, per_second=10, clock=clock)
    for _ in range(3):
        limiter.acquire()
        clock.t += 5
    with pytest.raises(RateLimitedError) as err:
        limiter.acquire()
    assert err.value.retry_after == pytest.approx(45)
    clock.t += 45
    limiter.acquire()  # the first call left the window


def test_refused_call_is_not_counted(api, client):
    clock = FakeClock()
    limited = FinnhubClient(KEY, WindowLimiter(per_minute=1, per_second=1, clock=clock))
    route = api.get(f"{API_URL}/quote").mock(return_value=recorded("quote_aapl.json"))
    limited.quote("AAPL")
    with pytest.raises(RateLimitedError):
        limited.quote("AAPL")
    assert route.call_count == 1
    clock.t += 60
    limited.quote("AAPL")
    assert route.call_count == 2
