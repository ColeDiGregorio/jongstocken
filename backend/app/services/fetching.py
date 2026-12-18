"""Daily price upkeep: fetch_prices (6:00 PM ET, plus evening batches) and reconcile (6:30 PM).

What needs prices:
- Running picks (locked weeks): every trading day of the week so far. Fetched first.
- Held positions (every pick of a locked or final week, held forever): each stock the
  position has held (the pick's stock, then each rollover), from the day it was bought.
- The Wheel's stocks (context/WHEEL_PLAN.md): its running stock with the running picks,
  then every stock it has landed on, held forever like a pick.
- The Wildcard's running stocks (context/WILDCARD_PLAN.md): last of all, so they never take
  the game's requests first; never held after their week (score_wildcard fills any gap).

Rollovers waiting for their buy-day open get their start price once it is stored.

Each stock costs at most one request per run (only days not stored are asked for), and a
run stops at `max_requests` or when the rate limiter says no, so held positions are
refreshed in batches within Tiingo's hourly cap. Every run is idempotent.

Reconcile also flags a stock that failed its last two trading days (no bar, or Tiingo's
stale bar: volume 0 repeating the previous close) for Cole to mark renamed or delisted
with cli.py. Flags are derived each time, never stored.
"""

import logging
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Security
from app.domain.calendar import (
    is_trading_day,
    last_closed_session,
    previous_trading_day,
    to_eastern,
)
from app.providers.base import (
    DailyBar,
    PriceProvider,
    ProviderError,
    RateLimitedError,
    TickerNotFoundError,
)
from app.services.prices import current_security, fill_prices, last_trade_date, stored_bars
from app.services.rollovers import fill_rollover_prices

log = logging.getLogger(__name__)

FETCH_BATCH = 25  # requests per run; leaves room under the 40/hour cap for the other jobs


@dataclass(frozen=True)
class Need:
    security: Security  # the stock under its newest ticker
    first: date  # earliest day whose price is needed
    running: bool  # held by a running pick (fetched first)
    wildcard_only: bool = False  # needed only by a running Wildcard pick (fetched last)


def price_needs(session: Session) -> list[Need]:
    """Every stock whose prices the game needs, running picks first, then by ticker; then
    stocks only a running Wildcard pick needs."""
    weeks = {w.id: w for w in repo.list_weeks_by_status(session, "locked", "final")}
    needs: dict[int, Need] = {}

    def add(security: Security, first: date, running: bool) -> None:
        target = current_security(session, security)
        old = needs.get(target.id)
        if old is not None:
            first, running = min(first, old.first), running or old.running
        needs[target.id] = Need(target, first, running)

    for pick in repo.list_picks_in_weeks(session, weeks):
        week = weeks[pick.week_id]
        add(session.get_one(Security, pick.security_id), week.start_date, week.status == "locked")
        for rollover in repo.list_rollovers(session, pick.id):
            add(session.get_one(Security, rollover.to_security_id), rollover.rolled_on, False)
    wheel_weeks = {w.id: w for w in repo.list_weeks_by_status(session, "locked", "final", "void")}
    for spun in repo.list_wheel_picks(session, wheel_weeks):
        week = wheel_weeks[spun.week_id]
        add(session.get_one(Security, spun.security_id), week.start_date, week.status == "locked")
    running = [w for w in weeks.values() if w.status == "locked"]
    for wild in repo.list_wildcard_picks(session, [w.id for w in running]):
        target = current_security(session, session.get_one(Security, wild.security_id))
        if target.id not in needs:
            needs[target.id] = Need(target, weeks[wild.week_id].start_date, True, True)
    return sorted(needs.values(), key=lambda n: (n.wildcard_only, not n.running, n.security.ticker))


@dataclass
class FetchResult:
    requests: int = 0
    up_to_date: int = 0  # stocks needing nothing
    fetched: list[str] = field(default_factory=list)  # tickers a request was sent for
    failed: list[str] = field(default_factory=list)  # "TICKER: reason"
    left: int = 0  # stocks not reached (batch size or rate cap); a later run does them
    rollovers_priced: int = 0  # rollovers whose buy-day open was filled in

    def __str__(self) -> str:
        out = (
            f"{self.requests} request(s); fetched {len(self.fetched)}, up to date {self.up_to_date}"
        )
        if self.failed:
            out += f"; failed: {', '.join(self.failed)}"
        if self.left:
            out += f"; {self.left} left for a later batch"
        if self.rollovers_priced:
            out += f"; {self.rollovers_priced} rollover price(s) filled"
        return out


