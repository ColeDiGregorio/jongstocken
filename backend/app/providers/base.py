"""The price-source interface. Tiingo and the fake provider both implement it, so the source
can be swapped (PRICE_PROVIDER in .env) without touching services or scoring."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class DailyBar:
    """One trading day, raw (not dividend-adjusted). split_factor is 1 on most days."""

    trade_date: date
    open: Decimal
    close: Decimal
    split_factor: Decimal
    # Not stored; lets services spot a stale bar (Tiingo repeats the last close with
    # volume 0 on the day after a stock stops trading).
    volume: int


@dataclass(frozen=True)
class ListedTicker:
    """One row of the provider's supported-tickers list."""

    ticker: str
    exchange: str
    asset_type: str
    price_currency: str
    start_date: date | None
    end_date: date | None


@dataclass(frozen=True)
class TickerMeta:
    ticker: str
    name: str | None
    exchange: str | None
    start_date: date | None
    end_date: date | None


@dataclass(frozen=True)
class LiveQuote:
    """Latest intraday price. Display only, never used for results."""

    ticker: str
    price: Decimal
    as_of: datetime


class ProviderError(Exception):
    """The price source failed (network, bad response, server error)."""


class TickerNotFoundError(ProviderError):
    def __init__(self, ticker: str):
        super().__init__(f"ticker not found: {ticker}")
        self.ticker = ticker


class RateLimitedError(ProviderError):
    """Our own cap or the provider's limit was hit; try again after retry_after seconds."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class PriceProvider(Protocol):
    name: str  # stored in daily_prices.source

    def daily_bars(self, ticker: str, first: date, last: date) -> Sequence[DailyBar]:
        """Bars for first..last inclusive, oldest first. Raises TickerNotFoundError."""
        ...

    def ticker_meta(self, ticker: str) -> TickerMeta:
        """Name and listing dates. Raises TickerNotFoundError."""
        ...

    def supported_tickers(self) -> Iterable[ListedTicker]:
        """Every ticker the source knows, allowed or not."""
        ...

    def live_quotes(self, tickers: Sequence[str]) -> Sequence[LiveQuote]:
        """Latest intraday prices for up to a few dozen tickers in one request."""
        ...
