"""Daily prices with daily_prices as the cache: only trading days not yet stored are fetched.

Ticker renames: a renamed security points to its successor (securities.successor_id), and the
position follows the stock to its new ticker. So prices are read across the whole chain
(old ticker, then each new one) and fetched under the newest ticker, stored on its row.
"""

from collections.abc import Sequence
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import DailyPrice, Security
from app.domain.calendar import trading_days
from app.domain.scoring import Bar
from app.providers.base import PriceProvider


def security_chain(session: Session, security: Security) -> list[Security]:
    """Every row the stock has had, oldest ticker first: the rows renamed into this one,
    the security itself, then its successors. The last one is the stock today."""
    before: list[Security] = []
    frontier = [security]
    seen = {security.id}
    while frontier:
        older = session.scalars(
            select(Security)
            .where(Security.successor_id.in_([s.id for s in frontier]))
            .order_by(Security.id)
        ).all()
        frontier = [s for s in older if s.id not in seen]
        seen.update(s.id for s in frontier)
        before = frontier + before
    chain = [*before, security]
    while chain[-1].successor_id is not None:
        nxt = session.get_one(Security, chain[-1].successor_id)
        if nxt.id in seen:
            raise ValueError(f"rename loop at {nxt.ticker}")
        chain.append(nxt)
        seen.add(nxt.id)
    return chain


def current_security(session: Session, security: Security) -> Security:
    return security_chain(session, security)[-1]


def last_trade_date(session: Session, security: Security) -> date | None:
    """Set once the stock (under its newest ticker) was marked as stopped trading."""
    return current_security(session, security).last_trade_date


def stored_bars(session: Session, security: Security, first: date, last: date) -> dict[date, Bar]:
    """Stored bars for first..last across the rename chain (the older row wins a day stored
    under both). Bars after the stock's last trade date are left out: Tiingo's stale bar is
    stored as returned but never used."""
    end = last_trade_date(session, security)
    if end is not None:
        last = min(last, end)
    bars: dict[date, Bar] = {}
    for sec in security_chain(session, security):
        for p in repo.get_prices(session, sec.id, first, last):
            bars.setdefault(p.trade_date, Bar(p.trade_date, p.open, p.close, p.split_factor))
    return bars


def missing_trading_days(
    session: Session, security: Security, first: date, last: date
) -> list[date]:
    end = last_trade_date(session, security)
    if end is not None:
        last = min(last, end)
    stored = stored_bars(session, security, first, last)
    return [d for d in trading_days(first, last) if d not in stored]


def fill_prices(
    session: Session, provider: PriceProvider, security: Security, first: date, last: date
) -> bool:
    """Fetch the trading days in first..last not stored yet, in at most one request.
    Returns True if a request was sent. Days the provider has no bar for stay missing;
    reconcile flags a stock that keeps failing.

    The caller decides `last` (never a day whose close hasn't happened yet)."""
    missing = missing_trading_days(session, security, first, last)
    if not missing:
        return False
    target = current_security(session, security)
    wanted = set(missing)
    for bar in provider.daily_bars(target.ticker, missing[0], missing[-1]):
        if bar.trade_date in wanted:
            repo.upsert_daily_price(
                session,
                security_id=target.id,
                trade_date=bar.trade_date,
                open=bar.open,
                close=bar.close,
                split_factor=bar.split_factor,
                source=provider.name,
            )
    session.flush()
    return True


def ensure_daily_prices(
    session: Session,
    provider: PriceProvider,
    security: Security,
    first: date,
    last: date,
) -> Sequence[DailyPrice]:
    """fill_prices, then the stored rows of the stock's newest ticker for first..last."""
    fill_prices(session, provider, security, first, last)
    return repo.get_prices(session, current_security(session, security).id, first, last)


def refetch_prices(
    session: Session, provider: PriceProvider, security: Security, first: date, last: date
) -> int:
    """Download first..last again and overwrite what is stored (e.g. Tiingo corrected a bar).
    Returns the number of bars written. Results change only after a recompute."""
    chain = security_chain(session, security)
    # Overwrite each day on the row it is stored under; new days go on the newest ticker.
    stored_on = {
        p.trade_date: sec.id
        for sec in reversed(chain)
        for p in repo.get_prices(session, sec.id, first, last)
    }
    bars = provider.daily_bars(chain[-1].ticker, first, last)
    for bar in bars:
        repo.upsert_daily_price(
            session,
            security_id=stored_on.get(bar.trade_date, chain[-1].id),
            trade_date=bar.trade_date,
            open=bar.open,
            close=bar.close,
            split_factor=bar.split_factor,
            source=provider.name,
        )
    session.flush()
    return len(bars)