def fetch_needed_prices(
    session: Session, provider: PriceProvider, now: datetime, max_requests: int = FETCH_BATCH
) -> FetchResult:
    """Store every needed price up to the last closed trading day."""
    through = last_closed_session(now)
    result = FetchResult()
    needs = price_needs(session)
    for i, need in enumerate(needs):
        if need.first > through:
            result.up_to_date += 1  # bought today, before the close
            continue
        if result.requests >= max_requests:
            result.left = len(needs) - i
            break
        try:
            sent = fill_prices(session, provider, need.security, need.first, through)
        except RateLimitedError as exc:
            log.warning("rate limited: %s", exc)
            result.left = len(needs) - i
            break
        except TickerNotFoundError:
            result.requests += 1
            result.failed.append(f"{need.security.ticker}: not found")
            continue
        except ProviderError as exc:
            result.requests += 1
            result.failed.append(f"{need.security.ticker}: {exc}")
            continue
        if sent:
            result.requests += 1
            result.fetched.append(need.security.ticker)
        else:
            result.up_to_date += 1
    result.rollovers_priced = fill_rollover_prices(session)
    return result


def fetch_prices(session: Session, provider: PriceProvider, now: datetime) -> FetchResult | None:
    """The fetch_prices job. Trading days only (None on other days)."""
    if not is_trading_day(to_eastern(now).date()):
        return None
    return fetch_needed_prices(session, provider, now)


# --- reconcile ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Flag:
    ticker: str
    security_id: int
    days: tuple[date, date]  # the two trading days that failed
    reason: str

    def __str__(self) -> str:
        return (
            f"{self.ticker}: {self.reason} on {self.days[0]} and {self.days[1]}; mark it with "
            f"cli.py rename {self.ticker} NEW or cli.py delist {self.ticker} LAST_TRADE_DATE"
        )


def _failed(bar: DailyBar | None, prev_close) -> bool:
    """No bar, or Tiingo's stale bar after a stock stops trading (decided in phase 4)."""
    if bar is None:
        return True
    return bar.volume == 0 and bar.open == bar.close == prev_close


def find_flags(session: Session, provider: PriceProvider, now: datetime) -> list[Flag]:
    """Stocks the game still holds whose last two trading days failed. Only stocks whose
    stored prices look wrong for those days are checked with the provider (one request
    each, to read volume)."""
    d2 = last_closed_session(now)
    d1 = previous_trading_day(d2)
    d0 = previous_trading_day(d1)
    flags = []
    for need in price_needs(session):
        sec = need.security
        if sec.status != "active" or last_trade_date(session, sec) is not None:
            continue
        if need.first > d1:
            continue  # held for under two trading days
        stored = stored_bars(session, sec, d0, d2)
        looks_ok = all(
            d in stored
            and not (stored[d].open == stored[d].close == getattr(stored.get(p), "close", None))
            for p, d in ((d0, d1), (d1, d2))
        )
        if looks_ok:
            continue
        try:
            bars = {b.trade_date: b for b in provider.daily_bars(sec.ticker, d0, d2)}
        except TickerNotFoundError:
            flags.append(Flag(sec.ticker, sec.id, (d1, d2), "not found at the provider"))
            continue
        prev = {d1: getattr(bars.get(d0), "close", None), d2: getattr(bars.get(d1), "close", None)}
        if _failed(bars.get(d1), prev[d1]) and _failed(bars.get(d2), prev[d2]):
            flags.append(Flag(sec.ticker, sec.id, (d1, d2), "did not trade"))
    return flags


@dataclass(frozen=True)
class ReconcileResult:
    fetch: FetchResult
    flags: list[Flag]

    def __str__(self) -> str:
        out = f"fill: {self.fetch}"
        if self.flags:
            out += "; FLAGGED: " + " | ".join(str(f) for f in self.flags)
        return out


def reconcile(session: Session, provider: PriceProvider, now: datetime) -> ReconcileResult | None:
    """The reconcile job: fill any missed fetch, then flag stocks that stopped trading.
    Trading days only (None on other days)."""
    if not is_trading_day(to_eastern(now).date()):
        return None
    fetched = fetch_needed_prices(session, provider, now)
    try:
        flags = find_flags(session, provider, now)
    except RateLimitedError as exc:
        log.warning("reconcile: rate limited before flag check finished: %s", exc)
        flags = []
    for f in flags:
        log.warning("FLAG %s", f)
    return ReconcileResult(fetched, flags)
