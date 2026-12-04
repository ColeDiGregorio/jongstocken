"""The Wheel: a random-stock benchmark beside the game (context/WHEEL_PLAN.md, approved by
Cole 2026-12-04). It never wins a week or takes a rank; the game's scoring, standings and
portfolios never read wheel_picks.

- spin_wheel (job, hourly): every locked week without a spin gets one. The pool is every
  stock the players can pick, minus that week's picks. A drawn stock must have traded on
  each of the 5 trading days before the lock day (one provider request), so a stock with no
  trades can't leave the Wheel without a price; otherwise it spins again, at most 5 times
  per run. A week that is already final is spun only by hand (cli.py spin WEEK_ID).
- score_wheel (job, hourly): once the game's week is final (or void), the Wheel's return
  from stored prices, with the same formula as a pick. The game never waits for it.
- rescore_all (cli.py recompute): rebuilds every Wheel return from stored prices.

Its stock stopping mid-week ends its week at the last close, like a pick; a stock that
stopped before the week started leaves the Wheel without a result that week (it sat out).
"""

import secrets
from dataclasses import dataclass, field
from datetime import date, datetime
from random import Random

from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Security, Week, WheelPick
from app.domain.calendar import previous_trading_day, to_eastern, trading_days
from app.domain.scoring import MissingPriceError, StoppedBeforeWeekError, pick_return
from app.domain.wheel import EmptyPoolError, spin
from app.providers.base import PriceProvider, ProviderError, TickerNotFoundError
from app.services.errors import ConflictError, NotFoundError
from app.services.prices import current_security, fill_prices, last_trade_date, stored_bars

CHECK_DAYS = 5  # trading days a drawn stock must have traded on, before the lock day
MAX_TRIES = 5  # draws per run before giving up until the next run

# The OS's randomness: unseeded, so nobody can predict a spin. Tests replace it.
RNG: Random = secrets.SystemRandom()


def check_window(week: Week) -> tuple[date, ...]:
    """The 5 trading days before the lock day. The lock day itself is left out: its bar
    isn't published yet when the Wheel spins just after the close. Fixed by the week, so a
    late spin checks exactly what an on-time one would have."""
    last = previous_trading_day(to_eastern(week.lock_at).date())
    first = last
    for _ in range(CHECK_DAYS - 1):
        first = previous_trading_day(first)
    return trading_days(first, last)


def traded_every_day(provider: PriceProvider, ticker: str, days: tuple[date, ...]) -> bool:
    """One request: a bar with volume on each day. Provider errors other than an unknown
    ticker are raised (try again later), never read as "didn't trade"."""
    try:
        bars = {b.trade_date: b for b in provider.daily_bars(ticker, days[0], days[-1])}
    except TickerNotFoundError:
        return False
    return all(d in bars and bars[d].volume > 0 for d in days)


def spin_pool(session: Session, week: Week) -> list[int]:
    """Every stock the players can pick now, minus the stocks picked this week."""
    picked: set[int] = set()
    for pick in repo.list_picks(session, week.id):
        security = session.get_one(Security, pick.security_id)
        picked |= {security.id, current_security(session, security).id}
    return [sid for sid in repo.active_security_ids(session) if sid not in picked]


class GaveUpError(Exception):
    """MAX_TRIES draws in a row failed the 5-day check."""


def spin_week(
    session: Session, provider: PriceProvider, week: Week, now: datetime, rng: Random
) -> WheelPick:
    """Spin for one week and save it. Raises GaveUpError, EmptyPoolError or ProviderError
    (nothing saved; the next run tries again)."""
    pool = spin_pool(session, week)
    days = check_window(week)
    left = set(pool)
    for tries in range(1, MAX_TRIES + 1):
        security_id = spin(left, rng)
        left.discard(security_id)
        security = session.get_one(Security, security_id)
        if traded_every_day(provider, security.ticker, days):
            return repo.add_wheel_pick(
                session,
                week_id=week.id,
                security_id=security_id,
                pool_size=len(pool),
                tries=tries,
                at=now,
            )
    raise GaveUpError(f"{MAX_TRIES} draws in a row hadn't traded every day before the lock")


@dataclass
class SpinResult:
    spun: list[tuple[int, str]] = field(default_factory=list)  # (week id, ticker)
    not_spun: list[tuple[int, str]] = field(default_factory=list)  # (week id, reason)

    def __str__(self) -> str:
        parts = [f"week {w}: the Wheel landed on {t}" for w, t in self.spun]
        parts += [f"week {w} not spun ({why}); will retry" for w, why in self.not_spun]
        return "; ".join(parts)


def spin_due_weeks(
    session: Session, provider: PriceProvider, now: datetime, rng: Random | None = None
) -> SpinResult | None:
    """The spin_wheel job: spin every locked week that has no spin yet, oldest first.
    None when there is nothing to spin. Idempotent: a week is spun at most once."""
    rng = rng or RNG
    due = [
        w
        for w in repo.list_weeks_by_status(session, "locked")
        if repo.get_wheel_pick(session, w.id) is None
    ]
    if not due:
        return None
    result = SpinResult()
    for week in due:
        try:
            row = spin_week(session, provider, week, now, rng)
        except (GaveUpError, EmptyPoolError) as exc:
            result.not_spun.append((week.id, str(exc)))
            continue
        except ProviderError as exc:  # rate limit or provider down: stop, retry next run
            result.not_spun.append((week.id, f"price check failed: {exc}"))
            break
        result.spun.append((week.id, session.get_one(Security, row.security_id).ticker))
    return result


