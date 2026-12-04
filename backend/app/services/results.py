"""Turning stored prices into week_results: finalize (job) and recompute (cli.py).

Scoring itself is pure (domain/scoring.py). This file loads a week's picks and stored bars,
calls it, and writes the rows. A needed day without a stored price means "not ready":
the week stays locked and finalize tries again next hour.

A pick whose stock stopped trading before the week started (its picker didn't pick again
before the lock) counts as a missed pick (decided by Cole 2026-12-03, phase 7).
"""

from dataclasses import dataclass, field
from datetime import date, datetime, time

from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Security, Week
from app.domain.calendar import EASTERN, trading_days
from app.domain.scoring import (
    MissingPriceError,
    PickReturn,
    StoppedBeforeWeekError,
    WeekScoring,
    pick_return,
    score_week,
)
from app.providers.base import PriceProvider, ProviderError
from app.services.prices import fill_prices, last_trade_date, stored_bars

FINALIZE_AT = time(19, 0)  # ET, on the week's last trading day


def finalize_after(week: Week) -> datetime:
    """The earliest moment finalize tries a week: 7:00 PM ET on its last trading day."""
    return datetime.combine(week.end_date, FINALIZE_AT, tzinfo=EASTERN)


class NotReadyError(Exception):
    """A price the week needs isn't stored yet."""

    def __init__(self, ticker: str, day: date):
        super().__init__(f"no price for {ticker} on {day}")
        self.ticker = ticker
        self.day = day


def score_stored_week(session: Session, week: Week) -> WeekScoring:
    """Score a week from stored prices only. Raises NotReadyError."""
    days = trading_days(week.start_date, week.end_date)
    picks: dict[int, PickReturn] = {}
    for pick in repo.list_picks(session, week.id):
        security = session.get_one(Security, pick.security_id)
        bars = stored_bars(session, security, week.start_date, week.end_date)
        try:
            picks[pick.participant_id] = pick_return(bars, days, last_trade_date(session, security))
        except StoppedBeforeWeekError:
            continue  # counts as missed
        except MissingPriceError as exc:
            raise NotReadyError(security.ticker, exc.day) from None
    expected = [p.id for p in repo.list_participants(session)]
    return score_week(expected, picks)


def _rows(scoring: WeekScoring) -> list[repo.WeekResultRow]:
    return [
        repo.WeekResultRow(
            participant_id=s.participant_id,
            missed=s.missed,
            effective_return_pct=s.effective_return_pct,
            is_winner=s.is_winner,
            start_price=s.pick.start_price if s.pick else None,
            end_price=s.pick.end_price if s.pick else None,
            return_pct=s.pick.return_pct if s.pick else None,
        )
        for s in scoring.scores
    ]


def _write(session: Session, week: Week, scoring: WeekScoring) -> None:
    repo.replace_week_results(session, week.id, _rows(scoring))
    week.status = "void" if scoring.void else "final"
    session.flush()


@dataclass(frozen=True)
class FinalizeResult:
    finalized: list[tuple[int, str]] = field(default_factory=list)  # (week id, final|void)
    not_ready: list[tuple[int, str]] = field(default_factory=list)  # (week id, reason)

    def __str__(self) -> str:
        if not self.finalized and not self.not_ready:
            return "no week due"
        parts = [f"week {w} → {status}" for w, status in self.finalized]
        parts += [f"week {w} not ready ({why}); will retry" for w, why in self.not_ready]
        return "; ".join(parts)


def finalize_due_weeks(
    session: Session, provider: PriceProvider | None, now: datetime
) -> FinalizeResult:
    """Finalize every locked week whose last day is done (from 7:00 PM ET on), oldest first.
    With a provider, any missing price the week needs is fetched first. Idempotent: a final
    week is never touched again here (cli.py recompute rebuilds results)."""
    result = FinalizeResult()
    for week in repo.list_weeks_by_status(session, "locked"):
        if now < finalize_after(week):
            continue
        if provider is not None:
            try:
                for pick in repo.list_picks(session, week.id):
                    security = session.get_one(Security, pick.security_id)
                    fill_prices(session, provider, security, week.start_date, week.end_date)
            except ProviderError as exc:
                result.not_ready.append((week.id, f"price fetch failed: {exc}"))
                continue
        try:
            scoring = score_stored_week(session, week)
        except NotReadyError as exc:
            result.not_ready.append((week.id, str(exc)))
            continue
        _write(session, week, scoring)
        result.finalized.append((week.id, week.status))
    return result


@dataclass(frozen=True)
class RecomputeResult:
    weeks: int  # weeks rebuilt
    changed: list[int]  # week ids whose results or status changed
    not_ready: list[tuple[int, str]]

    def __str__(self) -> str:
        out = f"rebuilt {self.weeks} week(s); changed: {self.changed or 'none'}"
        if self.not_ready:
            out += "; missing prices: " + "; ".join(f"week {w}: {why}" for w, why in self.not_ready)
        return out


def _snapshot(session: Session, week: Week) -> tuple:
    rows = repo.list_week_results(session, week.id)
    return (
        week.status,
        tuple(
            (
                r.participant_id,
                r.start_price,
                r.end_price,
                r.return_pct,
                r.missed,
                r.effective_return_pct,
                r.is_winner,
            )
            for r in rows
        ),
    )


def recompute_all(session: Session) -> RecomputeResult:
    """Rebuild every final or void week's results from stored prices (no fetching).
    A week missing a price is left as it was and reported."""
    weeks = repo.list_weeks_by_status(session, "final", "void")
    changed, not_ready = [], []
    for week in weeks:
        before = _snapshot(session, week)
        try:
            scoring = score_stored_week(session, week)
        except NotReadyError as exc:
            not_ready.append((week.id, str(exc)))
            continue
        _write(session, week, scoring)
        session.expire_all()
        if _snapshot(session, week) != before:
            changed.append(week.id)
    return RecomputeResult(len(weeks) - len(not_ready), changed, not_ready)
