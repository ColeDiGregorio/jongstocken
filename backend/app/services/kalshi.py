"""The Kalshi section (context/KALSHI_PLAN.md, approved by Cole 2026-12-23): paper bets a
player's trader uploads, kept for good and shown to all three players.

An add-on: nothing in the game reads these tables, and nothing here touches the game's.

Uploads (KX-D7, KX-D13, KX-D15):
- A bet is final once received: one per player and market, never changed.
- Sending a bet again changes nothing (`already_had`), so the trader can retry freely, even
  after tipoff. The same market with different details is refused (`pick_conflict`).
- Impossible numbers, text or dates are refused (`impossible_value`), and so is a market that isn't
  an NBA market of that kind for that game and Eastern date (`unknown_market`).
- A new bet on a game that has started by the server's clock is refused (`game_started`).
- A bet whose tipoff is more than 30 minutes from the first saved bet on the same game is
  refused (`game_mismatch`). Smaller shifts happen when the NBA moves a game; the results
  job checks the real start.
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
# A bet's dates further from now than this can't be real. Checked before any date maths: year 1
# or 9999 overflows, and a saved one would break every later read (Cole, 2026-12-28).
SANE_DATES = timedelta(days=7)
# How far bets on one game may disagree on its tipoff (Cole, 2026-12-28).
TIPOFF_SHIFT = timedelta(minutes=30)

Outcome = Literal["saved", "already_had", "refused"]


@dataclass(frozen=True)
class SentBet:
    """One bet as the trader sent it: the right shape, values not checked yet. Money and
    chances are the trader's decimal strings."""

    game: str
    starts_at: datetime
    strategy: str
    bet: str
    player: str | None
    market: str
    side: str
    price: str
    chance: str
    contracts: int
    cost: str
    picked_at: datetime


@dataclass(frozen=True)
class BetIn:
    """One bet whose values have been read (numbers are Decimal, times aware)."""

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


def event_key(market: str) -> str:
    """The game part of a Kalshi ticker, the same for every market on one game:
    KXNBAPTS-26DEC28LALBOS-... and KXNBAGAME-26DEC28LALBOS-LAL both give 26DEC28LALBOS.
    Saved markets have passed rules.market_problem, so the part is there."""
    return market.split("-")[1]


def _read(sent: SentBet, now: datetime) -> BetIn | tuple[str, str]:
    """The bet with its numbers read, or why its values can't be real."""
    if any(abs(t - now) > SANE_DATES for t in (sent.starts_at, sent.picked_at)):
        return "impossible_value", "starts_at and picked_at must be within 7 days of now"
    return decode(sent)


def decode(sent: SentBet) -> BetIn | tuple[str, str]:
    """The bet with its text and numbers read, dates not checked. Uploads check dates first
    (`_read`); the import has its own date limits (services/kalshi_import.py)."""
    problem = rules.text_problem(sent.game, sent.bet, sent.player, sent.market)
    if problem:
        return "impossible_value", problem
    price = rules.parse_decimal(sent.price, rules.MONEY_PLACES)
    cost = rules.parse_decimal(sent.cost, rules.MONEY_PLACES)
    chance = rules.parse_decimal(sent.chance, rules.CHANCE_PLACES)
    if price is None or cost is None:
        return "impossible_value", "price and cost are dollars with at most 4 decimals"
    if chance is None:
        return "impossible_value", "chance is a decimal with at most 8 decimals"
    return BetIn(
        game=sent.game,
        starts_at=sent.starts_at,
        strategy=sent.strategy,
        bet=sent.bet,
        player=sent.player,
        market=sent.market,
        side=sent.side,
        price=price,
        chance=chance,
        contracts=sent.contracts,
        cost=cost,
        picked_at=sent.picked_at,
    )


def same_bet(stored: KalshiPick, bet: BetIn) -> bool:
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


def tipoff_problem(bet: BetIn, first: dict[str, datetime]) -> str | None:
    """`first` holds the tipoff of the first saved bet on each game (by event key). The
    market check has already tied the ticker to `game` and its date."""
    starts_at = first.get(event_key(bet.market))
    if starts_at is not None and abs(starts_at - bet.starts_at) > TIPOFF_SHIFT:
        return (
            f"the first bet on {bet.game} gave its tipoff as {starts_at.isoformat()}, "
            "more than 30 minutes from this one"
        )
    return None


