"""Which tickers may be picked (context/PLAN.md, "Allowed tickers"). Pure.

A listing is allowed when it is a USD stock on NYSE, NASDAQ or NYSE MKT whose price data is
current. Tickers use Tiingo's form: upper case, class shares with a dash (BRK-B).
"""

import re
from datetime import date, timedelta

ALLOWED_ASSET_TYPES = frozenset({"Stock"})
ALLOWED_CURRENCIES = frozenset({"USD"})
ALLOWED_EXCHANGES = frozenset({"NYSE", "NASDAQ", "NYSE MKT"})

# A listing whose last price is older than this is treated as no longer trading.
# 7 calendar days covers weekends plus a holiday.
STALE_AFTER = timedelta(days=7)

_TICKER = re.compile(r"[A-Z0-9]{1,8}(-[A-Z0-9]{1,4}){0,2}")


class InvalidTickerError(ValueError):
    pass


def normalize_ticker(raw: str) -> str:
    """User input → Tiingo form: trim, upper case, BRK.B / BRK/B / BRK B → BRK-B."""
    ticker = re.sub(r"[./\s]+", "-", raw.strip().upper())
    if not _TICKER.fullmatch(ticker):
        raise InvalidTickerError(f"not a ticker symbol: {raw!r}")
    return ticker


def rejection_reason(
    *,
    asset_type: str,
    price_currency: str,
    exchange: str,
    end_date: date | None,
    as_of: date,
) -> str | None:
    """None if the listing may be picked, else a short reason code."""
    if asset_type not in ALLOWED_ASSET_TYPES:
        return "not_a_stock"
    if price_currency not in ALLOWED_CURRENCIES:
        return "not_usd"
    if exchange not in ALLOWED_EXCHANGES:
        return "exchange_not_allowed"
    if end_date is None or end_date < as_of - STALE_AFTER:
        return "not_trading"
    return None
