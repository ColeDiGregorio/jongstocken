"""Load the allowed-ticker list into securities, and check a ticker someone typed."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Security
from app.domain.tickers import InvalidTickerError, normalize_ticker, rejection_reason
from app.providers.base import ListedTicker, PriceProvider

BATCH = 1000


@dataclass(frozen=True)
class SyncResult:
    listed: int  # rows in the provider's list
    allowed: int  # rows that passed the rules and were upserted


def allowed_listings(listings: Iterable[ListedTicker], as_of: date) -> list[ListedTicker]:
    """Allowed rows, one per ticker (Tiingo lists a few tickers twice; keep the newest)."""
    best: dict[str, ListedTicker] = {}
    for lst in listings:
        reason = rejection_reason(
            ticker=lst.ticker,
            asset_type=lst.asset_type,
            price_currency=lst.price_currency,
            exchange=lst.exchange,
            end_date=lst.end_date,
            as_of=as_of,
        )
        if reason is not None:
            continue
        current = best.get(lst.ticker)
        if current is None or (lst.end_date or date.min) > (current.end_date or date.min):
            best[lst.ticker] = lst
    return sorted(best.values(), key=lambda lst: lst.ticker)


def sync_supported_tickers(session: Session, provider: PriceProvider, as_of: date) -> SyncResult:
    """Upsert every allowed listing as an active security. Never deactivates anything:
    renames and delistings are marked by Cole (cli.py rename / delist). Safe to rerun."""
    listings = list(provider.supported_tickers())
    allowed = allowed_listings(listings, as_of)
    for i in range(0, len(allowed), BATCH):
        chunk = allowed[i : i + BATCH]
        stmt = pg_insert(Security).values(
            [
                {"ticker": lst.ticker, "exchange": lst.exchange, "asset_type": lst.asset_type}
                for lst in chunk
            ]
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["ticker"],
            index_where=text("status = 'active'"),
            set_={"exchange": stmt.excluded.exchange, "asset_type": stmt.excluded.asset_type},
        )
        session.execute(stmt)
    session.flush()
    return SyncResult(listed=len(listings), allowed=len(allowed))


@dataclass(frozen=True)
class TickerCheck:
    ticker: str  # normalized (Tiingo form), or the raw input if it isn't a ticker at all
    allowed: bool
    security_id: int | None = None
    reason: str | None = None  # None when allowed


def check_ticker(session: Session, raw: str) -> TickerCheck:
    """Allowed = an active row in securities (loaded by sync_supported_tickers)."""
    try:
        ticker = normalize_ticker(raw)
    except InvalidTickerError:
        return TickerCheck(ticker=raw, allowed=False, reason="invalid_ticker")
    security = repo.get_active_security(session, ticker)
    if security is None:
        return TickerCheck(ticker=ticker, allowed=False, reason="ticker_not_allowed")
    return TickerCheck(ticker=ticker, allowed=True, security_id=security.id)
