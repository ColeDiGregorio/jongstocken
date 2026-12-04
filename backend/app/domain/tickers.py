"""Which tickers may be picked (context/PLAN.md, "Allowed tickers"). Pure.

A listing is allowed when it is a USD common stock on NYSE, NASDAQ or NYSE MKT whose price
data is current. Tickers use Tiingo's form: upper case, class shares with a dash (BRK-B).

Decided by Cole 2026-12-03 (context/PLAN.md, decisions table):
- "AMEX" is Tiingo's usual name for NYSE MKT (NYSE American): allowed.
- Tiingo labels preferreds, warrants, units, rights and exchange test tickers as "Stock";
  they are rejected by symbol pattern. Class shares (BRK-B, BF-A) are common stock.
"""

import re
from datetime import date, timedelta

ALLOWED_ASSET_TYPES = frozenset({"Stock"})
ALLOWED_CURRENCIES = frozenset({"USD"})
ALLOWED_EXCHANGES = frozenset({"NYSE", "NASDAQ", "NYSE MKT", "AMEX"})

# A listing whose last price is older than this is treated as no longer trading.
# 7 calendar days covers weekends plus a holiday.
STALE_AFTER = timedelta(days=7)

_TICKER = re.compile(r"[A-Z0-9]{1,8}(-[A-Z0-9]{1,4}){0,2}")

# Symbols that are not common stock even when Tiingo says assetType "Stock".
_NOT_COMMON = [
    re.compile(r"^[A-Z]TEST(-[A-Z0-9]+)?$"),  # exchange test tickers (ATEST, NTEST-G)
    re.compile(r"-P(-[A-Z0-9]+)?$"),  # preferred (BAC-P-B, AXIA-P)
    re.compile(r"-WS(-[A-Z0-9]+)?$|-W$"),  # warrants (AAC-WS)
    re.compile(r"-UN?$"),  # units (AAC-U, DGAC-UN)
    re.compile(r"-RT?$"),  # rights (AIIA-R)
]
# NASDAQ's fifth letter: W warrant, U unit, R right (ACONW, AACIU).
_NASDAQ_NOT_COMMON = re.compile(r"^[A-Z]{4}[WUR]$")


def is_common_stock_symbol(ticker: str, exchange: str) -> bool:
    if any(p.search(ticker) for p in _NOT_COMMON):
        return False
    return not (exchange == "NASDAQ" and _NASDAQ_NOT_COMMON.fullmatch(ticker))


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
    ticker: str,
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
    if not is_common_stock_symbol(ticker, exchange):
        return "not_common_stock"
    if end_date is None or end_date < as_of - STALE_AFTER:
        return "not_trading"
    return None
