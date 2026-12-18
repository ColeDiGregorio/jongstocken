"""The week in play right now, with each pick's return so far (display only).

Returns here are provisional: the latest stored close (split-adjusted, through
domain.scoring.pick_return), moved by the latest live quote when one is newer. Official
results still come only from finalize_week and week_results.

The Wheel's stock (context/WHEEL_PLAN.md) gets the same return so far, beside the picks.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import LiveQuote, Participant, Security, Week
from app.domain.calendar import running_week, session_close, to_eastern, trading_days
from app.domain.scoring import StoppedBeforeWeekError, pick_return, round_return
from app.services.prices import current_security, last_trade_date, stored_bars
from app.services.wheel_board import WheelWeekView, wheel_week


@dataclass(frozen=True)
class LiveRow:
    participant: Participant | None  # None for the Wheel
    ticker: str  # today's ticker (after any renames)
    start_price: Decimal | None  # the week's first open; None until stored (after 6 PM ET)
    latest_price: Decimal | None
    return_pct: Decimal | None  # so far; None until the start price is stored
    as_of: datetime | None
    source: str | None  # "live" (intraday quote) or "close" (stored daily close)


@dataclass(frozen=True)
class RunningWeek:
    week: Week
    started: bool
    ended: bool  # past the last day's close (results come once finalize_week runs)
    rows: list[LiveRow]  # best return so far first; rows without one last
    missing: list[Participant]
    wheel: WheelWeekView
    wheel_row: LiveRow | None  # the Wheel's return so far, once it has spun


def week_in_play(session: Session, now: datetime) -> Week | None:
    """The locked week that has started (the latest one, so a week that just ended stays
    until it's final); else the week whose lock passed most recently."""
    today = to_eastern(now).date()
    started = [w for w in repo.list_weeks_by_status(session, "locked") if w.start_date <= today]
    if started:
        return max(started, key=lambda w: w.start_date)
    return repo.get_week_by_start(session, running_week(now).start_date)


def live_row(
    session: Session,
    week: Week,
    pick_participant: Participant | None,
    security: Security,
    now: datetime,
) -> LiveRow:
    current = current_security(session, security)
    today = to_eastern(now).date()
    days = trading_days(week.start_date, min(week.end_date, today))
    bars = stored_bars(session, security, week.start_date, week.end_date) if days else {}
    stored: list = []
    for d in days:  # the stored stretch from the first day, no gaps
        if d not in bars:
            break
        stored.append(d)
    blank = LiveRow(pick_participant, current.ticker, None, None, None, None, None)
    quote = session.get(LiveQuote, current.id)
    stopped = last_trade_date(session, security)
    if not stored:
        if quote is not None and week.start_date <= to_eastern(quote.as_of).date():
            return LiveRow(
                pick_participant, current.ticker, None, quote.price, None, quote.as_of, "live"
            )
        return blank
    try:
        pr = pick_return(bars, stored, stopped)
    except StoppedBeforeWeekError:
        return blank
    row = LiveRow(
        participant=pick_participant,
        ticker=current.ticker,
        start_price=pr.start_price,
        latest_price=pr.end_price,
        return_pct=pr.return_pct,
        as_of=session_close(pr.end_date),
        source="close",
    )
    if (
        quote is not None
        and stopped is None
        and pr.end_date < to_eastern(quote.as_of).date() <= week.end_date
    ):
        moved = (1 + pr.return_pct) * quote.price / pr.end_price - 1
        row = LiveRow(
            pick_participant,
            current.ticker,
            pr.start_price,
            quote.price,
            round_return(moved),
            quote.as_of,
            "live",
        )
    return row


def running(session: Session, now: datetime) -> RunningWeek | None:
    week = week_in_play(session, now)
    if week is None:
        return None
    today = to_eastern(now).date()
    rows = []
    picked = set()
    for pick in repo.list_picks(session, week.id):
        participant = session.get_one(Participant, pick.participant_id)
        picked.add(participant.id)
        rows.append(
            live_row(session, week, participant, session.get_one(Security, pick.security_id), now)
        )
    rows.sort(key=lambda r: (r.return_pct is None, -(r.return_pct or 0), r.participant.id))  # type: ignore[union-attr]
    missing = [p for p in repo.list_participants(session) if p.id not in picked]
    spun = repo.get_wheel_pick(session, week.id)
    wheel_row = (
        live_row(session, week, None, session.get_one(Security, spun.security_id), now)
        if spun is not None
        else None
    )
    return RunningWeek(
        week=week,
        started=week.start_date <= today,
        ended=now >= session_close(week.end_date),
        rows=rows,
        missing=missing,
        wheel=wheel_week(session, week),
        wheel_row=wheel_row,
    )
