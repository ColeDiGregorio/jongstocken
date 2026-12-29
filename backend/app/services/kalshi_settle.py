"""The `settle_kalshi` job (context/KALSHI_PLAN.md K2, KX-D7, KX-D8): results from Kalshi's
public market data, and each uploaded bet's on-time check against the game's start on
Kalshi.

Hourly at :20 and when the worker starts. Each part runs on its own: a failure in one never
undoes the other, and neither can stop the game's jobs: they are separate jobs, and every
request has a 10-second timeout. Rerunning changes nothing: a result, once saved, is never
rewritten, and neither is a bet's start time.

Failures: one market or game whose request fails (an error status, a body of the wrong
shape) is skipped and the rest carry on. The run ends when Kalshi itself looks down: no
answer, a timeout or a 429. ERRORS_IN_A_ROW failures one after another end only the part they
happen in, so failing markets can't stop the on-time check. Both parts go newest first, so
old markets or games that never answer can't hold up new ones. Whatever was saved stays saved.

Results: every market of a bet whose tipoff has passed and that has no result yet. Uploaded
bets are asked about for RESULTS_LOOK_BACK after tipoff; imported bets (KX-D14) however old
they are. A result is saved only once the market is `finalized`.

On-time check: each uploaded bet without a start time, however long ago (a long outage
loses nothing). Its game is the ticker's date and teams (KX-D15): KXNBAGAME- plus the
ticker's event part, for props too, never the `game` the trader sent. Its `start_date` on
Kalshi's `basketball_game` milestone is saved an hour after that start, so a game moved
before it was played is checked against its new time. No single matching game, a start
that isn't on the ticker's Eastern date, or a postponed or cancelled game leaves the bet
"Unchecked", shown but out of the record.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import KalshiMarket, KalshiPick
from app.domain.calendar import EASTERN
from app.providers.kalshi import (
    GAME_SERIES,
    KalshiClient,
    KalshiRequestError,
    KalshiUnavailableError,
    settlement,
)
from app.services.kalshi import event_key

log = logging.getLogger(__name__)

# Uploaded bets' markets are asked about for this long after tipoff; a market unsettled a
# month after its game is left as it is. Imported bets have no limit.
RESULTS_LOOK_BACK = timedelta(days=30)
# A game's start is trusted this long after it, so a late change is seen first.
CHECK_AFTER = timedelta(hours=1)
# This many failed requests one after another end that part of the run: Kalshi may be down.
ERRORS_IN_A_ROW = 3


@dataclass
class SettleRun:
    settled: list[str] = field(default_factory=list)  # markets saved this run
    waiting: int = 0  # markets asked about and not finalized yet
    skipped: int = 0  # requests that failed on their own
    checked: int = 0  # bets whose start time was saved
    unchecked: int = 0  # bets still without one
    kalshi_down: bool = False

    def __str__(self) -> str:
        parts = [f"{len(self.settled)} market(s) settled", f"{self.waiting} waiting"]
        parts += [f"{self.checked} bet(s) checked", f"{self.unchecked} unchecked"]
        if self.skipped:
            parts.append(f"{self.skipped} request(s) failed and skipped")
        if self.kalshi_down:
            parts.append("Kalshi unreachable, the rest wait")
        return ", ".join(parts)


class _ErrorStreakError(Exception):
    """ERRORS_IN_A_ROW requests failed: this part of the run stops, the other still runs."""


class _Errors:
    """Counts one part's failures one after another."""

    def __init__(self, run: SettleRun):
        self.run = run
        self.in_a_row = 0

    def ok(self) -> None:
        self.in_a_row = 0

    def failed(self, what: str, exc: KalshiRequestError) -> None:
        log.warning("settle_kalshi: %s skipped: %s", what, exc)
        self.run.skipped += 1
        self.in_a_row += 1
        if self.in_a_row >= ERRORS_IN_A_ROW:
            raise _ErrorStreakError(f"{self.in_a_row} Kalshi errors in a row")


def settle_kalshi(
    session: Session, now: datetime, kalshi: KalshiClient | None = None
) -> SettleRun | None:
    """None when there's nothing to ask about. Tests pass their own client."""
    markets = repo.kalshi_markets_to_settle(session, now - RESULTS_LOOK_BACK, now)
    picks = repo.kalshi_picks_to_check(session, now)
    if not markets and not picks:
        return None
    run = SettleRun()
    client = kalshi or KalshiClient()
    parts = (
        lambda: _settle(session, client, markets, now, run, _Errors(run)),
        lambda: _check(client, picks, now, run, _Errors(run)),
    )
    for part in parts:
        try:
            part()
        except (KalshiUnavailableError, _ErrorStreakError) as exc:
            log.warning("settle_kalshi: %s", exc)
            run.kalshi_down = True
            if isinstance(exc, KalshiUnavailableError):
                break
    run.unchecked = sum(p.nba_start is None for p in picks)
    session.flush()
    return run


def _settle(
    session: Session,
    client: KalshiClient,
    markets: Sequence[str],
    now: datetime,
    run: SettleRun,
    errors: _Errors,
) -> None:
    for ticker in markets:
        try:
            market = client.market(ticker)
        except KalshiRequestError as exc:
            errors.failed(ticker, exc)
            continue
        errors.ok()
        found = settlement(market) if market is not None else None
        if found is None:
            run.waiting += 1
            continue
        row = session.get(KalshiMarket, ticker) or KalshiMarket(market=ticker)
        if row.result is not None:  # saved meanwhile; a result is never rewritten
            continue
        row.result = found.result
        row.settled_value = found.value
        row.settled_at = found.settled_at or now
        session.add(row)
        run.settled.append(ticker)


def _check(
    client: KalshiClient,
    picks: Sequence[KalshiPick],
    now: datetime,
    run: SettleRun,
    errors: _Errors,
) -> None:
    """One request per game, for all its bets."""
    by_game: dict[str, list[KalshiPick]] = {}
    for p in picks:
        by_game.setdefault(f"{GAME_SERIES}-{event_key(p.market)}", []).append(p)
    for event, bets in by_game.items():
        day = bets[0].starts_at.astimezone(EASTERN).date()  # tied to the ticker (KX-D15)
        try:
            game = client.game_start(event, day)
        except KalshiRequestError as exc:
            errors.failed(event, exc)
            continue
        errors.ok()
        if game is None or game.postponed or now < game.starts_at + CHECK_AFTER:
            if game is not None and game.postponed:
                log.info("settle_kalshi: %s is postponed; its bets stay unchecked", event)
            continue
        for p in bets:
            p.nba_start = game.starts_at
            run.checked += 1
