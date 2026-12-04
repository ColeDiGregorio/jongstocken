"""In-memory price source for tests and local dev (PRICE_PROVIDER=fake). No network.

Tests pass exact bars. Any listed ticker without given bars gets deterministic synthetic
prices (same ticker → same prices every run), so local dev works without a Tiingo key.
"""

import hashlib
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache

from app.domain.calendar import CALENDAR_START, trading_days
from app.providers.base import (
    DailyBar,
    ListedTicker,
    LiveQuote,
    TickerMeta,
    TickerNotFoundError,
)

CENT = Decimal("0.0001")


def _listing(ticker, exchange="NASDAQ", asset_type="Stock", end=date(2040, 12, 31)):
    return ListedTicker(ticker, exchange, asset_type, "USD", date(2000, 1, 3), end)


DEFAULT_LISTINGS: tuple[ListedTicker, ...] = (
    _listing("AAPL"),
    _listing("MSFT"),
    _listing("NVDA"),
    _listing("AMZN"),
    _listing("GOOGL"),
    _listing("TSLA"),
    _listing("BRK-B", "NYSE"),
    _listing("JPM", "NYSE"),
    _listing("TSM", "NYSE"),
    _listing("SPY", "NYSE", "ETF"),
    _listing("QQQ", "NASDAQ", "ETF"),
    _listing("VFIAX", "NMFQS", "Mutual Fund"),
    _listing("NSRGY", "PINK"),
    _listing("TWTR", "NYSE", end=date(2022, 10, 27)),
)


@lru_cache(maxsize=256)
def _synthetic_history(ticker: str, last: date) -> tuple[DailyBar, ...]:
    """A deterministic random walk from CALENDAR_START, seeded by the ticker."""
    seed = int.from_bytes(hashlib.sha256(ticker.encode()).digest()[:8], "big")
    price = Decimal(20 + seed % 480)
    bars = []
    for i, day in enumerate(trading_days(CALENDAR_START, last)):
        step = (seed >> (i % 48)) % 41 - 20  # -20..20 → ±2% a day
        open_ = price
        price = (price * (1 + Decimal(step) / 1000)).quantize(CENT, ROUND_HALF_UP)
        bars.append(DailyBar(day, open_, price, Decimal(1), 1_000_000))
        seed = (seed * 6364136223846793005 + 1442695040888963407) % 2**64
    return tuple(bars)


class FakeProvider:
    name = "fake"

    def __init__(
        self,
        bars: Mapping[str, Sequence[DailyBar]] | None = None,
        listings: Iterable[ListedTicker] = DEFAULT_LISTINGS,
        quotes: Mapping[str, Decimal] | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self._bars = {
            t.upper(): sorted(b, key=lambda x: x.trade_date) for t, b in (bars or {}).items()
        }
        self._listings = {lst.ticker: lst for lst in listings}
        self._quotes = dict(quotes or {})
        self._clock = clock
        self.calls: list[tuple[str, ...]] = []  # what was asked for, for tests

    def _known(self, ticker: str) -> str:
        t = ticker.upper()
        if t not in self._bars and t not in self._listings:
            raise TickerNotFoundError(ticker)
        return t

    def daily_bars(self, ticker: str, first: date, last: date) -> list[DailyBar]:
        self.calls.append(("daily_bars", ticker.upper(), first.isoformat(), last.isoformat()))
        t = self._known(ticker)
        if t in self._bars:
            source: Sequence[DailyBar] = self._bars[t]
        else:
            listing = self._listings[t]
            end = min(last, listing.end_date) if listing.end_date else last
            source = _synthetic_history(t, end) if end >= CALENDAR_START else ()
        return [b for b in source if first <= b.trade_date <= last]

    def ticker_meta(self, ticker: str) -> TickerMeta:
        self.calls.append(("ticker_meta", ticker.upper()))
        t = self._known(ticker)
        listing = self._listings.get(t)
        return TickerMeta(
            ticker=t,
            name=f"{t} (fake)",
            exchange=listing.exchange if listing else "NASDAQ",
            start_date=listing.start_date if listing else None,
            end_date=listing.end_date if listing else None,
        )

    def supported_tickers(self) -> list[ListedTicker]:
        self.calls.append(("supported_tickers",))
        return list(self._listings.values())

    def live_quotes(self, tickers: Sequence[str]) -> list[LiveQuote]:
        self.calls.append(("live_quotes", *(t.upper() for t in tickers)))
        now = self._clock()
        quotes = []
        for raw in tickers:
            t = raw.upper()
            if t in self._quotes:
                quotes.append(LiveQuote(t, self._quotes[t], now))
                continue
            try:
                self._known(t)
            except TickerNotFoundError:
                continue
            bars = self.daily_bars(t, CALENDAR_START, now.date())
            if bars:
                quotes.append(LiveQuote(t, bars[-1].close, now))
        return quotes
