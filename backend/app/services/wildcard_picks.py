"""Making a Wildcard pick (context/WILDCARD_PLAN.md WC2): submit or change your stock and
wager, and check whether a stock fits this week's rule.

Rules: your own pick only; same window as regular picks (until the lock); the week's rule
must be drawn (409 `wildcard_not_drawn`); you need a regular pick first (409
`regular_pick_required`, WC-D17); a whole wager 0-5 (422 `invalid_wager`); an allowed stock
another player hasn't taken for the Wildcard (409 `ticker_taken`; a regular pick's stock is
fine, WC-D6); and it must fit the rule (422 `wildcard_rule_not_met`).

Sector and market-cap rules are checked with the company's Finnhub profile, through
Research's cache, when the pick is submitted. What Finnhub said is saved with the pick, so
an accepted pick never flips later (WC-D9). Finnhub unavailable or not set up: 503
`wildcard_check_unavailable`; no profile: 422 `wildcard_unverifiable`. Changing only the
wager keeps the saved check and calls nobody.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Participant, Week, WildcardPick
from app.domain import wildcard as wc
from app.domain.wildcard_points import MAX_WAGER, MIN_WAGER
from app.services.errors import (
    ConflictError,
    InvalidInputError,
    NotAllowedError,
    NotFoundError,
    UnavailableError,
)
from app.services.research import CompanyFacts, Research
from app.services.tickers import TickerCheck, check_ticker
from app.services.weeks import check_accepting_picks, current_week, get_week
from app.services.wildcard import Seen, as_rule


def _money(dollars: Decimal) -> str:
    for size, word in ((Decimal(10**12), "trillion"), (Decimal(10**9), "billion")):
        if dollars >= size:
            return f"${dollars / size:.2f} {word}"
    return f"${dollars / Decimal(10**6):.0f} million"


def _not_met(rule: wc.Rule, ticker: str, seen: Seen | None) -> str:
    """Why the stock doesn't fit, with what was seen."""
    if rule.kind == wc.TICKER_STARTS:
        return f"{ticker} doesn't start with {rule.params['letter']}."
    if rule.kind == wc.TICKER_LENGTH:
        letters = wc.ticker_letters(ticker)
        return f"{ticker} has {len(letters)} letters, not {rule.params['length']}."
    assert seen is not None
    if rule.kind == wc.SECTOR:
        industry = seen.industry or "no industry"
        return f"Finnhub lists {ticker} as {industry}: not in {rule.label.lower()}."
    if seen.market_cap is None:
        return f"Finnhub has no market cap for {ticker}."
    return f"{ticker} is worth {_money(seen.market_cap)}: not {rule.label.lower()}."


def _facts(research: Research | None, ticker: str) -> Seen:
    """Finnhub's industry and market cap for the stock. Raises UnavailableError or
    InvalidInputError (`wildcard_unverifiable`)."""
    if research is None or research.client is None:
        raise UnavailableError(
            "wildcard_check_unavailable",
            "This week's rule needs Finnhub to check a stock, and it isn't set up.",
        )
    try:
        facts: CompanyFacts | None = research.company(ticker)
    except UnavailableError:
        raise UnavailableError(
            "wildcard_check_unavailable",
            "Finnhub didn't answer, so the stock can't be checked. Try again in a minute.",
        ) from None
    if facts is None:
        raise InvalidInputError(
            "wildcard_unverifiable",
            f"Finnhub has no company profile for {ticker}, so it can't be checked. "
            "Pick another stock.",
        )
    cap = None if facts.market_cap is None else facts.market_cap.quantize(Decimal(1))  # dollars
    return Seen(facts.industry, cap, facts.freshness.as_of)


@dataclass(frozen=True)
class Fit:
    ticker: str
    security_id: int
    rule: wc.Rule
    fits: bool
    seen: Seen | None  # None for a ticker rule
    reason: str | None  # why it doesn't fit


def _allowed(session: Session, raw_ticker: str) -> TickerCheck:
    check = check_ticker(session, raw_ticker)
    if not check.allowed:
        if check.reason == "invalid_ticker":
            raise InvalidInputError("invalid_ticker", f"{raw_ticker!r} isn't a ticker symbol.")
        raise InvalidInputError(
            "ticker_not_allowed",
            f"{check.ticker} isn't an allowed pick: only US common stocks on NYSE, NASDAQ "
            "or NYSE MKT.",
        )
    assert check.security_id is not None
    return check


