"""The Kalshi section (context/KALSHI_PLAN.md, approved by Cole 2026-12-23): paper bets a
player's trader uploads, kept for good and shown to all three players.

An add-on: nothing in the game reads these tables, and nothing here touches the game's.

Uploads (KX-D7, KX-D13):
- A bet is final once received: one per player and market, never changed.
- Sending a bet again changes nothing (`already_had`), so the trader can retry freely, even
  after tipoff. The same market with different details is refused (`pick_conflict`).
- A new bet on a game that has started by the server's clock is refused (`game_started`).
- Impossible numbers are refused (`impossible_value`).
- Bets on one game must agree on its name and tipoff (`game_mismatch`).
Each bet is answered on its own; a refused bet never blocks the others.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import KalshiMarket, KalshiPick, Participant
from app.domain import kalshi as rules
from app.domain.calendar import EASTERN

# The trader's clock may run a little ahead of ours.
CLOCK_SKEW = timedelta(minutes=5)
# Bets are made shortly before a game; a tipoff further out than this is a mistake.
FURTHEST_START = timedelta(days=3)
# Two bets named for the same game this close together are the same game.
SAME_GAME = timedelta(hours=12)

Outcome = Literal["saved", "already_had", "refused"]


@dataclass(frozen=True)
class BetIn:
    """One bet as the trader sent it, already parsed (numbers are Decimal, times aware)."""

    game: str
    starts_at: datetime
    strategy: str
    bet: str
    player: str | None
    market: str
    side: str
    price: Decimal
    chance: Decimal
    contracts: int
    cost: Decimal
    picked_at: datetime


@dataclass(frozen=True)
class BetResult:
    market: str
    outcome: Outcome
    code: str | None = None  # why it was refused
    message: str | None = None


@dataclass
class UploadResult:
    results: list[BetResult] = field(default_factory=list)

    def count(self, outcome: Outcome) -> int:
        return sum(r.outcome == outcome for r in self.results)


def event_key(market: str) -> str | None:
    """The game part of a Kalshi ticker, the same for every market on one game:
    KXNBAPTS-26DEC20LALBOS-... and KXNBAGAME-26DEC20LALBOS-LAL both give 26DEC20LALBOS."""
    parts = market.split("-")
    return parts[1] if len(parts) >= 3 and parts[1] else None


def _same_bet(stored: KalshiPick, bet: BetIn) -> bool:
    return (
        stored.game == bet.game
        and stored.starts_at == bet.starts_at
        and stored.strategy == bet.strategy
        and stored.bet == bet.bet
        and stored.nba_player == bet.player
        and stored.side == bet.side
        and stored.price == bet.price
        and stored.chance == bet.chance
        and stored.contracts == bet.contracts
        and stored.cost == bet.cost
        and stored.picked_at == bet.picked_at
    )


def _game_problem(bet: BetIn, known: Sequence[tuple[str, str, datetime]]) -> str | None:
    """`known` holds (event key, game, tipoff) of this player's bets around this one."""
    key = event_key(bet.market)
    for k, game, starts_at in known:
        if key is not None and k == key and (game != bet.game or starts_at != bet.starts_at):
            return f"another bet on this game says {game} at {starts_at.isoformat()}"
        if (
            game == bet.game
            and abs(starts_at - bet.starts_at) < SAME_GAME
            and starts_at != bet.starts_at
        ):
            return f"another bet on {game} gives its tipoff as {starts_at.isoformat()}"
    return None


def _refusal(bet: BetIn, now: datetime) -> tuple[str, str] | None:
    """Why a new bet can't be saved, judged on the bet alone."""
    problem = rules.number_problem(bet.price, bet.chance, bet.contracts, bet.cost)
    if problem:
        return "impossible_value", problem
    if (bet.strategy == "props") != (bet.player is not None):
        return "impossible_value", "props bets name an NBA player; moneyline bets don't"
    if bet.starts_at <= now:
        return "game_started", "the game has started, so this bet can't count"
    if bet.starts_at > now + FURTHEST_START:
        return "starts_too_far", "the tipoff is more than 3 days away"
    if bet.picked_at > now + CLOCK_SKEW:
        return "picked_in_future", "picked_at is later than now"
    if bet.picked_at >= bet.starts_at:
        return "picked_after_start", "picked_at is at or after the tipoff"
    return None


