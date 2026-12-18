"""The Wildcard: an optional side game beside the weekly pick (context/WILDCARD_PLAN.md,
approved by Cole 2026-12-18). The game's lock, finalize, scoring, standings and portfolios
never read the Wildcard's tables and never wait for it.

- draw_wildcard (job, hourly at :05 and on worker start): the week taking picks gets its
  restriction, never the same kind as the week before (WC-D12). Without a Finnhub key only
  ticker rules are drawn (WC-D15). No provider calls.
- reroll (cli.py wildcard reroll WEEK_ID): a new rule while the week is open and has no
  Wildcard picks.
- score_wildcard (job, hourly at :15): once the game's week is final, each entered pick's
  return from stored prices, with the same formula as a pick (fetching a missing price
  first). A missing price only delays the Wildcard (WC-D14).
- rescore_all (cli.py recompute): rebuilds every Wildcard return from stored prices.
- week_points: one week's places and points, computed on request (never stored).

Who is entered (WC-D4, WC-D13, WC-D17, WC-D18): a player with a Wildcard pick whose regular
pick didn't count as missed (so a void week has no entrants), and whose Wildcard stock
didn't stop trading before the week started. Not entered = 0 points, wager untouched.
"""

import secrets
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from random import Random

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import repositories as repo
from app.db.models import Security, Week, WildcardPick, WildcardRule
from app.domain import wildcard as wc
from app.domain.calendar import to_eastern, trading_days
from app.domain.scoring import MissingPriceError, StoppedBeforeWeekError, pick_return
from app.domain.wildcard_points import places, wildcard_points
from app.providers.base import PriceProvider, ProviderError
from app.services.errors import ConflictError, NotFoundError
from app.services.prices import fill_prices, last_trade_date, stored_bars

# The OS's randomness: unseeded, so nobody can predict a draw. Tests replace it.
RNG: Random = secrets.SystemRandom()


def finnhub_configured() -> bool:
    """Sector and market-cap rules need Finnhub to check a pick (WC-D9, WC-D15)."""
    return bool(get_settings().finnhub_api_key.get_secret_value().strip())


@dataclass(frozen=True)
class Seen:
    """What a stock was checked against: its ticker letters, or Finnhub's facts."""

    industry: str | None = None
    market_cap: Decimal | None = None
    as_of: datetime | None = None  # when Finnhub was asked (ET)

    def as_json(self) -> dict:
        return {
            "industry": self.industry,
            "market_cap": None if self.market_cap is None else str(self.market_cap),
            "as_of": None if self.as_of is None else self.as_of.isoformat(),
        }

    @classmethod
    def from_json(cls, body: dict | None) -> "Seen | None":
        if body is None:
            return None
        cap, at = body.get("market_cap"), body.get("as_of")
        return cls(
            industry=body.get("industry"),
            market_cap=None if cap is None else Decimal(cap),
            as_of=None if at is None else to_eastern(datetime.fromisoformat(at)),
        )


def as_rule(row: WildcardRule) -> wc.Rule:
    return wc.Rule(row.kind, dict(row.params), row.label)


# --- the draw -------------------------------------------------------------------------------


def _week_before(session: Session, week: Week) -> Week | None:
    return session.scalar(
        select(Week).where(Week.start_date < week.start_date).order_by(Week.start_date.desc())
    )


def _last_kind(session: Session, week: Week) -> str | None:
    before = _week_before(session, week)
    row = repo.get_wildcard_rule(session, before.id) if before is not None else None
    return row.kind if row is not None else None


def _candidates(session: Session, finnhub: bool) -> list[wc.Rule]:
    starts, lengths = wc.count_tickers(repo.active_tickers(session))
    return wc.candidate_rules(starts, lengths, finnhub)


def _taking_picks(week: Week, now: datetime) -> bool:
    return week.status == "open" and now < week.lock_at


def draw_week(
    session: Session,
    week: Week,
    now: datetime,
    *,
    finnhub: bool,
    rng: Random,
    exclude: wc.Rule | None = None,
) -> WildcardRule:
    """Draw and save the week's rule. Raises wc.NoRuleError (nothing saved)."""
    rule = wc.draw(_candidates(session, finnhub), _last_kind(session, week), rng, exclude)
    return repo.save_wildcard_rule(
        session, week_id=week.id, kind=rule.kind, params=dict(rule.params), label=rule.label, at=now
    )


