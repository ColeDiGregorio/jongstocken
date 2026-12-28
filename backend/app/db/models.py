"""The eight fact tables (context/PLAN.md, "Data model"), the Wheel's table (wheel_picks,
context/WHEEL_PLAN.md), the Wildcard's tables (wildcard_rules, wildcard_picks,
wildcard_pick_history; context/WILDCARD_PLAN.md), the Kalshi section's tables (kalshi_picks,
kalshi_markets; context/KALSHI_PLAN.md), plus display tables: live_quotes
(game), research_views and watchlist_items (Research section).

Portfolios and standings are computed from the facts, never stored by hand.
Prices are NUMERIC(14,4), returns NUMERIC(12,8); timestamps are timestamptz (UTC).
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

PRICE = Numeric(14, 4)
RETURN = Numeric(12, 8)
SPLIT = Numeric(18, 8)

WEEK_STATUSES = ("open", "locked", "final", "void")
SECURITY_STATUSES = ("active", "renamed", "delisted")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Participant(Base):
    __tablename__ = "participants"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)  # stable key, e.g. "cole"
    display_name: Mapped[str] = mapped_column(String(100))
    # Cloudflare Access login, stored lower case so lookups are case-insensitive.
    email: Mapped[str] = mapped_column(String(320), unique=True)
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))

    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lower"),)


class Week(Base):
    __tablename__ = "weeks"

    id: Mapped[int] = mapped_column(primary_key=True)
    start_date: Mapped[date] = mapped_column(Date, unique=True)  # first trading day
    end_date: Mapped[date] = mapped_column(Date)  # last trading day
    lock_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    month_key: Mapped[str] = mapped_column(String(7))  # YYYY-MM of end_date
    status: Mapped[str] = mapped_column(String(10), server_default=text("'open'"))

    __table_args__ = (
        CheckConstraint(_in("status", WEEK_STATUSES), name="status"),
        CheckConstraint("end_date >= start_date", name="dates_ordered"),
        CheckConstraint("month_key = to_char(end_date, 'YYYY-MM')", name="month_key_matches_end"),
        Index("ix_weeks_month_key", "month_key"),
    )


class Security(Base):
    __tablename__ = "securities"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticker: Mapped[str] = mapped_column(String(20))  # Tiingo form, e.g. BRK-B
    name: Mapped[str | None] = mapped_column(Text)
    exchange: Mapped[str] = mapped_column(String(20))
    asset_type: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(10), server_default=text("'active'"))
    successor_id: Mapped[int | None] = mapped_column(ForeignKey("securities.id"))
    last_trade_date: Mapped[date | None] = mapped_column(Date)
    final_price: Mapped[Decimal | None] = mapped_column(PRICE)

    __table_args__ = (
        CheckConstraint(_in("status", SECURITY_STATUSES), name="status"),
        CheckConstraint("ticker = upper(ticker)", name="ticker_upper"),
        CheckConstraint(
            "status <> 'renamed' OR successor_id IS NOT NULL", name="renamed_has_successor"
        ),
        # Tickers can be recycled after a delisting, so only one *active* row per ticker.
        Index(
            "uq_securities_active_ticker",
            "ticker",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        Index("ix_securities_ticker", "ticker"),
    )


class Pick(Base):
    __tablename__ = "picks"

    id: Mapped[int] = mapped_column(primary_key=True)
    week_id: Mapped[int] = mapped_column(ForeignKey("weeks.id"))
    participant_id: Mapped[int] = mapped_column(ForeignKey("participants.id"))
    security_id: Mapped[int] = mapped_column(ForeignKey("securities.id"))
    submitted_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()

    __table_args__ = (
        UniqueConstraint("week_id", "participant_id"),
        UniqueConstraint("week_id", "security_id"),
    )


class PickHistory(Base):
    __tablename__ = "pick_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    pick_id: Mapped[int] = mapped_column(ForeignKey("picks.id", ondelete="CASCADE"), index=True)
    old_security_id: Mapped[int | None] = mapped_column(ForeignKey("securities.id"))  # None = first
    new_security_id: Mapped[int] = mapped_column(ForeignKey("securities.id"))
    changed_at: Mapped[datetime] = _now()


class DailyPrice(Base):
    __tablename__ = "daily_prices"

    security_id: Mapped[int] = mapped_column(ForeignKey("securities.id"), primary_key=True)
    trade_date: Mapped[date] = mapped_column(Date, primary_key=True)
    open: Mapped[Decimal] = mapped_column(PRICE)
    close: Mapped[Decimal] = mapped_column(PRICE)
    split_factor: Mapped[Decimal] = mapped_column(SPLIT, server_default=text("1"))
    source: Mapped[str] = mapped_column(String(20))
    fetched_at: Mapped[datetime] = _now()

    __table_args__ = (
        CheckConstraint("open > 0 AND close > 0", name="prices_positive"),
        CheckConstraint("split_factor > 0", name="split_positive"),
    )


class Rollover(Base):
    __tablename__ = "rollovers"

    id: Mapped[int] = mapped_column(primary_key=True)
    # The original pick; a position rolled more than once has several rows, latest = current.
    from_pick_id: Mapped[int] = mapped_column(ForeignKey("picks.id"), index=True)
    to_security_id: Mapped[int] = mapped_column(ForeignKey("securities.id"))
    rolled_on: Mapped[date] = mapped_column(Date)  # trading day bought, at that day's open
    # That day's open. NULL until the open is stored: a rollover is requested before the
    # open it buys at, and fetch_prices fills this in (decided by Cole 2026-12-03, phase 8).
    start_price: Mapped[Decimal | None] = mapped_column(PRICE)

    __table_args__ = (
        UniqueConstraint("from_pick_id", "rolled_on"),
        CheckConstraint("start_price > 0", name="start_price_positive"),
    )


class WeekResult(Base):
    __tablename__ = "week_results"

    week_id: Mapped[int] = mapped_column(ForeignKey("weeks.id"), primary_key=True)
    participant_id: Mapped[int] = mapped_column(ForeignKey("participants.id"), primary_key=True)
    start_price: Mapped[Decimal | None] = mapped_column(PRICE)  # None when missed
    end_price: Mapped[Decimal | None] = mapped_column(PRICE)
    return_pct: Mapped[Decimal | None] = mapped_column(RETURN)
    missed: Mapped[bool] = mapped_column(Boolean)
    # After the missed-pick rule (domain/); None only in a void week.
    effective_return_pct: Mapped[Decimal | None] = mapped_column(RETURN)
    is_winner: Mapped[bool] = mapped_column(Boolean)

    __table_args__ = (
        CheckConstraint(
            "missed OR (start_price IS NOT NULL AND end_price IS NOT NULL"
            " AND return_pct IS NOT NULL)",
            name="picked_has_prices",
        ),
    )


class WheelPick(Base):
    """The Wheel's stock for a week: a random allowed stock nobody picked, drawn right after
    the lock (context/WHEEL_PLAN.md, approved by Cole 2026-12-04). A benchmark only: the
    game's scoring, standings and portfolios never read this table.

    The spin is a fact. The prices and return are derived (filled by score_wheel once the
    week is final, rebuilt by recompute), like week_results; NULL until then."""

    __tablename__ = "wheel_picks"

    week_id: Mapped[int] = mapped_column(ForeignKey("weeks.id"), primary_key=True)
    security_id: Mapped[int] = mapped_column(ForeignKey("securities.id"))
    pool_size: Mapped[int] = mapped_column(Integer)  # stocks it could have landed on
    tries: Mapped[int] = mapped_column(Integer)  # draws until one passed the 5-day check
    spun_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    start_price: Mapped[Decimal | None] = mapped_column(PRICE)
    end_price: Mapped[Decimal | None] = mapped_column(PRICE)
    return_pct: Mapped[Decimal | None] = mapped_column(RETURN)

    __table_args__ = (
        CheckConstraint("pool_size > 0", name="pool_size_positive"),
        CheckConstraint("tries > 0", name="tries_positive"),
        CheckConstraint(
            "(start_price IS NULL) = (end_price IS NULL)"
            " AND (start_price IS NULL) = (return_pct IS NULL)",
            name="scored_together",
        ),
    )


WILDCARD_KINDS = ("ticker_starts", "ticker_length", "sector", "market_cap")


class WildcardRule(Base):
    """The Wildcard's restriction for a week (context/WILDCARD_PLAN.md, approved by Cole
    2026-12-18): drawn by the draw_wildcard job while the week takes picks. A fact. An
    optional side game: the game's scoring, standings and portfolios never read it."""

    __tablename__ = "wildcard_rules"

    week_id: Mapped[int] = mapped_column(ForeignKey("weeks.id"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))
    params: Mapped[dict] = mapped_column(JSON)  # e.g. {"letter": "A"}, {"band": "under_2b"}
    label: Mapped[str] = mapped_column(Text)  # what players see, e.g. "Four-letter tickers"
    drawn_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (CheckConstraint(_in("kind", WILDCARD_KINDS), name="kind"),)


