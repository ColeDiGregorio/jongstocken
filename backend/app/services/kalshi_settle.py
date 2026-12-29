"""The `settle_kalshi` job (context/KALSHI_PLAN.md K2, KX-D7, KX-D8): results from Kalshi's
public market data, and each uploaded bet's on-time check against the NBA's schedule.

Hourly at :20 and when the worker starts. Each part runs on its own: if Kalshi is down, the
schedule check still runs, and the other way round. Neither can stop the game's jobs: they
are separate jobs, and every request has a 10-second timeout. Rerunning changes nothing: a
result, once saved, is never rewritten, and neither is a bet's NBA start.

Results: for each market of a bet whose tipoff has passed and that has no result yet, the
market is read (live, else Kalshi's archive). It's saved only once `finalized`, with
`settlement_value_dollars` as a Decimal. The first failure to reach Kalshi ends this run's
results; the rest wait an hour.

On-time check: an uploaded bet's game is found from its ticker's date and teams (KX-D15),
never from the `game` the trader sent. Its NBA start is saved once the schedule shows the
game started, or an hour after its scheduled start, so a game moved before it was played is
checked against its new time. A postponed game, or one the schedule doesn't list on the
ticker's date (moved to another day), stays "Unchecked", shown but out of the record.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import KalshiMarket, KalshiPick
from app.providers.kalshi import KalshiClient, KalshiUnavailableError, settlement
from app.providers.nba_schedule import NbaScheduleClient, ScheduleUnavailableError
from app.services.kalshi import event_key

log = logging.getLogger(__name__)

# How far back the job keeps asking. A market unsettled a month after its game, or a game
# not found a week after it, is left as it is (and stays out of the record).
RESULTS_LOOK_BACK = timedelta(days=30)
SCHEDULE_LOOK_BACK = timedelta(days=7)
# Without a "started" status, wait this long past the scheduled start before trusting it.
CHECK_AFTER = timedelta(hours=1)


@dataclass
class SettleRun:
    settled: list[str] = field(default_factory=list)  # markets saved this run
    waiting: int = 0  # markets asked about and not finalized yet
    checked: int = 0  # bets whose NBA start was saved
    unchecked: int = 0  # bets still without one
    kalshi_down: bool = False
    schedule_down: bool = False

    def __str__(self) -> str:
        parts = [f"{len(self.settled)} market(s) settled", f"{self.waiting} waiting"]
        if self.kalshi_down:
            parts.append("Kalshi unreachable, the rest wait")
        parts += [f"{self.checked} bet(s) checked", f"{self.unchecked} unchecked"]
        if self.schedule_down:
            parts.append("NBA schedule unreachable")
        return ", ".join(parts)


def settle_kalshi(
    session: Session,
    now: datetime,
    kalshi: KalshiClient | None = None,
    schedule: NbaScheduleClient | None = None,
) -> SettleRun | None:
    """None when there's nothing to ask about. Tests pass their own clients."""
    markets = repo.kalshi_markets_to_settle(session, now - RESULTS_LOOK_BACK, now)
    picks = repo.kalshi_picks_to_check(session, now - SCHEDULE_LOOK_BACK, now)
    if not markets and not picks:
        return None
    run = SettleRun()
    if markets:
        _settle(session, kalshi or KalshiClient(), markets, now, run)
    if picks:
        _check(schedule or NbaScheduleClient(), picks, now, run)
    session.flush()
    return run


def _settle(
    session: Session, client: KalshiClient, markets: Sequence[str], now: datetime, run: SettleRun
) -> None:
    for ticker in markets:
        try:
            market = client.market(ticker)
        except KalshiUnavailableError as exc:
            log.warning("settle_kalshi: %s", exc)
            run.kalshi_down = True
            return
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
    client: NbaScheduleClient, picks: Sequence[KalshiPick], now: datetime, run: SettleRun
) -> None:
    try:
        games = client.games()
    except ScheduleUnavailableError as exc:
        log.warning("settle_kalshi: %s", exc)
        run.schedule_down = True
        run.unchecked += len(picks)
        return
    for pick in picks:
        game = games.get(event_key(pick.market))
        if game is None or game.postponed:
            if game is not None:
                log.info("settle_kalshi: %s is postponed; its bets stay unchecked", game.event)
            run.unchecked += 1
            continue
        if not (game.started or now >= game.starts_at + CHECK_AFTER):
            run.unchecked += 1
            continue
        pick.nba_start = game.starts_at
        run.checked += 1
