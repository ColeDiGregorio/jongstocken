"""Finnhub client for the Research section (context/RESEARCH_PLAN.md). Not a PriceProvider:
the game never reads Finnhub; Tiingo stays its only price source.

The key goes in the X-Finnhub-Token header, never the URL, so it can't reach logs.
JSON numbers are parsed straight into Decimal. Every request goes through our own limiter,
kept under the free tier's ~60 calls a minute. Tests use recorded responses
(tests/fixtures/finnhub) through respx; they never reach the network.
"""

import json
import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

import httpx

from app.providers.base import ProviderError, RateLimitedError

API_URL = "https://finnhub.io/api/v1"

log = logging.getLogger(__name__)


class FinnhubForbiddenError(ProviderError):
    """Finnhub refused the key or the endpoint (401/403: paid-only or a bad key)."""


class WindowLimiter:
    """Caps calls in rolling windows, e.g. 50 a minute and 20 a second. In memory, one per
    process: the api is the only process that calls Finnhub."""

    def __init__(
        self,
        per_minute: int = 50,
        per_second: int = 20,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._caps = ((60.0, per_minute), (1.0, per_second))
        self._clock = clock
        self._calls: deque[float] = deque()  # call times within the last minute
        self._lock = threading.Lock()

    def acquire(self) -> None:
        """Record one call, or raise RateLimitedError without recording it."""
        with self._lock:
            now = self._clock()
            while self._calls and self._calls[0] <= now - 60.0:
                self._calls.popleft()
            for window, cap in self._caps:
                in_window = [t for t in self._calls if t > now - window]
                if len(in_window) >= cap:
                    retry = in_window[0] + window - now
                    raise RateLimitedError(
                        f"Finnhub cap: {cap} calls per {window:g}s", retry_after=retry
                    )
            self._calls.append(now)


def finnhub_symbol(ticker: str) -> str:
    """Our tickers use Tiingo's form (BRK-B); Finnhub's is BRK.B."""
    return ticker.strip().upper().replace("-", ".")


def sec_symbol(ticker: str) -> str:
    """Finnhub's SEC-based endpoints (filings, insiders, reported financials) want the dash
    form, BRK-B: with BRK.B they answer empty (checked 2026-12-04)."""
    return ticker.strip().upper()


class FinnhubClient:
    def __init__(
        self,
        api_key: str,
        limiter: WindowLimiter,
        client: httpx.Client | None = None,
        timeout: float = 30.0,  # some endpoints (filings) take 10+ seconds
    ):
        if not api_key:
            raise ValueError("FINNHUB_API_KEY is not set")
        self._limiter = limiter
        self._client = client or httpx.Client(timeout=timeout)
        self._headers = {"X-Finnhub-Token": api_key, "Accept": "application/json"}

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET one endpoint and return its JSON (numbers as Decimal)."""
        self._limiter.acquire()
        log.debug("finnhub GET %s %s", path, params or {})
        try:
            resp = self._client.get(f"{API_URL}{path}", params=params, headers=self._headers)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Finnhub request failed: {exc.__class__.__name__}") from exc
        if resp.status_code == 429:
            raise RateLimitedError("Finnhub rate limit hit (429)")
        if resp.status_code in (401, 403):
            raise FinnhubForbiddenError(f"Finnhub refused {path} ({resp.status_code})")
        if resp.status_code >= 400:
            raise ProviderError(f"Finnhub error {resp.status_code} on {path}")
        try:
            return json.loads(resp.text, parse_float=Decimal)
        except ValueError as exc:
            raise ProviderError(f"Finnhub returned non-JSON on {path}") from exc

    # --- one method per endpoint the Research section uses ----------------------------------

    def profile(self, ticker: str) -> dict:
        return self.get("/stock/profile2", {"symbol": finnhub_symbol(ticker)})

    def quote(self, ticker: str) -> dict:
        return self.get("/quote", {"symbol": finnhub_symbol(ticker)})

    def metrics(self, ticker: str) -> dict:
        return self.get("/stock/metric", {"symbol": finnhub_symbol(ticker), "metric": "all"})

    def recommendations(self, ticker: str) -> list:
        return self.get("/stock/recommendation", {"symbol": finnhub_symbol(ticker)})

    def earnings(self, ticker: str) -> list:
        return self.get("/stock/earnings", {"symbol": finnhub_symbol(ticker)})

    def company_news(self, ticker: str, first: date, last: date) -> list:
        return self.get(
            "/company-news",
            {"symbol": finnhub_symbol(ticker), "from": first.isoformat(), "to": last.isoformat()},
        )

    def peers(self, ticker: str) -> list:
        return self.get("/stock/peers", {"symbol": finnhub_symbol(ticker)})

    def insider_transactions(self, ticker: str) -> dict:
        return self.get("/stock/insider-transactions", {"symbol": sec_symbol(ticker)})

    def insider_sentiment(self, ticker: str, first: date, last: date) -> dict:
        return self.get(
            "/stock/insider-sentiment",
            {"symbol": sec_symbol(ticker), "from": first.isoformat(), "to": last.isoformat()},
        )

    def financials_reported(self, ticker: str) -> dict:
        """Annual reports as filed (10-K, 20-F). Quarterly 10-Q figures are year to date, so
        Research doesn't use them."""
        return self.get(
            "/stock/financials-reported", {"symbol": sec_symbol(ticker), "freq": "annual"}
        )

    def filings(self, ticker: str) -> list:
        return self.get("/stock/filings", {"symbol": sec_symbol(ticker)})

    def market_status(self) -> dict:
        return self.get("/stock/market-status", {"exchange": "US"})

    def market_news(self) -> list:
        return self.get("/news", {"category": "general"})

    def earnings_calendar(self, first: date, last: date, ticker: str | None = None) -> dict:
        params = {"from": first.isoformat(), "to": last.isoformat()}
        if ticker:
            params["symbol"] = finnhub_symbol(ticker)
        return self.get("/calendar/earnings", params)

    def symbol_search(self, query: str) -> dict:
        return self.get("/search", {"q": query, "exchange": "US"})

    def ipo_calendar(self, first: date, last: date) -> dict:
        return self.get("/calendar/ipo", {"from": first.isoformat(), "to": last.isoformat()})