class WildcardPick(Base):
    """A player's Wildcard stock and wager (0-5) for a week. Stock, wager and what Finnhub
    said (`check`, for sector and market-cap rules) are facts. The prices and return are
    derived (filled by score_wildcard once the week is final, rebuilt by recompute), NULL
    until then and for a pick that isn't entered."""

    __tablename__ = "wildcard_picks"

    id: Mapped[int] = mapped_column(primary_key=True)
    week_id: Mapped[int] = mapped_column(ForeignKey("wildcard_rules.week_id"))
    participant_id: Mapped[int] = mapped_column(ForeignKey("participants.id"))
    security_id: Mapped[int] = mapped_column(ForeignKey("securities.id"))
    wager: Mapped[int] = mapped_column(Integer)
    # What Finnhub said (industry, market cap, when); None for a ticker rule.
    check: Mapped[dict | None] = mapped_column(JSON)
    submitted_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()
    start_price: Mapped[Decimal | None] = mapped_column(PRICE)
    end_price: Mapped[Decimal | None] = mapped_column(PRICE)
    return_pct: Mapped[Decimal | None] = mapped_column(RETURN)

    __table_args__ = (
        UniqueConstraint("week_id", "participant_id"),
        UniqueConstraint("week_id", "security_id"),
        CheckConstraint("wager BETWEEN 0 AND 5", name="wager_range"),
        CheckConstraint(
            "(start_price IS NULL) = (end_price IS NULL)"
            " AND (start_price IS NULL) = (return_pct IS NULL)",
            name="scored_together",
        ),
    )