def spin_by_hand(
    session: Session,
    provider: PriceProvider,
    week_id: int,
    now: datetime,
    rng: Random | None = None,
) -> WheelPick:
    """cli.py spin WEEK_ID: spin a week the job didn't (for example, one that is already
    final). Same pool and same 5-day check as of that week's lock."""
    week = repo.get_week(session, week_id)
    if week is None:
        raise NotFoundError("unknown_week", f"No week {week_id}.")
    if week.status == "open":
        raise ConflictError("week_not_locked", "The Wheel spins only after the week locks.")
    if repo.get_wheel_pick(session, week.id) is not None:
        raise ConflictError("already_spun", f"Week {week_id} already has the Wheel's stock.")
    try:
        return spin_week(session, provider, week, now, rng or RNG)
    except (GaveUpError, EmptyPoolError) as exc:
        raise ConflictError("spin_failed", str(exc)) from None


# --- the Wheel's result ---------------------------------------------------------------------


class _SatOutError(Exception):
    """Its stock stopped trading before the week started: no result that week."""


def _score(session: Session, week: Week, row: WheelPick) -> None:
    """Set the row's prices and return from stored bars. Raises MissingPriceError, _SatOutError."""
    security = session.get_one(Security, row.security_id)
    bars = stored_bars(session, security, week.start_date, week.end_date)
    days = trading_days(week.start_date, week.end_date)
    try:
        r = pick_return(bars, days, last_trade_date(session, security))
    except StoppedBeforeWeekError:
        row.start_price = row.end_price = row.return_pct = None
        raise _SatOutError from None
    row.start_price, row.end_price, row.return_pct = r.start_price, r.end_price, r.return_pct


def _stopped_before(session: Session, week: Week, row: WheelPick) -> bool:
    end = last_trade_date(session, session.get_one(Security, row.security_id))
    return end is not None and end < week.start_date


@dataclass
class ScoreResult:
    scored: list[tuple[int, str]] = field(default_factory=list)  # (week id, return)
    not_ready: list[tuple[int, str]] = field(default_factory=list)  # (week id, reason)

    def __str__(self) -> str:
        parts = [f"week {w}: the Wheel returned {r}" for w, r in self.scored]
        parts += [f"week {w} not ready ({why}); will retry" for w, why in self.not_ready]
        return "; ".join(parts) or "nothing to score"


def _unscored(session: Session) -> list[tuple[Week, WheelPick]]:
    weeks = {w.id: w for w in repo.list_weeks_by_status(session, "final", "void")}
    return [
        (weeks[row.week_id], row)
        for row in repo.list_wheel_picks(session, weeks)
        if row.return_pct is None and not _stopped_before(session, weeks[row.week_id], row)
    ]


def score_wheel(
    session: Session, provider: PriceProvider | None, now: datetime
) -> ScoreResult | None:
    """The score_wheel job: the Wheel's return for every final or void week that has a spin
    and no return yet, fetching any missing price first. None when there is nothing to do.
    Idempotent: a scored week is left alone (rescore_all rebuilds)."""
    todo = _unscored(session)
    if not todo:
        return None
    result = ScoreResult()
    for week, row in todo:
        security = session.get_one(Security, row.security_id)
        if provider is not None:
            try:
                fill_prices(session, provider, security, week.start_date, week.end_date)
            except ProviderError as exc:
                result.not_ready.append((week.id, f"price fetch failed: {exc}"))
                continue
        try:
            _score(session, week, row)
        except MissingPriceError as exc:
            result.not_ready.append((week.id, f"no price for {security.ticker} on {exc.day}"))
            continue
        session.flush()
        result.scored.append((week.id, f"{row.return_pct:f}"))
    return result


@dataclass(frozen=True)
class RescoreResult:
    weeks: int
    changed: list[int]
    not_ready: list[tuple[int, str]]

    def __str__(self) -> str:
        out = f"the Wheel: rebuilt {self.weeks} week(s); changed: {self.changed or 'none'}"
        if self.not_ready:
            out += "; missing prices: " + "; ".join(f"week {w}: {why}" for w, why in self.not_ready)
        return out


def rescore_all(session: Session) -> RescoreResult:
    """Rebuild the Wheel's return for every final or void week from stored prices only."""
    weeks = {w.id: w for w in repo.list_weeks_by_status(session, "final", "void")}
    rows = repo.list_wheel_picks(session, weeks)
    changed, not_ready = [], []
    for row in rows:
        before = (row.start_price, row.end_price, row.return_pct)
        try:
            _score(session, weeks[row.week_id], row)
        except _SatOutError:
            pass
        except MissingPriceError as exc:
            not_ready.append((row.week_id, f"no price on {exc.day}"))
            continue
        session.flush()
        if (row.start_price, row.end_price, row.return_pct) != before:
            changed.append(row.week_id)
    return RescoreResult(len(rows) - len(not_ready), changed, not_ready)
