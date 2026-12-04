"""Tiingo end-of-day + IEX client. Every request goes through the rate limiter.

JSON numbers are parsed straight into Decimal (never float). Tests use recorded responses
(tests/fixtures/tiingo) through respx; they never reach the network.
"""

import csv
import io
import json
import zipfile
from collections.abc import Iterator, Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import httpx

from app.providers.base import (
    DailyBar,
    ListedTicker,
    LiveQuote,
    ProviderError,
    RateLimitedError,
    TickerMeta,
    TickerNotFoundError,
)
from app.providers.rate_limit import RateLimiter

API_URL = "https://api.tiingo.com"
SUPPORTED_TICKERS_URL = "https://apimedia.tiingo.com/docs/tiingo/daily/supported_tickers.zip"


def _dec(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    raise ProviderError(f"expected a number, got {value!r}")


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value[:10]) if value else None


class TiingoProvider:
    name = "tiingo"

    def __init__(
        self,
        api_key: str,
        limiter: RateLimiter,
        client: httpx.Client | None = None,
        timeout: float = 30.0,
    ):
        if not api_key:
            raise ValueError("TIINGO_API_KEY is not set")
        self._limiter = limiter
        self._client = client or httpx.Client(timeout=timeout)
        self._headers = {"Authorization": f"Token {api_key}", "Accept": "application/json"}

    # --- plumbing ---------------------------------------------------------------------------

    def _request(self, url: str, *, params: dict | None = None, auth: bool = True):
        self._limiter.acquire()
        try:
            resp = self._client.get(url, params=params, headers=self._headers if auth else None)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Tiingo request failed: {exc.__class__.__name__}") from exc
        if resp.status_code == 429:
            raise RateLimitedError("Tiingo rate limit hit (429)")
        return resp

    def _get_json(self, path: str, *, ticker: str | None = None, params: dict | None = None):
        resp = self._request(f"{API_URL}{path}", params=params)
        try:
            body = json.loads(resp.text, parse_float=Decimal)
        except ValueError as exc:
            raise ProviderError(f"Tiingo returned non-JSON ({resp.status_code})") from exc
        detail = body.get("detail", "") if isinstance(body, dict) else ""
        if resp.status_code == 404 or "not found" in detail.lower():
            raise TickerNotFoundError(ticker or path)
        if "allocation" in detail.lower() or "rate limit" in detail.lower():
            raise RateLimitedError(f"Tiingo: {detail}")
        if resp.status_code >= 400 or detail:
            raise ProviderError(f"Tiingo error {resp.status_code}: {detail or resp.text[:200]}")
        return body

    @staticmethod
    def _path_ticker(ticker: str) -> str:
        return ticker.strip().lower()

    # --- PriceProvider ----------------------------------------------------------------------

    def daily_bars(self, ticker: str, first: date, last: date) -> list[DailyBar]:
        rows = self._get_json(
            f"/tiingo/daily/{self._path_ticker(ticker)}/prices",
            ticker=ticker,
            params={"startDate": first.isoformat(), "endDate": last.isoformat(), "format": "json"},
        )
        if not isinstance(rows, list):
            raise ProviderError("Tiingo daily prices: expected a list")
        bars = [
            DailyBar(
                trade_date=_date(row["date"]),
                open=_dec(row["open"]),
                close=_dec(row["close"]),
                split_factor=_dec(row.get("splitFactor", 1)),
                volume=int(row.get("volume") or 0),
            )
            for row in rows
        ]
        return sorted(
            (b for b in bars if first <= b.trade_date <= last), key=lambda b: b.trade_date
        )

    def ticker_meta(self, ticker: str) -> TickerMeta:
        body = self._get_json(f"/tiingo/daily/{self._path_ticker(ticker)}", ticker=ticker)
        return TickerMeta(
            ticker=body["ticker"].upper(),
            name=body.get("name"),
            exchange=body.get("exchangeCode"),
            start_date=_date(body.get("startDate")),
            end_date=_date(body.get("endDate")),
        )

    def supported_tickers(self) -> Iterator[ListedTicker]:
        """Tiingo's full list (~110k rows, a few MB zipped). Counted as one request."""
        resp = self._request(SUPPORTED_TICKERS_URL, auth=False)
        if resp.status_code != 200:
            raise ProviderError(f"supported tickers download failed ({resp.status_code})")
        try:
            with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
                text = zf.read(zf.namelist()[0]).decode("utf-8")
        except (zipfile.BadZipFile, IndexError) as exc:
            raise ProviderError("supported tickers: bad zip file") from exc
        for row in csv.DictReader(io.StringIO(text)):
            if not row.get("ticker"):
                continue
            yield ListedTicker(
                ticker=row["ticker"].strip().upper(),
                exchange=(row.get("exchange") or "").strip(),
                asset_type=(row.get("assetType") or "").strip(),
                price_currency=(row.get("priceCurrency") or "").strip(),
                start_date=_date(row.get("startDate")),
                end_date=_date(row.get("endDate")),
            )

    def live_quotes(self, tickers: Sequence[str]) -> list[LiveQuote]:
        if not tickers:
            return []
        rows = self._get_json(
            "/iex/", params={"tickers": ",".join(self._path_ticker(t) for t in tickers)}
        )
        quotes = []
        for row in rows:
            price = row.get("last") if row.get("last") is not None else row.get("tngoLast")
            stamp = row.get("lastSaleTimestamp") or row.get("timestamp")
            if price is None or not stamp:
                continue
            quotes.append(
                LiveQuote(
                    ticker=row["ticker"].upper(),
                    price=_dec(price),
                    as_of=datetime.fromisoformat(stamp),
                )
            )
        return quotes
