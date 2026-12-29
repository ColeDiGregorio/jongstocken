"""Thin data access over the fact tables. Functions flush but never commit: the caller
(a service, job or test) owns the transaction.

Unique-constraint violations (a second pick for the same week, a taken stock) surface as
sqlalchemy.exc.IntegrityError; services translate them into API errors.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import case, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db.models import (
    DailyPrice,
    KalshiMarket,
    KalshiPick,
    LiveQuote,
    Participant,
    Pick,
    PickHistory,
    ResearchView,
    Rollover,
    Security,
    WatchlistItem,
    Week,
    WeekResult,
    WheelPick,
    WildcardPick,
    WildcardPickHistory,
    WildcardRule,
)

# --- participants -------------------------------------------------------------------------


def list_participants(session: Session, *, active_only: bool = True) -> Sequence[Participant]:
    stmt = select(Participant).order_by(Participant.id)
    if active_only:
        stmt = stmt.where(Participant.active)
    return session.scalars(stmt).all()


def get_participant_by_email(session: Session, email: str) -> Participant | None:
    """Case-insensitive: emails are stored lower case."""
    return session.scalar(select(Participant).where(Participant.email == email.strip().lower()))


def upsert_participant(session: Session, *, name: str, display_name: str, email: str) -> None:
    """Insert by name, or update the email of an existing player. Display name is set on insert
    only, so later edits stick."""
    stmt = pg_insert(Participant).values(
        name=name, display_name=display_name, email=email.strip().lower()
    )
    stmt = stmt.on_conflict_do_update(index_elements=["name"], set_={"email": stmt.excluded.email})
    session.execute(stmt)


# --- weeks --------------------------------------------------------------------------------


def get_week(session: Session, week_id: int) -> Week | None:
    return session.get(Week, week_id)


def get_week_by_start(session: Session, start_date: date) -> Week | None:
    return session.scalar(select(Week).where(Week.start_date == start_date))


def list_weeks(session: Session) -> Sequence[Week]:
    """Newest first."""
    return session.scalars(select(Week).order_by(Week.start_date.desc())).all()


def list_weeks_by_status(session: Session, *statuses: str) -> Sequence[Week]:
    """Oldest first."""
    return session.scalars(
        select(Week).where(Week.status.in_(statuses)).order_by(Week.start_date)
    ).all()


def add_week(
    session: Session,
    *,
    start_date: date,
    end_date: date,
    lock_at: datetime,
    month_key: str,
    status: str = "open",
) -> Week:
    week = Week(
        start_date=start_date,
        end_date=end_date,
        lock_at=lock_at,
        month_key=month_key,
        status=status,
    )
    session.add(week)
    session.flush()
    return week


# --- securities ---------------------------------------------------------------------------


def get_security(session: Session, security_id: int) -> Security | None:
    return session.get(Security, security_id)


def get_active_security(session: Session, ticker: str) -> Security | None:
    return session.scalar(
        select(Security).where(Security.ticker == ticker.upper(), Security.status == "active")
    )


def add_security(
    session: Session,
    *,
    ticker: str,
    exchange: str,
    asset_type: str,
    name: str | None = None,
) -> Security:
    security = Security(ticker=ticker.upper(), exchange=exchange, asset_type=asset_type, name=name)
    session.add(security)
    session.flush()
    return security


def active_securities_by_ticker(session: Session, tickers: Iterable[str]) -> dict[str, Security]:
    wanted = {t.upper() for t in tickers}
    if not wanted:
        return {}
    rows = session.scalars(
        select(Security).where(Security.ticker.in_(wanted), Security.status == "active")
    ).all()
    return {s.ticker: s for s in rows}


def search_active_securities(session: Session, query: str, limit: int = 10) -> Sequence[Security]:
    """Active stocks by ticker prefix or name match: exact ticker first, then ticker prefix,
    then name; shorter tickers first within each."""
    q = query.strip().upper()
    if not q:
        return []
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    as_ticker = escaped.replace(".", "-").replace("/", "-")  # BRK.B and BRK/B find BRK-B
    rank = case(
        (Security.ticker == as_ticker, 0),
        (Security.ticker.like(f"{as_ticker}%", escape="\\"), 1),
        else_=2,
    )
    return session.scalars(
        select(Security)
        .where(
            Security.status == "active",
            or_(
                Security.ticker.like(f"{as_ticker}%", escape="\\"),
                Security.name.ilike(f"%{escaped}%", escape="\\"),
            ),
        )
        .order_by(rank, func.length(Security.ticker), Security.ticker)
        .limit(limit)
    ).all()


# --- picks --------------------------------------------------------------------------------


def get_pick(session: Session, week_id: int, participant_id: int) -> Pick | None:
    return session.scalar(
        select(Pick).where(Pick.week_id == week_id, Pick.participant_id == participant_id)
    )


def get_pick_for_security(session: Session, week_id: int, security_id: int) -> Pick | None:
    """Who, if anyone, holds this stock in this week."""
    return session.scalar(
        select(Pick).where(Pick.week_id == week_id, Pick.security_id == security_id)
    )


def list_picks(session: Session, week_id: int) -> Sequence[Pick]:
    return session.scalars(
        select(Pick).where(Pick.week_id == week_id).order_by(Pick.participant_id)
    ).all()


def save_pick(
    session: Session, *, week_id: int, participant_id: int, security_id: int, at: datetime
) -> Pick:
    """Create the pick or change its stock, and log the change in pick_history.
    Lock and ticker rules are checked by the service before this is called."""
    pick = get_pick(session, week_id, participant_id)
    if pick is None:
        pick = Pick(
            week_id=week_id,
            participant_id=participant_id,
            security_id=security_id,
            submitted_at=at,
            updated_at=at,
        )
        session.add(pick)
        session.flush()
        old_security_id = None
    elif pick.security_id == security_id:
        return pick
    else:
        old_security_id = pick.security_id
        pick.security_id = security_id
        pick.updated_at = at
        session.flush()
    session.add(
        PickHistory(
            pick_id=pick.id,
            old_security_id=old_security_id,
            new_security_id=security_id,
            changed_at=at,
        )
    )
    session.flush()
    return pick


def list_picks_in_weeks(session: Session, week_ids: Iterable[int]) -> Sequence[Pick]:
    return session.scalars(
        select(Pick).where(Pick.week_id.in_(list(week_ids))).order_by(Pick.week_id, Pick.id)
    ).all()


def list_pick_history(session: Session, pick_id: int) -> Sequence[PickHistory]:
    return session.scalars(
        select(PickHistory)
        .where(PickHistory.pick_id == pick_id)
        .order_by(PickHistory.changed_at, PickHistory.id)
    ).all()


# --- daily prices -------------------------------------------------------------------------


def upsert_daily_price(
    session: Session,
    *,
    security_id: int,
    trade_date: date,
    open: Decimal,  # noqa: A002 (column name)
    close: Decimal,
    source: str,
    split_factor: Decimal = Decimal(1),
) -> None:
    """Insert or overwrite one day's prices. Safe to rerun (jobs are idempotent)."""
    stmt = pg_insert(DailyPrice).values(
        security_id=security_id,
        trade_date=trade_date,
        open=open,
        close=close,
        split_factor=split_factor,
        source=source,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["security_id", "trade_date"],
        set_={
            "open": stmt.excluded.open,
            "close": stmt.excluded.close,
            "split_factor": stmt.excluded.split_factor,
            "source": stmt.excluded.source,
            "fetched_at": func.now(),
        },
    )
    session.execute(stmt)