class WildcardPickHistory(Base):
    """Every Wildcard stock or wager change before the lock (the first submission too)."""

    __tablename__ = "wildcard_pick_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    wildcard_pick_id: Mapped[int] = mapped_column(
        ForeignKey("wildcard_picks.id", ondelete="CASCADE"), index=True
    )
    old_security_id: Mapped[int | None] = mapped_column(ForeignKey("securities.id"))
    new_security_id: Mapped[int] = mapped_column(ForeignKey("securities.id"))
    old_wager: Mapped[int | None] = mapped_column(Integer)  # None = first submission
    new_wager: Mapped[int] = mapped_column(Integer)
    changed_at: Mapped[datetime] = _now()


class LiveQuote(Base):
    """Latest intraday price per stock, overwritten by the snapshot_live job every 15 minutes
    in market hours. A display cache, not a fact: scoring never reads it (decided by Cole
    2026-12-03, phase 7)."""

    __tablename__ = "live_quotes"

    security_id: Mapped[int] = mapped_column(ForeignKey("securities.id"), primary_key=True)
    price: Mapped[Decimal] = mapped_column(PRICE)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # the provider's time
    fetched_at: Mapped[datetime] = _now()

    __table_args__ = (CheckConstraint("price > 0", name="price_positive"),)


class ResearchView(Base):
    """Recently viewed stocks in the Research section, shared by the three players: one row
    per ticker with its last viewer and time. Not a game fact: the game never reads it
    (decided by Cole 2026-12-04, context/RESEARCH_PLAN.md)."""

    __tablename__ = "research_views"

    ticker: Mapped[str] = mapped_column(String(20), primary_key=True)  # Tiingo form, BRK-B
    name: Mapped[str | None] = mapped_column(Text)  # company name when the view was saved
    participant_id: Mapped[int] = mapped_column(ForeignKey("participants.id"))
    viewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    __table_args__ = (CheckConstraint("ticker = upper(ticker)", name="ticker_upper"),)


