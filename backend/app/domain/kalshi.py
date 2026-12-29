"""Checks on a paper bet (context/KALSHI_PLAN.md): its numbers (KX-D13, added by Cole
2026-12-23) and its market (KX-D15, from Cole's 2026-12-28 review). Then, from K2, a settled
bet's paper result and the record (KX-D7, KX-D14, KX-D16).

Price and cost come from the trader. These checks only refuse values that can't be real;
they don't recompute the fee exactly.

Pure: no database, network or clock.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import ROUND_CEILING, Decimal, InvalidOperation
from typing import Literal

STRATEGIES = ("moneyline", "props")
SIDES = ("yes", "no")

# Kalshi's standard taker fee: 0.07 × contracts × price × (1 − price), rounded up to $0.0001.
TAKER_RATE = Decimal("0.07")
CENT_HUNDREDTH = Decimal("0.0001")


def max_fee(contracts: int, price: Decimal) -> Decimal:
    """The highest fee a bet of this size and price can carry."""
    raw = TAKER_RATE * contracts * price * (1 - price)
    return raw.quantize(CENT_HUNDREDTH, rounding=ROUND_CEILING)


def number_problem(price: Decimal, chance: Decimal, contracts: int, cost: Decimal) -> str | None:
    """Why these numbers can't belong to a real bet, or None when they can."""
    if not 0 < price < 1:
        return "price must be between 0 and 1"
    if not 0 < chance < 1:
        return "chance must be between 0 and 1"
    if not 1 <= contracts <= MAX_CONTRACTS:
        return f"contracts must be a whole number from 1 to {MAX_CONTRACTS:,}"
    paid = contracts * price
    if cost < paid:
        return f"cost {cost} is less than contracts × price ({paid})"
    if cost > paid + max_fee(contracts, price):
        return f"cost {cost} is more than contracts × price plus the highest fee"
    return None


# --- numbers as the trader sends them ------------------------------------------------------

_DECIMAL = re.compile(r"\d{1,10}(\.\d{1,20})?")
MONEY_PLACES = 4  # dollars to $0.0001, like the rest of the site
CHANCE_PLACES = 8
MAX_CONTRACTS = 100_000


def parse_decimal(text: str, places: int) -> Decimal | None:
    """A plain decimal string with at most `places` decimals, or None. Never a float, a sign,
    an exponent or NaN."""
    if not _DECIMAL.fullmatch(text):
        return None
    if "." in text and len(text.split(".")[1]) > places:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:  # pragma: no cover - the pattern rules it out
        return None


# --- the market (KX-D15) -------------------------------------------------------------------

MONEYLINE_SERIES = ("KXNBAGAME",)
PROPS_SERIES = ("KXNBAPTS", "KXNBAREB", "KXNBAAST", "KXNBA3PT")
_MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
_GAME = re.compile(r"([A-Z]{3})@([A-Z]{3})")
_PART = re.compile(r"[A-Z0-9.]+")


def event_code(day: date, away: str, home: str) -> str:
    """The game part of a Kalshi NBA ticker, as the trader builds it: 26DEC28LALBOS for
    LAL@BOS on 2026-12-28 (the Eastern date)."""
    return f"{day:%y}{_MONTHS[day.month - 1]}{day:%d}{away}{home}"


def game_problem(game: str) -> str | None:
    return None if _GAME.fullmatch(game) else "game must look like LAL@BOS"


def market_problem(market: str, strategy: str, game: str, day: date) -> str | None:
    """Why `market` can't be a Kalshi NBA market of this kind on this game and Eastern day,
    or None when it can."""
    m = _GAME.fullmatch(game)
    if m is None:
        return "game must look like LAL@BOS"
    away, home = m.groups()
    parts = market.split("-")
    if len(parts) < 3 or not all(_PART.fullmatch(p) for p in parts):
        return "market isn't a Kalshi ticker"
    series = MONEYLINE_SERIES if strategy == "moneyline" else PROPS_SERIES
    if parts[0] not in series:
        return f"a {strategy} bet's market must be in {', '.join(series)}"
    if parts[1] != event_code(day, away, home):
        return f"market isn't for {game} on {day.isoformat()}"
    if strategy == "moneyline":
        if len(parts) != 3 or parts[2] not in (away, home):
            return f"a moneyline market names {away} or {home}"
    elif parts[2][:3] not in (away, home):
        return f"a props market names a player on {away} or {home}"
    return None