def get_prices(session: Session, security_id: int, first: date, last: date) -> Sequence[DailyPrice]:
    """Stored prices for first..last inclusive, oldest first."""
    return session.scalars(
        select(DailyPrice)
        .where(
            DailyPrice.security_id == security_id,
            DailyPrice.trade_date >= first,
            DailyPrice.trade_date <= last,
        )
        .order_by(DailyPrice.trade_date)
    ).all()


# --- live quotes (display cache, never used for results) ---------------------------------


def upsert_live_quote(
    session: Session, *, security_id: int, price: Decimal, as_of: datetime
) -> None:
    stmt = pg_insert(LiveQuote).values(security_id=security_id, price=price, as_of=as_of)
    stmt = stmt.on_conflict_do_update(
        index_elements=["security_id"],
        set_={"price": stmt.excluded.price, "as_of": stmt.excluded.as_of, "fetched_at": func.now()},
    )
    session.execute(stmt)


def list_live_quotes(session: Session, security_ids: Iterable[int]) -> Sequence[LiveQuote]:
    return session.scalars(
        select(LiveQuote).where(LiveQuote.security_id.in_(list(security_ids)))
    ).all()


# --- rollovers ----------------------------------------------------------------------------


def add_rollover(
    session: Session,
    *,
    from_pick_id: int,
    to_security_id: int,
    rolled_on: date,
    start_price: Decimal | None = None,
) -> Rollover:
    rollover = Rollover(
        from_pick_id=from_pick_id,
        to_security_id=to_security_id,
        rolled_on=rolled_on,
        start_price=start_price,
    )
    session.add(rollover)
    session.flush()
    return rollover