def _rule(session: Session, week: Week) -> wc.Rule:
    row = repo.get_wildcard_rule(session, week.id)
    if row is None:
        raise ConflictError(
            "wildcard_not_drawn", "This week's Wildcard rule hasn't been drawn yet. Try soon."
        )
    return as_rule(row)


def fit(session: Session, research: Research | None, week: Week, raw_ticker: str) -> Fit:
    """Does the stock fit the week's rule. Calls Finnhub (cached) for sector and market-cap
    rules only."""
    rule = _rule(session, week)
    check = _allowed(session, raw_ticker)
    seen = _facts(research, check.ticker) if wc.needs_profile(rule) else None
    profile = wc.Profile(seen.industry, seen.market_cap) if seen else None
    ok = wc.fits(rule, check.ticker, profile)
    return Fit(
        check.ticker,
        check.security_id,  # type: ignore[arg-type]
        rule,
        ok,
        seen,
        None if ok else _not_met(rule, check.ticker, seen),
    )


@dataclass(frozen=True)
class CheckView:
    week: Week
    fit: Fit
    taken_by: Participant | None  # already someone else's Wildcard this week


def check_current(
    session: Session, research: Research | None, raw_ticker: str, now: datetime
) -> CheckView:
    """GET /wildcard/check: for the picker, against the week taking picks now."""
    week = current_week(session, now)
    f = fit(session, research, week, raw_ticker)
    holder = _holder(session, week, f.security_id)
    return CheckView(
        week, f, session.get_one(Participant, holder.participant_id) if holder else None
    )


def _holder(session: Session, week: Week, security_id: int) -> WildcardPick | None:
    return next(
        (p for p in repo.list_wildcard_picks(session, [week.id]) if p.security_id == security_id),
        None,
    )


def _ticker_taken(session: Session, holder: WildcardPick, ticker: str) -> ConflictError:
    name = session.get_one(Participant, holder.participant_id).display_name
    return ConflictError(
        "ticker_taken", f"{ticker} is already {name}'s Wildcard this week. Pick another stock."
    )


def submit_wildcard(
    session: Session,
    research: Research | None,
    *,
    week_id: int,
    participant_id: int,
    player: Participant,
    raw_ticker: str,
    wager: int,
    now: datetime,
) -> WildcardPick:
    """Create or change `player`'s Wildcard pick. Flushes; the caller commits."""
    week = get_week(session, week_id)
    participant = session.get(Participant, participant_id)
    if participant is None or not participant.active:
        raise NotFoundError("unknown_participant", f"There is no player {participant_id}.")
    if participant.id != player.id:
        raise NotAllowedError("not_your_pick", "You can only submit your own Wildcard.")
    check_accepting_picks(week, now)
    _rule(session, week)
    if repo.get_pick(session, week.id, player.id) is None:
        raise ConflictError("regular_pick_required", "Make your regular pick for the week first.")
    if isinstance(wager, bool) or not MIN_WAGER <= wager <= MAX_WAGER:
        raise InvalidInputError(
            "invalid_wager", f"Wager a whole number of points from {MIN_WAGER} to {MAX_WAGER}."
        )

    allowed = _allowed(session, raw_ticker)
    holder = _holder(session, week, allowed.security_id)  # type: ignore[arg-type]
    if holder is not None and holder.participant_id != player.id:
        raise _ticker_taken(session, holder, allowed.ticker)

    mine = repo.get_wildcard_pick(session, week.id, player.id)
    if mine is not None and mine.security_id == allowed.security_id:
        check_json = mine.check  # same stock, new wager: keep what was checked
    else:
        f = fit(session, research, week, allowed.ticker)
        if not f.fits:
            raise InvalidInputError("wildcard_rule_not_met", f.reason or "Doesn't fit the rule.")
        check_json = f.seen.as_json() if f.seen else None

    try:
        with session.begin_nested():
            return repo.save_wildcard_pick(
                session,
                week_id=week.id,
                participant_id=player.id,
                security_id=allowed.security_id,  # type: ignore[arg-type]
                wager=wager,
                check=check_json,
                at=now,
            )
    except IntegrityError:
        holder = _holder(session, week, allowed.security_id)  # type: ignore[arg-type]
        if holder is not None and holder.participant_id != player.id:
            raise _ticker_taken(session, holder, allowed.ticker) from None
        raise ConflictError(
            "pick_conflict", "Your Wildcard changed at the same time; try again."
        ) from None