@dataclass
class DrawResult:
    drawn: list[tuple[int, str]] = field(default_factory=list)  # (week id, label)
    not_drawn: list[tuple[int, str]] = field(default_factory=list)  # (week id, reason)

    def __str__(self) -> str:
        parts = [f"week {w}: the Wildcard is “{label}”" for w, label in self.drawn]
        parts += [f"week {w} not drawn ({why}); will retry" for w, why in self.not_drawn]
        return "; ".join(parts)


def draw_due_weeks(
    session: Session, now: datetime, *, finnhub: bool, rng: Random | None = None
) -> DrawResult | None:
    """The draw_wildcard job: every week taking picks without a rule gets one. None when
    there is nothing to draw. Idempotent: a week is drawn at most once (re-rolls are by
    hand)."""
    due = [
        w
        for w in repo.list_weeks_by_status(session, "open")
        if _taking_picks(w, now) and repo.get_wildcard_rule(session, w.id) is None
    ]
    if not due:
        return None
    result = DrawResult()
    for week in due:
        try:
            row = draw_week(session, week, now, finnhub=finnhub, rng=rng or RNG)
        except wc.NoRuleError as exc:
            result.not_drawn.append((week.id, str(exc)))
            continue
        result.drawn.append((week.id, row.label))
    return result


def reroll(
    session: Session,
    week_id: int,
    now: datetime,
    *,
    finnhub: bool,
    rng: Random | None = None,
) -> WildcardRule:
    """cli.py wildcard reroll WEEK_ID: a new rule (never the current one, never last
    week's kind) while the week takes picks and nobody has a Wildcard pick yet (WC-D12)."""
    week = repo.get_week(session, week_id)
    if week is None:
        raise NotFoundError("unknown_week", f"No week {week_id}.")
    if not _taking_picks(week, now):
        raise ConflictError("pick_locked", "A rule can be re-rolled only before the lock.")
    if repo.list_wildcard_picks(session, [week.id]):
        raise ConflictError(
            "wildcard_has_picks", "Someone already made a Wildcard pick; the rule stays."
        )
    current = repo.get_wildcard_rule(session, week.id)
    try:
        return draw_week(
            session,
            week,
            now,
            finnhub=finnhub,
            rng=rng or RNG,
            exclude=as_rule(current) if current is not None else None,
        )
    except wc.NoRuleError as exc:
        raise ConflictError("no_rule", str(exc)) from None


# --- who is entered -------------------------------------------------------------------------


def _stopped_before(session: Session, week: Week, pick: WildcardPick) -> bool:
    end = last_trade_date(session, session.get_one(Security, pick.security_id))
    return end is not None and end < week.start_date


@dataclass(frozen=True)
class Entry:
    pick: WildcardPick
    entered: bool
    why_not: str | None  # missed_regular_pick, stopped_before_week, week_not_final


def entries(session: Session, week: Week) -> list[Entry]:
    """Every Wildcard pick of the week and whether it is entered. Only a final week has
    entrants: a void week has no regular picks, so nobody is entered (WC-D18)."""
    played = {
        r.participant_id
        for r in repo.list_week_results(session, week.id)
        if week.status == "final" and not r.missed
    }
    out = []
    for pick in repo.list_wildcard_picks(session, [week.id]):
        if week.status not in ("final", "void"):
            out.append(Entry(pick, False, "week_not_final"))
        elif pick.participant_id not in played:
            out.append(Entry(pick, False, "missed_regular_pick"))
        elif _stopped_before(session, week, pick):
            out.append(Entry(pick, False, "stopped_before_week"))
        else:
            out.append(Entry(pick, True, None))
    return out


# --- scoring --------------------------------------------------------------------------------


def _score(session: Session, week: Week, pick: WildcardPick) -> None:
    """Set the pick's prices and return from stored bars. Raises MissingPriceError."""
    security = session.get_one(Security, pick.security_id)
    bars = stored_bars(session, security, week.start_date, week.end_date)
    days = trading_days(week.start_date, week.end_date)
    try:
        r = pick_return(bars, days, last_trade_date(session, security))
    except StoppedBeforeWeekError:  # not entered (WC-D13); entries() already leaves it out
        _clear(pick)
        return
    pick.start_price, pick.end_price, pick.return_pct = r.start_price, r.end_price, r.return_pct


def _clear(pick: WildcardPick) -> None:
    pick.start_price = pick.end_price = pick.return_pct = None