def list_rollovers(session: Session, from_pick_id: int) -> Sequence[Rollover]:
    """Oldest first; the last one is what the position holds now."""
    return session.scalars(
        select(Rollover).where(Rollover.from_pick_id == from_pick_id).order_by(Rollover.rolled_on)
    ).all()


def list_rollovers_without_price(session: Session) -> Sequence[Rollover]:
    """Rollovers whose buy-day open isn't filled in yet, oldest first."""
    return session.scalars(
        select(Rollover)
        .where(Rollover.start_price.is_(None))
        .order_by(Rollover.rolled_on, Rollover.id)
    ).all()


# --- week results -------------------------------------------------------------------------


@dataclass(frozen=True)
class WeekResultRow:
    participant_id: int
    missed: bool
    effective_return_pct: Decimal | None
    is_winner: bool
    start_price: Decimal | None = None
    end_price: Decimal | None = None
    return_pct: Decimal | None = None


def replace_week_results(session: Session, week_id: int, rows: Iterable[WeekResultRow]) -> None:
    """Delete and rewrite a week's results, so finalize and recompute are idempotent."""
    session.execute(delete(WeekResult).where(WeekResult.week_id == week_id))
    session.add_all(
        WeekResult(
            week_id=week_id,
            participant_id=r.participant_id,
            start_price=r.start_price,
            end_price=r.end_price,
            return_pct=r.return_pct,
            missed=r.missed,
            effective_return_pct=r.effective_return_pct,
            is_winner=r.is_winner,
        )
        for r in rows
    )
    session.flush()


def list_week_results(session: Session, week_id: int) -> Sequence[WeekResult]:
    return session.scalars(
        select(WeekResult).where(WeekResult.week_id == week_id).order_by(WeekResult.participant_id)
    ).all()


# --- research views (Research section, not a game fact) -----------------------------------


def upsert_research_view(
    session: Session, *, ticker: str, name: str | None, participant_id: int, viewed_at: datetime
) -> None:
    values = {"ticker": ticker.upper(), "participant_id": participant_id, "viewed_at": viewed_at}
    stmt = pg_insert(ResearchView).values(name=name, **values)
    set_ = {"participant_id": participant_id, "viewed_at": viewed_at}
    if name:
        set_["name"] = name
    session.execute(stmt.on_conflict_do_update(index_elements=["ticker"], set_=set_))


def list_research_views(session: Session, limit: int = 12) -> Sequence[ResearchView]:
    return session.scalars(
        select(ResearchView).order_by(ResearchView.viewed_at.desc()).limit(limit)
    ).all()


# --- watchlist (Research R5) --------------------------------------------------------------


def list_watchlist(session: Session, participant_id: int) -> Sequence[WatchlistItem]:
    """One player's watchlist, newest first."""
    return session.scalars(
        select(WatchlistItem)
        .where(WatchlistItem.participant_id == participant_id)
        .order_by(WatchlistItem.added_at.desc(), WatchlistItem.ticker)
    ).all()


def get_watchlist_item(session: Session, participant_id: int, ticker: str) -> WatchlistItem | None:
    return session.get(WatchlistItem, (participant_id, ticker.upper()))


def count_watchlist(session: Session, participant_id: int) -> int:
    return (
        session.scalar(select(func.count()).where(WatchlistItem.participant_id == participant_id))
        or 0
    )


def add_watchlist_item(
    session: Session, *, participant_id: int, ticker: str, name: str | None, added_at: datetime
) -> WatchlistItem:
    item = WatchlistItem(
        participant_id=participant_id, ticker=ticker.upper(), name=name, added_at=added_at
    )
    session.add(item)
    session.flush()
    return item


def remove_watchlist_item(session: Session, participant_id: int, ticker: str) -> None:
    session.execute(
        delete(WatchlistItem).where(
            WatchlistItem.participant_id == participant_id,
            WatchlistItem.ticker == ticker.upper(),
        )
    )


# --- the Wheel ----------------------------------------------------------------------------


