"""Points for the Wildcard (context/WILDCARD_PLAN.md). Pure, whole numbers, computed on
request from stored returns; never stored.

- wildcard_points: places among entrants only. 1st +wager, last −wager, anyone between 0
  (WC-D4). Fewer than 2 entrants: 0 for everyone.
- regular_points: the weekly pick read out as points by place among submitted picks, +5 /
  +3 / +1; a missed pick 0 (WC-D3). Shown on the Wildcard page only; never added to
  Wildcard points (WC-D16) and never used by Standings.
- Ties share the higher place: 1, 1, 3 (WC-D5).
- wildcard_season / regular_season: a season's tables, ties sharing a rank (WC-D11).

Each rule is one small function with its own tests, so changing one is a one-file change.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal

REGULAR_POINTS = {1: 5, 2: 3, 3: 1}
MIN_WAGER, MAX_WAGER = 0, 5


def places(returns: Mapping[int, Decimal]) -> dict[int, int]:
    """Place by return, highest first; ties share the higher place (1, 1, 3)."""
    return {pid: 1 + sum(other > r for other in returns.values()) for pid, r in returns.items()}


def wildcard_points(
    entrant_returns: Mapping[int, Decimal], wagers: Mapping[int, int]
) -> dict[int, int]:
    """Each entrant's Wildcard points for one week. 1st (shared) wins its wager; last place
    (place = number of entrants, so a shared 2nd of 3 isn't last) loses it; anyone between
    gets 0. A wager of 0 still takes a place (WC-D20)."""
    n = len(entrant_returns)
    if n < 2:
        return {pid: 0 for pid in entrant_returns}
    out = {}
    for pid, place in places(entrant_returns).items():
        wager = wagers[pid]
        if not MIN_WAGER <= wager <= MAX_WAGER:
            raise ValueError(f"wager {wager} out of range")
        out[pid] = wager if place == 1 else -wager if place == n else 0
    return out


def regular_points(
    returns: Mapping[int, Decimal], participant_ids: Iterable[int] = ()
) -> dict[int, int]:
    """Regular points for one week. `returns` are the submitted picks' returns; anyone in
    `participant_ids` without one missed and scores 0. A void week (nobody picked): 0 for
    everyone."""
    out = {pid: 0 for pid in participant_ids}
    for pid, place in places(returns).items():
        out[pid] = REGULAR_POINTS.get(place, 0)
    return out


def shared_ranks(totals: Mapping[int, int]) -> dict[int, int]:
    """Rank by total, highest first; ties share a rank (1, 1, 3)."""
    return {pid: 1 + sum(o > t for o in totals.values()) for pid, t in totals.items()}


@dataclass(frozen=True)
class WildcardWeek:
    """One week's Wildcard, as scored: entrants' returns and wagers."""

    week_id: int
    returns: Mapping[int, Decimal]  # entrant → return
    wagers: Mapping[int, int]  # entrant → wager


@dataclass(frozen=True)
class WildcardSeasonRow:
    participant_id: int
    rank: int
    points: int
    entries: int
    wins: int  # weeks placed 1st (with at least 2 entrants)
    wagered: int  # sum of wagers entered


def wildcard_season(
    participant_ids: Iterable[int], weeks: Iterable[WildcardWeek]
) -> list[WildcardSeasonRow]:
    """The season's Wildcard table, best first (ties by participant id)."""
    tally = {pid: [0, 0, 0, 0] for pid in participant_ids}
    for week in weeks:
        points = wildcard_points(week.returns, week.wagers)
        first = places(week.returns) if len(week.returns) >= 2 else {}
        for pid, p in points.items():
            t = tally.setdefault(pid, [0, 0, 0, 0])
            t[0] += p
            t[1] += 1
            t[2] += first.get(pid) == 1
            t[3] += week.wagers[pid]
    ranks = shared_ranks({pid: t[0] for pid, t in tally.items()})
    rows = [WildcardSeasonRow(pid, ranks[pid], *t) for pid, t in tally.items()]
    return sorted(rows, key=lambda r: (r.rank, r.participant_id))


@dataclass(frozen=True)
class RegularWeek:
    """One finalized week's regular results: submitted picks' returns; void weeks count
    for nothing."""

    week_id: int
    void: bool
    returns: Mapping[int, Decimal]  # participant → return, submitted picks only


@dataclass(frozen=True)
class RegularSeasonRow:
    participant_id: int
    rank: int
    points: int
    wins: int  # weeks placed 1st
    weeks: int  # non-void weeks counted


def regular_season(
    participant_ids: Iterable[int], weeks: Iterable[RegularWeek]
) -> list[RegularSeasonRow]:
    """The season's Regular points table, best first (ties by participant id)."""
    ids = list(participant_ids)
    tally = {pid: [0, 0, 0] for pid in ids}
    for week in weeks:
        if week.void:
            continue
        first = places(week.returns)
        for pid, p in regular_points(week.returns, ids).items():
            t = tally.setdefault(pid, [0, 0, 0])
            t[0] += p
            t[1] += first.get(pid) == 1
            t[2] += 1
    ranks = shared_ranks({pid: t[0] for pid, t in tally.items()})
    rows = [RegularSeasonRow(pid, ranks[pid], *t) for pid, t in tally.items()]
    return sorted(rows, key=lambda r: (r.rank, r.participant_id))