@dataclass
class ScoreResult:
    scored: list[tuple[int, str, str]] = field(default_factory=list)  # (week, ticker, return)
    not_ready: list[tuple[int, str]] = field(default_factory=list)  # (week id, reason)

    def __str__(self) -> str:
        parts = [f"week {w}: Wildcard {t} returned {r}" for w, t, r in self.scored]
        parts += [f"week {w} not ready ({why}); will retry" for w, why in self.not_ready]
        return "; ".join(parts) or "nothing to score"


def score_due_weeks(
    session: Session, provider: PriceProvider | None, now: datetime
) -> ScoreResult | None:
    """The score_wildcard job: each entered Wildcard pick of a final week without a return
    yet, fetching any missing price first. None when there is nothing to do. Idempotent:
    a scored pick is left alone (rescore_all rebuilds)."""
    todo = [
        (week, e.pick)
        for week in repo.list_weeks_by_status(session, "final")
        for e in entries(session, week)
        if e.entered and e.pick.return_pct is None
    ]
    if not todo:
        return None
    result = ScoreResult()
    for week, pick in todo:
        security = session.get_one(Security, pick.security_id)
        if provider is not None:
            try:
                fill_prices(session, provider, security, week.start_date, week.end_date)
            except ProviderError as exc:
                why = f"price fetch failed for {security.ticker}: {exc}"
                result.not_ready.append((week.id, why))
                continue
        try:
            _score(session, week, pick)
        except MissingPriceError as exc:
            result.not_ready.append((week.id, f"no price for {security.ticker} on {exc.day}"))
            continue
        session.flush()
        result.scored.append((week.id, security.ticker, f"{pick.return_pct:f}"))
    return result


@dataclass(frozen=True)
class RescoreResult:
    picks: int
    changed: list[int]  # week ids
    not_ready: list[tuple[int, str]]

    def __str__(self) -> str:
        out = f"the Wildcard: rebuilt {self.picks} pick(s); changed weeks: {self.changed or 'none'}"
        if self.not_ready:
            out += "; missing prices: " + "; ".join(f"week {w}: {why}" for w, why in self.not_ready)
        return out


def rescore_all(session: Session) -> RescoreResult:
    """Rebuild every Wildcard return of final and void weeks from stored prices only. A pick
    that is no longer entered (e.g. its player's regular pick now counts as missed) is
    cleared."""
    changed: set[int] = set()
    not_ready: list[tuple[int, str]] = []
    done = 0
    for week in repo.list_weeks_by_status(session, "final", "void"):
        for e in entries(session, week):
            before = (e.pick.start_price, e.pick.end_price, e.pick.return_pct)
            if not e.entered:
                _clear(e.pick)
            else:
                try:
                    _score(session, week, e.pick)
                except MissingPriceError as exc:
                    not_ready.append((week.id, f"no price on {exc.day}"))
                    continue
            session.flush()
            done += 1
            if (e.pick.start_price, e.pick.end_price, e.pick.return_pct) != before:
                changed.add(week.id)
    return RescoreResult(done, sorted(changed), not_ready)


# --- points (computed on request) ------------------------------------------------------------


@dataclass(frozen=True)
class PickPoints:
    participant_id: int
    security_id: int
    wager: int
    entered: bool
    why_not: str | None
    return_pct: Decimal | None
    place: int | None  # among entrants
    points: int | None  # None until the week is scored


@dataclass(frozen=True)
class WeekPoints:
    week_id: int
    status: str  # waiting (week not final), scoring (a return missing), scored
    picks: list[PickPoints]


def week_points(session: Session, week: Week) -> WeekPoints:
    """One week's Wildcard places and points. Points appear only once every entrant has a
    return; a pick that isn't entered scores 0."""
    es = entries(session, week)
    entered = [e.pick for e in es if e.entered]
    if week.status not in ("final", "void"):
        status = "waiting"
    elif any(p.return_pct is None for p in entered):
        status = "scoring"
    else:
        status = "scored"
    returns = {p.participant_id: p.return_pct for p in entered if p.return_pct is not None}
    place = places(returns) if status == "scored" else {}
    points = (
        wildcard_points(returns, {p.participant_id: p.wager for p in entered})
        if status == "scored"
        else {}
    )
    return WeekPoints(
        week.id,
        status,
        [
            PickPoints(
                participant_id=e.pick.participant_id,
                security_id=e.pick.security_id,
                wager=e.pick.wager,
                entered=e.entered,
                why_not=e.why_not,
                return_pct=e.pick.return_pct,
                place=place.get(e.pick.participant_id),
                points=(points.get(e.pick.participant_id, 0) if status == "scored" else None),
            )
            for e in es
        ],
    )
