"""The Wildcard (context/WILDCARD_PLAN.md): an optional side game each week. The site draws
a restriction; each player may pick one stock that fits it. Pure: the caller passes the
stock counts, the Finnhub profile and the source of randomness.

- candidate_rules: every rule that may be drawn, given how many allowed stocks each ticker
  rule would leave and whether Finnhub is set up (WC-D8, WC-D15).
- draw: one rule, never the same kind as last week's (WC-D12).
- fits: does a stock meet a rule. Ticker rules need only the ticker; sector and market-cap
  rules need the company profile Finnhub gave when the pick was submitted (WC-D9).

The worker passes `secrets.SystemRandom()`; tests pass a seeded `random.Random`.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from random import Random
from typing import Any

TICKER_STARTS = "ticker_starts"
TICKER_LENGTH = "ticker_length"
SECTOR = "sector"
MARKET_CAP = "market_cap"
KINDS = (TICKER_STARTS, TICKER_LENGTH, SECTOR, MARKET_CAP)
FINNHUB_KINDS = frozenset({SECTOR, MARKET_CAP})

MIN_STOCKS = 150  # a ticker rule must leave at least this many allowed stocks
LENGTHS = (2, 3, 4)
LENGTH_WORDS = {2: "Two", 3: "Three", 4: "Four"}

# Finnhub's `finnhubIndustry` → our sector groups. An industry not listed here (for example
# Real Estate) fits no sector rule. Checked against recorded profiles in
# tests/fixtures/finnhub/profile_*.json. One constant, so regrouping is a one-line change.
SECTOR_GROUPS: dict[str, tuple[str, frozenset[str]]] = {
    "technology": (
        "Technology",
        frozenset({"Technology", "Semiconductors", "Communications", "Telecommunication"}),
    ),
    "health_care": (
        "Health care",
        frozenset(
            {
                "Health Care",
                "Biotechnology",
                "Pharmaceuticals",
                "Life Sciences Tools & Services",
            }
        ),
    ),
    "financials": (
        "Financials",
        frozenset({"Banking", "Financial Services", "Insurance"}),
    ),
    "energy_utilities": (
        "Energy & utilities",
        frozenset({"Energy", "Utilities"}),
    ),
    "consumer": (
        "Consumer",
        frozenset(
            {
                "Retail",
                "Consumer products",
                "Beverages",
                "Food Products",
                "Tobacco",
                "Hotels, Restaurants & Leisure",
                "Leisure Products",
                "Textiles, Apparel & Luxury Goods",
                "Automobiles",
                "Auto Components",
                "Diversified Consumer Services",
                "Distributors",
                "Media",
            }
        ),
    ),
    "industrials": (
        "Industrials",
        frozenset(
            {
                "Aerospace & Defense",
                "Airlines",
                "Building",
                "Construction",
                "Electrical Equipment",
                "Industrial Conglomerates",
                "Machinery",
                "Marine",
                "Logistics & Transportation",
                "Road & Rail",
                "Transportation Infrastructure",
                "Trading Companies & Distributors",
                "Commercial Services & Supplies",
                "Professional Services",
                "Chemicals",
                "Metals & Mining",
                "Packaging",
                "Paper & Forest",
            }
        ),
    ),
}

BILLION = Decimal(1_000_000_000)
# (key, under/over, dollars, label)
CAP_BANDS: dict[str, tuple[str, Decimal, str]] = {
    "under_2b": ("under", 2 * BILLION, "Companies worth under $2 billion"),
    "under_10b": ("under", 10 * BILLION, "Companies worth under $10 billion"),
    "over_200b": ("over", 200 * BILLION, "Companies worth over $200 billion"),
}


@dataclass(frozen=True)
class Rule:
    kind: str
    params: Mapping[str, Any] = field(hash=False)
    label: str

    def key(self) -> tuple:
        return (self.kind, tuple(sorted(self.params.items())))


@dataclass(frozen=True)
class Profile:
    """What Finnhub said about a company: its industry and market cap in dollars."""

    industry: str | None
    market_cap: Decimal | None


class NoRuleError(ValueError):
    """Nothing to draw from."""


class ProfileNeededError(ValueError):
    """A sector or market-cap rule was checked without a company profile."""


def ticker_letters(ticker: str) -> str:
    """The letters before a class dash: BRK-B → BRK."""
    return ticker.upper().split("-", 1)[0]


def count_tickers(tickers: Sequence[str]) -> tuple[dict[str, int], dict[int, int]]:
    """How many allowed stocks each first letter and each length would leave."""
    starts: dict[str, int] = {}
    lengths: dict[int, int] = {}
    for t in tickers:
        letters = ticker_letters(t)
        if not letters:
            continue
        starts[letters[0]] = starts.get(letters[0], 0) + 1
        lengths[len(letters)] = lengths.get(len(letters), 0) + 1
    return starts, lengths


def ticker_starts_rule(letter: str) -> Rule:
    return Rule(TICKER_STARTS, {"letter": letter}, f"Tickers starting with {letter}")


def ticker_length_rule(length: int) -> Rule:
    return Rule(TICKER_LENGTH, {"length": length}, f"{LENGTH_WORDS[length]}-letter tickers")


def sector_rule(group: str) -> Rule:
    return Rule(SECTOR, {"group": group}, f"{SECTOR_GROUPS[group][0]} stocks only")


def market_cap_rule(band: str) -> Rule:
    return Rule(MARKET_CAP, {"band": band}, CAP_BANDS[band][2])


def candidate_rules(
    starts: Mapping[str, int], lengths: Mapping[int, int], finnhub: bool
) -> list[Rule]:
    """Every rule that may be drawn. Ticker rules need at least MIN_STOCKS allowed stocks;
    sector and market-cap rules need Finnhub (WC-D15)."""
    rules = [ticker_starts_rule(c) for c in sorted(starts) if starts[c] >= MIN_STOCKS]
    rules += [ticker_length_rule(n) for n in LENGTHS if lengths.get(n, 0) >= MIN_STOCKS]
    if finnhub:
        rules += [sector_rule(g) for g in SECTOR_GROUPS]
        rules += [market_cap_rule(b) for b in CAP_BANDS]
    return rules


def draw(
    rules: Sequence[Rule],
    last_kind: str | None,
    rng: Random,
    exclude: Rule | None = None,
) -> Rule:
    """One rule: first a kind (each kind equally likely), then a rule of that kind. Never
    last week's kind, unless no other kind is left. `exclude` (a re-roll's current rule) is
    never drawn again. Sorted first, so the same seed always draws the same rule."""
    pool = [r for r in rules if exclude is None or r.key() != exclude.key()]
    if not pool:
        raise NoRuleError("no rule to draw from")
    kinds = sorted({r.kind for r in pool})
    fresh = [k for k in kinds if k != last_kind] or kinds
    kind = rng.choice(fresh)
    return rng.choice(sorted((r for r in pool if r.kind == kind), key=lambda r: r.key()))


def needs_profile(rule: Rule) -> bool:
    return rule.kind in FINNHUB_KINDS


def sector_group(industry: str | None) -> str | None:
    """Our group for a Finnhub industry, or None (fits no sector rule)."""
    if not industry:
        return None
    wanted = industry.strip().casefold()
    for group, (_, industries) in SECTOR_GROUPS.items():
        if wanted in {i.casefold() for i in industries}:
            return group
    return None


def fits(rule: Rule, ticker: str, profile: Profile | None = None) -> bool:
    """Does the stock meet the rule. Sector and market-cap rules need `profile`; an unknown
    industry or a missing market cap doesn't fit."""
    letters = ticker_letters(ticker)
    if rule.kind == TICKER_STARTS:
        return letters.startswith(str(rule.params["letter"]))
    if rule.kind == TICKER_LENGTH:
        return len(letters) == int(rule.params["length"])
    if profile is None:
        raise ProfileNeededError(f"{rule.kind} needs the company profile")
    if rule.kind == SECTOR:
        return sector_group(profile.industry) == rule.params["group"]
    if rule.kind == MARKET_CAP:
        if profile.market_cap is None:
            return False
        side, dollars, _ = CAP_BANDS[str(rule.params["band"])]
        return profile.market_cap < dollars if side == "under" else profile.market_cap > dollars
    raise ValueError(f"unknown rule kind {rule.kind!r}")
