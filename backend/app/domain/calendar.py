"""NYSE trading calendar and game-week edges. Pure: no database, network, clock or env.

How a week is defined (context/PLAN.md, "Lock" and "Holidays"):

- Every week is anchored on a calendar Tuesday. Its trading days are the NYSE sessions
  from that Tuesday up to (not including) the next Tuesday — normally Tue..Mon.
- start_date: the first of those sessions (Tuesday, or later if Tuesday is a holiday).
- end_date: the last of those sessions (Monday, or earlier if Monday is a holiday).
  This equals "the last trading day's close before the next start".
- lock_at: market close of the last session before start_date — normally Monday 4:00 PM ET,
  1:00 PM on an early-close day, or Friday's close when Monday is a holiday.
- month_key: YYYY-MM of end_date.

Picks for a week are open from the previous week's lock until this week's lock.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import exchange_calendars as xc
import pandas as pd

EASTERN = ZoneInfo("America/New_York")

# Fixed range so results never depend on today's date (exchange_calendars' default does).
CALENDAR_START = date(2020, 1, 1)
CALENDAR_END = date(2040, 12, 31)

TUESDAY = 1  # date.weekday()


class OutsideCalendarError(ValueError):
    """The date is outside the range the trading calendar covers."""


@lru_cache(maxsize=1)
def _nyse() -> xc.ExchangeCalendar:
    return xc.get_calendar("XNYS", start=CALENDAR_START.isoformat(), end=CALENDAR_END.isoformat())


def _check_range(d: date) -> None:
    if not CALENDAR_START <= d <= CALENDAR_END:
        raise OutsideCalendarError(f"{d} is outside {CALENDAR_START}..{CALENDAR_END}")


def _to_utc(ts: pd.Timestamp) -> datetime:
    return ts.to_pydatetime()  # exchange_calendars returns tz-aware UTC timestamps


def is_trading_day(d: date) -> bool:
    _check_range(d)
    return bool(_nyse().is_session(pd.Timestamp(d)))


def trading_days(first: date, last: date) -> tuple[date, ...]:
    """NYSE sessions from first to last, both inclusive."""
    _check_range(first)
    _check_range(last)
    first = max(first, _nyse().first_session.date())  # CALENDAR_START may be a holiday
    if last < first:
        return ()
    return tuple(ts.date() for ts in _nyse().sessions_in_range(first, last))


def session_open(d: date) -> datetime:
    """Market open of trading day d, tz-aware UTC."""
    _check_range(d)
    return _to_utc(_nyse().session_open(pd.Timestamp(d)))


def session_close(d: date) -> datetime:
    """Market close of trading day d (1:00 PM ET on early-close days), tz-aware UTC."""
    _check_range(d)
    return _to_utc(_nyse().session_close(pd.Timestamp(d)))


def previous_trading_day(d: date) -> date:
    """Last trading day strictly before d."""
    _check_range(d)
    ts = _nyse().date_to_session(pd.Timestamp(d - timedelta(days=1)), direction="previous")
    return ts.date()


def to_eastern(moment: datetime) -> datetime:
    return moment.astimezone(EASTERN)


def anchor_for(d: date) -> date:
    """The week anchor (a Tuesday) on or before d."""
    return d - timedelta(days=(d.weekday() - TUESDAY) % 7)


@dataclass(frozen=True)
class WeekSpan:
    anchor: date
    start_date: date
    end_date: date
    lock_at: datetime  # tz-aware UTC
    month_key: str
    trading_days: tuple[date, ...]

    @property
    def start_at(self) -> datetime:
        """Market open on start_date (UTC): the week's start price is this open."""
        return session_open(self.start_date)

    @property
    def end_at(self) -> datetime:
        """Market close on end_date (UTC): the week's end price is this close."""
        return session_close(self.end_date)


def week_for_anchor(anchor: date) -> WeekSpan:
    if anchor.weekday() != TUESDAY:
        raise ValueError(f"week anchor must be a Tuesday, got {anchor} ({anchor:%A})")
    days = trading_days(anchor, anchor + timedelta(days=6))
    if not days:
        # Would need a market closure of a full Tue..Mon; the plan has no rule for it.
        raise ValueError(f"no NYSE trading days in the week anchored on {anchor}")
    start, end = days[0], days[-1]
    return WeekSpan(
        anchor=anchor,
        start_date=start,
        end_date=end,
        lock_at=session_close(previous_trading_day(start)),
        month_key=f"{end:%Y-%m}",
        trading_days=days,
    )


def week_containing(d: date) -> WeekSpan:
    """The week whose Tue..Mon calendar span contains d (trading day or not)."""
    return week_for_anchor(anchor_for(d))


def next_week(week: WeekSpan) -> WeekSpan:
    return week_for_anchor(week.anchor + timedelta(days=7))


def previous_week(week: WeekSpan) -> WeekSpan:
    return week_for_anchor(week.anchor - timedelta(days=7))


def week_open_for_picks(at: datetime) -> WeekSpan:
    """The week taking picks at moment `at`: the first week whose lock is still ahead.

    A week takes picks from the previous week's lock (exclusive) up to its own lock (exclusive):
    at exactly lock_at the week is locked.
    """
    if at.tzinfo is None:
        raise ValueError("`at` must be timezone-aware")
    week = week_containing(to_eastern(at).date())
    while week.lock_at <= at:
        week = next_week(week)
    while previous_week(week).lock_at > at:
        week = previous_week(week)
    return week


def running_week(at: datetime) -> WeekSpan:
    """The latest week whose lock has passed at moment `at` (it may already have ended)."""
    return previous_week(week_open_for_picks(at))


def last_closed_session(at: datetime) -> date:
    """The latest trading day whose close has happened by moment `at` (at the close itself
    counts): the newest day a daily bar can exist for."""
    if at.tzinfo is None:
        raise ValueError("`at` must be timezone-aware")
    today = to_eastern(at).date()
    if is_trading_day(today) and at >= session_close(today):
        return today
    return previous_trading_day(today)


def is_market_open(at: datetime) -> bool:
    """True between a trading day's open and close (both inclusive)."""
    if at.tzinfo is None:
        raise ValueError("`at` must be timezone-aware")
    today = to_eastern(at).date()
    return is_trading_day(today) and session_open(today) <= at <= session_close(today)