def active_security_ids(session: Session) -> Sequence[int]:
    """Every stock the players can pick right now (active, not marked as stopped)."""
    return session.scalars(
        select(Security.id)
        .where(Security.status == "active", Security.last_trade_date.is_(None))
        .order_by(Security.id)
    ).all()


def get_wheel_pick(session: Session, week_id: int) -> WheelPick | None:
    return session.get(WheelPick, week_id)


def list_wheel_picks(
    session: Session, week_ids: Iterable[int] | None = None
) -> Sequence[WheelPick]:
    stmt = select(WheelPick).order_by(WheelPick.week_id)
    if week_ids is not None:
        stmt = stmt.where(WheelPick.week_id.in_(list(week_ids)))
    return session.scalars(stmt).all()


def add_wheel_pick(
    session: Session, *, week_id: int, security_id: int, pool_size: int, tries: int, at: datetime
) -> WheelPick:
    row = WheelPick(
        week_id=week_id, security_id=security_id, pool_size=pool_size, tries=tries, spun_at=at
    )
    session.add(row)
    session.flush()
    return row


# --- the Wildcard -------------------------------------------------------------------------


def active_tickers(session: Session) -> Sequence[str]:
    """Tickers of every stock the players can pick right now."""
    return session.scalars(
        select(Security.ticker)
        .where(Security.status == "active", Security.last_trade_date.is_(None))
        .order_by(Security.ticker)
    ).all()


def get_wildcard_rule(session: Session, week_id: int) -> WildcardRule | None:
    return session.get(WildcardRule, week_id)


def list_wildcard_rules(session: Session, week_ids: Iterable[int]) -> Sequence[WildcardRule]:
    return session.scalars(
        select(WildcardRule)
        .where(WildcardRule.week_id.in_(list(week_ids)))
        .order_by(WildcardRule.week_id)
    ).all()


def save_wildcard_rule(
    session: Session, *, week_id: int, kind: str, params: dict, label: str, at: datetime
) -> WildcardRule:
    """Add the week's rule, or replace it (a re-roll)."""
    row = get_wildcard_rule(session, week_id)
    if row is None:
        row = WildcardRule(week_id=week_id)
        session.add(row)
    row.kind, row.params, row.label, row.drawn_at = kind, dict(params), label, at
    session.flush()
    return row


def get_wildcard_pick(session: Session, week_id: int, participant_id: int) -> WildcardPick | None:
    return session.scalar(
        select(WildcardPick).where(
            WildcardPick.week_id == week_id, WildcardPick.participant_id == participant_id
        )
    )


def list_wildcard_picks(
    session: Session, week_ids: Iterable[int] | None = None
) -> Sequence[WildcardPick]:
    stmt = select(WildcardPick).order_by(WildcardPick.week_id, WildcardPick.participant_id)
    if week_ids is not None:
        stmt = stmt.where(WildcardPick.week_id.in_(list(week_ids)))
    return session.scalars(stmt).all()


def save_wildcard_pick(
    session: Session,
    *,
    week_id: int,
    participant_id: int,
    security_id: int,
    wager: int,
    check: dict | None,
    at: datetime,
) -> WildcardPick:
    """Create the Wildcard pick or change its stock or wager, and log the change. Lock,
    rule and ticker checks are the service's job."""
    pick = get_wildcard_pick(session, week_id, participant_id)
    if pick is None:
        pick = WildcardPick(
            week_id=week_id,
            participant_id=participant_id,
            security_id=security_id,
            wager=wager,
            check=check,
            submitted_at=at,
            updated_at=at,
        )
        session.add(pick)
        session.flush()
        old_security_id, old_wager = None, None
    elif pick.security_id == security_id and pick.wager == wager:
        return pick
    else:
        old_security_id, old_wager = pick.security_id, pick.wager
        pick.security_id, pick.wager, pick.check, pick.updated_at = security_id, wager, check, at
        session.flush()
    session.add(
        WildcardPickHistory(
            wildcard_pick_id=pick.id,
            old_security_id=old_security_id,
            new_security_id=security_id,
            old_wager=old_wager,
            new_wager=wager,
            changed_at=at,
        )
    )
    session.flush()
    return pick


def list_wildcard_pick_history(session: Session, pick_id: int) -> Sequence[WildcardPickHistory]:
    return session.scalars(
        select(WildcardPickHistory)
        .where(WildcardPickHistory.wildcard_pick_id == pick_id)
        .order_by(WildcardPickHistory.changed_at, WildcardPickHistory.id)
    ).all()