def text_problem(*texts: str | None) -> str | None:
    """Text the database can't hold or the page shouldn't show."""
    for t in texts:
        if t is not None and any(ord(c) < 32 or ord(c) == 127 for c in t):
            return "text can't contain control characters"
    return None


# --- results and the record (K2) ------------------------------------------------------------

Outcome = Literal["won", "lost", "settled_partway"]
Timing = Literal["on_time", "late", "unchecked", "imported"]
RETURN_PLACES = Decimal("0.0001")


@dataclass(frozen=True)
class PaperResult:
    payout: Decimal  # what the bet paid back
    profit: Decimal  # payout − cost
    outcome: Outcome


def paper_result(contracts: int, side: str, cost: Decimal, settled_value: Decimal) -> PaperResult:
    """A settled bet: `contracts × payout − cost`, where one contract pays the settled value
    for YES and 1 minus it for NO (KX-D2). Paid in full is won, nothing is lost, anything in
    between is settled partway (KX-D16)."""
    per_contract = settled_value if side == "yes" else 1 - settled_value
    payout = contracts * per_contract
    outcome: Outcome = (
        "won" if per_contract == 1 else "lost" if per_contract == 0 else "settled_partway"
    )
    return PaperResult(payout, payout - cost, outcome)


def timing(imported: bool, received_at: datetime, nba_start: datetime | None) -> Timing:
    """KX-D7: on time only if the site had the bet before the game's start on Kalshi."""
    if imported:
        return "imported"
    if nba_start is None:
        return "unchecked"
    return "on_time" if received_at < nba_start else "late"


@dataclass(frozen=True)
class RecordBet:
    strategy: str
    timing: Timing
    contracts: int
    side: str
    cost: Decimal
    settled_value: Decimal | None  # None until the market is finalized


@dataclass(frozen=True)
class Line:
    """One line of the record. Only settled bets count in bets, won, lost, settled partway,
    paper dollars in and profit; `pending` counts bets still waiting on a result."""

    bets: int = 0
    won: int = 0
    lost: int = 0
    settled_partway: int = 0
    money_in: Decimal = Decimal(0)
    profit: Decimal = Decimal(0)
    pending: int = 0

    @property
    def return_on_cost(self) -> Decimal | None:
        """Profit over paper dollars in, e.g. 0.0512 for 5.12%; None before any result."""
        if not self.money_in:
            return None
        return (self.profit / self.money_in).quantize(RETURN_PLACES)

    def add(self, bet: RecordBet) -> "Line":
        if bet.settled_value is None:
            return replace(self, pending=self.pending + 1)
        r = paper_result(bet.contracts, bet.side, bet.cost, bet.settled_value)
        return replace(
            self,
            bets=self.bets + 1,
            won=self.won + (r.outcome == "won"),
            lost=self.lost + (r.outcome == "lost"),
            settled_partway=self.settled_partway + (r.outcome == "settled_partway"),
            money_in=self.money_in + bet.cost,
            profit=self.profit + r.profit,
        )


@dataclass(frozen=True)
class Record:
    """The record (context/KALSHI_PLAN.md "The record"): uploaded bets received on time, by
    strategy and together. Imported bets (KX-D14) are on a line of their own; late and
    unchecked bets are shown on the page but left out, and counted here."""

    moneyline: Line
    props: Line
    total: Line
    imported: Line
    late: int
    unchecked: int


def record(bets: Iterable[RecordBet]) -> Record:
    lines = {"moneyline": Line(), "props": Line(), "imported": Line()}
    late = unchecked = 0
    for b in bets:
        if b.timing == "imported":
            lines["imported"] = lines["imported"].add(b)
        elif b.timing == "late":
            late += 1
        elif b.timing == "unchecked":
            unchecked += 1
        else:
            lines[b.strategy] = lines[b.strategy].add(b)
    ml, pr = lines["moneyline"], lines["props"]
    total = Line(
        bets=ml.bets + pr.bets,
        won=ml.won + pr.won,
        lost=ml.lost + pr.lost,
        settled_partway=ml.settled_partway + pr.settled_partway,
        money_in=ml.money_in + pr.money_in,
        profit=ml.profit + pr.profit,
        pending=ml.pending + pr.pending,
    )
    return Record(ml, pr, total, lines["imported"], late, unchecked)
