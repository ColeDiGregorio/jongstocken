"""Rolling a frozen position into a new stock (context/PLAN.md, "Stocks that stop trading").

When a held stock stops trading, the position is cash at its last close. Its picker may roll
that cash into a new allowed stock, bought at the next trading day's open; the rollover is
logged in `rollovers`.

The open isn't known when the rollover is asked for, so the row is saved with
start_price NULL and fetch_prices fills it in once that day's open is stored (decided by
Cole 2026-12-03, phase 8). Until then the position stays cash.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Participant, Rollover, Security
from app.domain.calendar import is_trading_day, session_open, to_eastern, trading_days
from app.services.errors import ConflictError, InvalidInputError, NotAllowedError, NotFoundError
from app.services.prices import stored_bars
from app.services.tickers import check_ticker
from app.services.valuation import load_position, stopped_before_week


def next_open_day(now: datetime) -> date:
    """The trading day of the next market open after `now`."""
    today = to_eastern(now).date()
    if is_trading_day(today) and now < session_open(today):
        return today
    return trading_days(today + timedelta(days=1), today + timedelta(days=14))[0]


@dataclass(frozen=True)
class RolloverView:
    rollover: Rollover
    participant: Participant
    week_id: int
    sold_ticker: str  # the stock that stopped trading
    ticker: str  # the stock bought


def request_rollover(
    session: Session,
    *,
    participant_id: int,
    player: Participant,
    week_id: int,
    raw_ticker: str,
    now: datetime,
) -> RolloverView:
    """Roll `player`'s frozen position from week `week_id` into `raw_ticker` at the next
    open. Flushes; the caller commits."""
    participant = session.get(Participant, participant_id)
    if participant is None or not participant.active:
        raise NotFoundError("unknown_participant", f"There is no player {participant_id}.")
    if participant.id != player.id:
        raise NotAllowedError("not_your_position", "You can only roll over your own positions.")

    week = repo.get_week(session, week_id)
    pick = repo.get_pick(session, week_id, player.id) if week else None
    if (
        week is None
        or pick is None
        or week.status not in ("locked", "final")
        or stopped_before_week(session, pick, week)
    ):
        raise NotFoundError("position_not_found", f"You hold no position from week {week_id}.")

    legs = load_position(session, pick, week).legs
    current = legs[-1]
    if current.last_trade_date is None:
        if len(legs) > 1 and current.start_price is None:
            raise ConflictError(
                "position_not_frozen",
                f"This position is already rolling into {current.ticker} at the open on "
                f"{current.bought_on}.",
            )
        raise ConflictError(
            "position_not_frozen",
            f"{current.ticker} still trades; only a stock that stopped trading can be rolled.",
        )

    check = check_ticker(session, raw_ticker)
    if not check.allowed:
        if check.reason == "invalid_ticker":
            raise InvalidInputError("invalid_ticker", f"{raw_ticker!r} isn't a ticker symbol.")
        raise InvalidInputError(
            "ticker_not_allowed",
            f"{check.ticker} isn't an allowed stock: only US common stocks on NYSE, NASDAQ "
            "or NYSE MKT.",
        )
    assert check.security_id is not None

    rolled_on = next_open_day(now)
    if rolled_on <= current.last_trade_date:  # can't happen: it stopped before today's open
        raise ConflictError("position_not_frozen", f"{current.ticker} hasn't stopped yet.")
    try:
        with session.begin_nested():
            rollover = repo.add_rollover(
                session,
                from_pick_id=pick.id,
                to_security_id=check.security_id,
                rolled_on=rolled_on,
            )
    except IntegrityError:
        raise ConflictError(
            "rollover_conflict", "This position was rolled at the same time; reload it."
        ) from None
    return RolloverView(rollover, participant, week.id, current.ticker, check.ticker)


def fill_rollover_prices(session: Session) -> int:
    """Fill in start_price for rollovers whose buy-day open is now stored. Idempotent.
    Returns how many were filled."""
    filled = 0
    for r in repo.list_rollovers_without_price(session):
        security = session.get_one(Security, r.to_security_id)
        bar = stored_bars(session, security, r.rolled_on, r.rolled_on).get(r.rolled_on)
        if bar is not None:
            r.start_price = bar.open
            filled += 1
    session.flush()
    return filled
