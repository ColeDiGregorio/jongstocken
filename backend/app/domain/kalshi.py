"""Checks on a paper bet (context/KALSHI_PLAN.md): its numbers (KX-D13, added by Cole
2026-12-23) and its market (KX-D15, from Cole's 2026-12-28 review).

Price and cost come from the trader. These checks only refuse values that can't be real;
they don't recompute the fee exactly.

Pure: no database, network or clock.
"""

import re
from datetime import date
from decimal import ROUND_CEILING, Decimal, InvalidOperation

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