class WatchlistItem(Base):
    """A stock one player is watching in the Research section. Each player sees only their
    own list (at most 25). Not a game fact: the game never reads it (approved by Cole
    2026-12-04, context/RESEARCH_PLAN.md R5)."""

    __tablename__ = "watchlist_items"

    participant_id: Mapped[int] = mapped_column(ForeignKey("participants.id"), primary_key=True)
    ticker: Mapped[str] = mapped_column(String(20), primary_key=True)  # Tiingo form, BRK-B
    name: Mapped[str | None] = mapped_column(Text)  # company name when it was added
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (CheckConstraint("ticker = upper(ticker)", name="ticker_upper"),)


KALSHI_STRATEGIES = ("moneyline", "props")
KALSHI_SIDES = ("yes", "no")
KALSHI_RESULTS = ("yes", "no", "other")
CHANCE = Numeric(12, 8)
# Kalshi's settlement_value_dollars has up to 6 decimals (Cole, 2026-12-28).
SETTLED_VALUE = Numeric(14, 6)


class KalshiPick(Base):
    """One paper bet from a player's Kalshi trader (context/KALSHI_PLAN.md, approved by Cole
    2026-12-23). A fact: final once received, never edited. An add-on: the game's scoring,
    standings and portfolios never read it.

    Everything but `received_at`, `imported` and `nba_start` is what the trader sent.
    `nba_start` is the game's start on the NBA's schedule, filled in by the results job
    (KX-D7); NULL until then."""

    __tablename__ = "kalshi_picks"

    id: Mapped[int] = mapped_column(primary_key=True)
    participant_id: Mapped[int] = mapped_column(ForeignKey("participants.id"))
    game: Mapped[str] = mapped_column(String(40))  # e.g. "LAL@BOS"
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # trader's tipoff
    strategy: Mapped[str] = mapped_column(String(10))
    bet: Mapped[str] = mapped_column(Text)  # the bet in words
    nba_player: Mapped[str | None] = mapped_column(String(100))  # props only
    market: Mapped[str] = mapped_column(String(80))  # Kalshi market ticker
    side: Mapped[str] = mapped_column(String(3))
    price: Mapped[Decimal] = mapped_column(PRICE)  # dollars per contract
    chance: Mapped[Decimal] = mapped_column(CHANCE)  # the model's chance the bet wins
    contracts: Mapped[int] = mapped_column(Integer)
    cost: Mapped[Decimal] = mapped_column(PRICE)  # dollars, fee included
    picked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # trader's clock
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    imported: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    nba_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("participant_id", "market"),
        Index("ix_kalshi_picks_starts_at", "starts_at"),
        CheckConstraint(_in("strategy", KALSHI_STRATEGIES), name="strategy"),
        CheckConstraint(_in("side", KALSHI_SIDES), name="side"),
        CheckConstraint("price > 0 AND price < 1", name="price_range"),
        CheckConstraint("chance > 0 AND chance < 1", name="chance_range"),
        CheckConstraint("contracts >= 1", name="contracts_positive"),
        CheckConstraint("cost >= contracts * price", name="cost_covers_price"),
        CheckConstraint("(strategy = 'props') = (nba_player IS NOT NULL)", name="player_for_props"),
    )


class KalshiMarket(Base):
    """A Kalshi market someone bet on, and how it settled: filled in by the results job
    (context/KALSHI_PLAN.md K2) from Kalshi's public data. `settled_value` is what one YES
    contract paid (1, 0, or between for markets settled some other way); NULL until the
    market is finalized."""

    __tablename__ = "kalshi_markets"

    market: Mapped[str] = mapped_column(String(80), primary_key=True)
    result: Mapped[str | None] = mapped_column(String(10))
    settled_value: Mapped[Decimal | None] = mapped_column(SETTLED_VALUE)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(_in("result", KALSHI_RESULTS), name="result"),
        CheckConstraint("settled_value BETWEEN 0 AND 1", name="settled_value_range"),
        CheckConstraint(
            "(result IS NULL) = (settled_value IS NULL)"
            " AND (result IS NULL) = (settled_at IS NULL)",
            name="settled_together",
        ),
    )