def upload(
    session: Session, player: Participant, bets: Sequence[BetIn], now: datetime
) -> UploadResult:
    """Save new bets for `player`. Each bet is decided on its own and kept or refused
    whole; the caller commits."""
    out = UploadResult()
    if not bets:
        return out
    starts = [b.starts_at for b in bets]
    known = [
        (event_key(p.market), p.game, p.starts_at)
        for p in repo_picks_around(session, player.id, min(starts), max(starts))
    ]
    for bet in bets:
        stored = repo.get_kalshi_pick(session, player.id, bet.market)
        if stored is not None:
            if _same_bet(stored, bet):
                out.results.append(BetResult(bet.market, "already_had"))
            else:
                out.results.append(
                    BetResult(
                        bet.market,
                        "refused",
                        "pick_conflict",
                        "a different bet on this market is already saved; the first one stands",
                    )
                )
            continue
        why = _refusal(bet, now) or (
            ("game_mismatch", p) if (p := _game_problem(bet, known)) else None
        )
        if why:
            out.results.append(BetResult(bet.market, "refused", *why))
            continue
        row = KalshiPick(
            participant_id=player.id,
            game=bet.game,
            starts_at=bet.starts_at,
            strategy=bet.strategy,
            bet=bet.bet,
            nba_player=bet.player,
            market=bet.market,
            side=bet.side,
            price=bet.price,
            chance=bet.chance,
            contracts=bet.contracts,
            cost=bet.cost,
            picked_at=bet.picked_at,
            received_at=now,
        )
        try:
            with session.begin_nested():
                session.add(row)
                session.flush()
        except IntegrityError:
            # Saved a moment ago by a parallel upload: answer as for a repeat.
            stored = repo.get_kalshi_pick(session, player.id, bet.market)
            same = stored is not None and _same_bet(stored, bet)
            out.results.append(
                BetResult(bet.market, "already_had")
                if same
                else BetResult(bet.market, "refused", "pick_conflict", "saved differently")
            )
            continue
        known.append((event_key(bet.market), bet.game, bet.starts_at))
        out.results.append(BetResult(bet.market, "saved"))
    return out


def repo_picks_around(
    session: Session, participant_id: int, first: datetime, last: datetime
) -> Sequence[KalshiPick]:
    """This player's bets with a tipoff within two days of [first, last]."""
    return repo.kalshi_picks_for_player_between(
        session, participant_id, first - timedelta(days=2), last + timedelta(days=2)
    )


# --- reading -------------------------------------------------------------------------------

Status = Literal["upcoming", "awaiting_result", "won", "lost", "void"]
Timing = Literal["on_time", "late", "unchecked", "imported"]


@dataclass(frozen=True)
class BetView:
    pick: KalshiPick
    status: Status
    timing: Timing
    payout: Decimal | None  # what it paid back, once settled
    profit: Decimal | None


def view(pick: KalshiPick, market: KalshiMarket | None, now: datetime) -> BetView:
    if pick.imported:
        timing: Timing = "imported"
    elif pick.nba_start is None:
        timing = "unchecked"
    else:
        timing = "on_time" if pick.received_at < pick.nba_start else "late"
    if market is None or market.result is None or market.settled_value is None:
        status: Status = "upcoming" if pick.starts_at > now else "awaiting_result"
        return BetView(pick, status, timing, None, None)
    per_contract = market.settled_value if pick.side == "yes" else 1 - market.settled_value
    payout = pick.contracts * per_contract
    if market.result == "other":
        status = "void"
    else:
        status = "won" if (market.result == "yes") == (pick.side == "yes") else "lost"
    return BetView(pick, status, timing, payout, payout - pick.cost)


def eastern_day(d: date) -> tuple[datetime, datetime]:
    """[start, end) of an Eastern calendar day."""
    start = datetime.combine(d, time(0), EASTERN)
    return start, datetime.combine(d + timedelta(days=1), time(0), EASTERN)


@dataclass(frozen=True)
class Tonight:
    day: date
    bets: list[BetView]  # today's games, then earlier ones still waiting on a result
    last_upload_at: datetime | None


def tonight(session: Session, now: datetime) -> Tonight:
    day = now.astimezone(EASTERN).date()
    start, end = eastern_day(day)
    rows = list(repo.unsettled_kalshi_picks_before(session, start))
    rows += repo.kalshi_picks_between(session, start, end)
    return Tonight(day, [view(p, m, now) for p, m in rows], repo.last_kalshi_upload(session))


@dataclass(frozen=True)
class Day:
    day: date
    bets: list[BetView]


def history(session: Session, now: datetime, before: date, days: int) -> list[Day]:
    """Bets on the `days` Eastern days before `before`, newest day first."""
    start, _ = eastern_day(before - timedelta(days=days))
    end, _ = eastern_day(before)
    by_day: dict[date, list[BetView]] = {}
    for p, m in repo.kalshi_picks_between(session, start, end):
        by_day.setdefault(p.starts_at.astimezone(EASTERN).date(), []).append(view(p, m, now))
    return [Day(d, by_day[d]) for d in sorted(by_day, reverse=True)]
