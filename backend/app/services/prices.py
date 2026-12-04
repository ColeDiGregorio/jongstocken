"""Daily prices with daily_prices as the cache: only trading days not yet stored are fetched."""

from collections.abc import Sequence
from datetime import date

from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import DailyPrice, Security
from app.domain.calendar import trading_days
from app.providers.base import PriceProvider


def missing_trading_days(
    session: Session, security: Security, first: date, last: date
) -> list[date]:
    if security.last_trade_date is not None:
        last = min(last, security.last_trade_date)
    needed = trading_days(first, last)
    stored = {p.trade_date for p in repo.get_prices(session, security.id, first, last)}
    return [d for d in needed if d not in stored]


def ensure_daily_prices(
    session: Session,
    provider: PriceProvider,
    security: Security,
    first: date,
    last: date,
) -> Sequence[DailyPrice]:
    """Make sure first..last is stored, fetching at most one range for the gaps.

    The caller decides `last` (never a day whose close hasn't happened yet). Days the
    provider has no bar for stay missing; reconcile (phase 7) deals with those.
    """
    missing = missing_trading_days(session, security, first, last)
    if missing:
        wanted = set(missing)
        for bar in provider.daily_bars(security.ticker, missing[0], missing[-1]):
            if bar.trade_date in wanted:
                repo.upsert_daily_price(
                    session,
                    security_id=security.id,
                    trade_date=bar.trade_date,
                    open=bar.open,
                    close=bar.close,
                    split_factor=bar.split_factor,
                    source=provider.name,
                )
        session.flush()
    return repo.get_prices(session, security.id, first, last)