def value_problem(bet: BetIn) -> tuple[str, str] | None:
    """Why the bet's numbers, game or market can't be real (KX-D13, KX-D15). The upload and
    the import both use it."""
    problem = rules.number_problem(bet.price, bet.chance, bet.contracts, bet.cost)
    if problem:
        return "impossible_value", problem
    if (bet.strategy == "props") != (bet.player is not None):
        return "impossible_value", "props bets name an NBA player; moneyline bets don't"
    problem = rules.game_problem(bet.game)
    if problem:
        return "impossible_value", problem
    day = bet.starts_at.astimezone(EASTERN).date()
    problem = rules.market_problem(bet.market, bet.strategy, bet.game, day)
    if problem:
        return "unknown_market", problem
    return None


def _refusal(bet: BetIn, now: datetime) -> tuple[str, str] | None:
    """Why a new upload can't be saved, judged on the bet alone."""
    problem = value_problem(bet)
    if problem:
        return problem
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
    session: Session, player: Participant, sent: Sequence[SentBet], now: datetime
) -> UploadResult:
    """Save new bets for `player`. Each bet is decided on its own and kept or refused
    whole; the caller commits."""
    out = UploadResult()
    if not sent:
        return out
    read = [_read(s, now) for s in sent]
    starts = [b.starts_at for b in read if isinstance(b, BetIn)]
    first: dict[str, datetime] = {}
    if starts:
        around = repo_picks_around(session, player.id, min(starts), max(starts))
        for p in sorted(around, key=lambda p: (p.received_at, p.id)):
            first.setdefault(event_key(p.market), p.starts_at)
    for s, bet in zip(sent, read, strict=True):
        if isinstance(bet, tuple):
            out.results.append(BetResult(s.market, "refused", *bet))
            continue
        stored = repo.get_kalshi_pick(session, player.id, bet.market)
        if stored is not None:
            if same_bet(stored, bet):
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
            ("game_mismatch", p) if (p := tipoff_problem(bet, first)) else None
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
            same = stored is not None and same_bet(stored, bet)
            out.results.append(
                BetResult(bet.market, "already_had")
                if same
                else BetResult(bet.market, "refused", "pick_conflict", "saved differently")
            )
            continue
        first.setdefault(event_key(bet.market), bet.starts_at)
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

# settled_partway: Kalshi settled the market between 0 and 1 (KX-D16); the page shows
# "Settled at 50¢". It counts in profit and loss but in neither won nor lost.
Status = Literal["upcoming", "awaiting_result", "won", "lost", "settled_partway"]
Timing = rules.Timing


@dataclass(frozen=True)
class BetView:
    pick: KalshiPick
    status: Status
    timing: Timing
    payout: Decimal | None  # what it paid back, once settled
    profit: Decimal | None
    settled_value: Decimal | None  # what one YES contract settled at


def view(pick: KalshiPick, market: KalshiMarket | None, now: datetime) -> BetView:
    timing = rules.timing(pick.imported, pick.received_at, pick.nba_start)
    if market is None or market.result is None or market.settled_value is None:
        status: Status = "upcoming" if pick.starts_at > now else "awaiting_result"
        return BetView(pick, status, timing, None, None, None)
    r = rules.paper_result(pick.contracts, pick.side, pick.cost, market.settled_value)
    return BetView(pick, r.outcome, timing, r.payout, r.profit, market.settled_value)


def record(session: Session) -> rules.Record:
    """The record over every bet saved (context/KALSHI_PLAN.md "The record")."""
    return rules.record(
        rules.RecordBet(
            strategy=p.strategy,
            timing=rules.timing(p.imported, p.received_at, p.nba_start),
            contracts=p.contracts,
            side=p.side,
            cost=p.cost,
            settled_value=m.settled_value if m is not None and m.result is not None else None,
        )
        for p, m in repo.all_kalshi_picks(session)
    )


def eastern_day(d: date) -> tuple[datetime, datetime]:
    """[start, end) of an Eastern calendar day."""
    start = datetime.combine(d, time(0), EASTERN)
    return start, datetime.combine(d + timedelta(days=1), time(0), EASTERN)


@dataclass(frozen=True)
class Tonight:
    day: date
    bets: list[BetView]  # today's games, then earlier ones still waiting on a result
    last_bet_received_at: datetime | None  # newest uploaded bet; imports don't count


def tonight(session: Session, now: datetime) -> Tonight:
    day = now.astimezone(EASTERN).date()
    start, end = eastern_day(day)
    rows = list(repo.unsettled_kalshi_picks_before(session, start))
    rows += repo.kalshi_picks_between(session, start, end)
    return Tonight(day, [view(p, m, now) for p, m in rows], repo.last_kalshi_bet_received(session))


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
