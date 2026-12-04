"""Cole's fixes for a stock that reconcile flagged: a ticker change, or a stock that stopped
trading. Run from cli.py.

- rename: the old row becomes `renamed` and points to the new ticker's row; positions follow
  the stock (prices are read across both rows and fetched under the new ticker).
- delist: the row becomes `delisted` with its last trade date and final price (that day's
  close). Positions are frozen as cash there; a running week ends at that close; a pick in
  a week not yet started must be picked again before the lock, or it counts as missed.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Participant, Security
from app.domain.calendar import is_trading_day
from app.domain.tickers import InvalidTickerError, normalize_ticker
from app.providers.base import PriceProvider
from app.services.errors import ConflictError, InvalidInputError, NotFoundError
from app.services.prices import current_security, fill_prices, security_chain, stored_bars


def _ticker(raw: str) -> str:
    try:
        return normalize_ticker(raw)
    except InvalidTickerError:
        raise InvalidInputError("invalid_ticker", f"{raw!r} is not a ticker.") from None


def _active(session: Session, raw: str) -> Security:
    ticker = _ticker(raw)
    security = repo.get_active_security(session, ticker)
    if security is None:
        raise NotFoundError("unknown_ticker", f"No active stock with ticker {ticker}.")
    return security


def rename_ticker(session: Session, old: str, new: str) -> Security:
    """Mark `old` renamed to `new`. Uses the active row for `new` if the ticker list already
    has it, else creates one like the old row. Returns the new row."""
    old_sec = _active(session, old)
    new_ticker = _ticker(new)
    if new_ticker == old_sec.ticker:
        raise InvalidInputError("same_ticker", "The new ticker is the same as the old one.")
    new_sec = repo.get_active_security(session, new_ticker)
    if new_sec is None:
        new_sec = repo.add_security(
            session,
            ticker=new_ticker,
            exchange=old_sec.exchange,
            asset_type=old_sec.asset_type,
            name=old_sec.name,
        )
    elif old_sec in security_chain(session, new_sec):
        raise ConflictError("rename_loop", f"{new_ticker} already follows {old_sec.ticker}.")
    old_sec.status = "renamed"
    old_sec.successor_id = new_sec.id
    session.flush()
    return new_sec


@dataclass(frozen=True)
class Delisted:
    security: Security
    final_price: Decimal
    must_repick: list[tuple[int, str]]  # (week id, player name) with a pick not yet started


def delist_ticker(
    session: Session, provider: PriceProvider | None, raw: str, last_day: date
) -> Delisted:
    """Mark a stock as stopped trading after `last_day`, frozen at that day's close."""
    security = _active(session, raw)
    if not is_trading_day(last_day):
        raise InvalidInputError("not_a_trading_day", f"{last_day} is not an NYSE trading day.")
    if last_day not in stored_bars(session, security, last_day, last_day) and provider:
        fill_prices(session, provider, security, last_day, last_day)
    bar = stored_bars(session, security, last_day, last_day).get(last_day)
    if bar is None:
        raise InvalidInputError(
            "no_price", f"No price stored for {security.ticker} on {last_day}; refetch it first."
        )
    security.status = "delisted"
    security.last_trade_date = last_day
    security.final_price = bar.close
    session.flush()

    must_repick = []
    for week in repo.list_weeks_by_status(session, "open"):
        for pick in repo.list_picks(session, week.id):
            picked = session.get_one(Security, pick.security_id)
            if current_security(session, picked).id == security.id:
                name = session.get_one(Participant, pick.participant_id).name
                must_repick.append((week.id, name))
    return Delisted(security, bar.close, must_repick)