# --- Kalshi section (context/KALSHI_PLAN.md) ---------------------------------------------


def get_kalshi_pick(session: Session, participant_id: int, market: str) -> KalshiPick | None:
    return session.scalar(
        select(KalshiPick).where(
            KalshiPick.participant_id == participant_id, KalshiPick.market == market
        )
    )


def kalshi_picks_for_player_between(
    session: Session, participant_id: int, start: datetime, end: datetime
) -> Sequence[KalshiPick]:
    """A player's bets with a tipoff in [start, end]."""
    return session.scalars(
        select(KalshiPick).where(
            KalshiPick.participant_id == participant_id,
            KalshiPick.starts_at >= start,
            KalshiPick.starts_at <= end,
        )
    ).all()


def kalshi_picks_between(
    session: Session, start: datetime, end: datetime
) -> Sequence[tuple[KalshiPick, KalshiMarket | None]]:
    """Every bet with a tipoff in [start, end), with its market's result if known."""
    return session.execute(
        select(KalshiPick, KalshiMarket)
        .outerjoin(KalshiMarket, KalshiMarket.market == KalshiPick.market)
        .where(KalshiPick.starts_at >= start, KalshiPick.starts_at < end)
        .order_by(KalshiPick.starts_at, KalshiPick.game, KalshiPick.id)
    ).all()  # type: ignore[return-value]


def unsettled_kalshi_picks_before(
    session: Session, before: datetime
) -> Sequence[tuple[KalshiPick, KalshiMarket | None]]:
    """Bets with a tipoff before `before` whose market has no result yet."""
    return session.execute(
        select(KalshiPick, KalshiMarket)
        .outerjoin(KalshiMarket, KalshiMarket.market == KalshiPick.market)
        .where(KalshiPick.starts_at < before, KalshiMarket.result.is_(None))
        .order_by(KalshiPick.starts_at, KalshiPick.game, KalshiPick.id)
    ).all()  # type: ignore[return-value]


def last_kalshi_bet_received(session: Session) -> datetime | None:
    """When the last bet arrived through the upload (imports don't count)."""
    return session.scalar(
        select(func.max(KalshiPick.received_at)).where(KalshiPick.imported.is_(False))
    )


def all_kalshi_picks(session: Session) -> Sequence[tuple[KalshiPick, KalshiMarket | None]]:
    """Every bet, with its market's result if known (for the record)."""
    return session.execute(
        select(KalshiPick, KalshiMarket)
        .outerjoin(KalshiMarket, KalshiMarket.market == KalshiPick.market)
        .order_by(KalshiPick.starts_at, KalshiPick.id)
    ).all()  # type: ignore[return-value]


def kalshi_markets_to_settle(session: Session, start: datetime, end: datetime) -> list[str]:
    """Markets with no result saved yet, of bets whose tipoff is before `end`: uploaded bets
    with a tipoff from `start`, imported bets however old. Newest first, so old markets that
    keep failing can't hold up new ones (Cole, 2026-12-28)."""
    return list(
        session.scalars(
            select(KalshiPick.market)
            .outerjoin(KalshiMarket, KalshiMarket.market == KalshiPick.market)
            .where(
                KalshiPick.starts_at < end,
                or_(KalshiPick.starts_at >= start, KalshiPick.imported.is_(True)),
                KalshiMarket.result.is_(None),
            )
            .group_by(KalshiPick.market)
            .order_by(func.max(KalshiPick.starts_at).desc(), KalshiPick.market)
        )
    )


def kalshi_picks_to_check(session: Session, end: datetime) -> Sequence[KalshiPick]:
    """Uploaded bets with a tipoff before `end` whose start time isn't known yet, however
    old, so a long outage loses none. Newest first (Cole, 2026-12-28)."""
    return session.scalars(
        select(KalshiPick)
        .where(
            KalshiPick.imported.is_(False),
            KalshiPick.nba_start.is_(None),
            KalshiPick.starts_at < end,
        )
        .order_by(KalshiPick.starts_at.desc(), KalshiPick.id)
    ).all()


def first_kalshi_upload(session: Session) -> datetime | None:
    """When the first bet arrived through the upload (KX-D14's import cutoff)."""
    return session.scalar(
        select(func.min(KalshiPick.received_at)).where(KalshiPick.imported.is_(False))
    )
