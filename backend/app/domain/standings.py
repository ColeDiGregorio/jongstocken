"""Monthly and overall standings (context/PLAN.md, "Monthly and overall"). Pure.

Three metrics side by side, none official yet, all computed from scored weeks:

- Sum of weekly %: add each week's effective return.
- Weekly wins: count of wins; tiebreak by sum of %.
- Picks value: value of $1 in each pick (a missed pick: $1 in the pick it is credited
  with), vs. dollars put in. Monthly: picks from weeks ending that month, valued at month
  end. Overall: every pick, valued now.

Void weeks count for nothing. The caller values the picks (portfolio.position_value) and
passes them in, so this file needs no prices.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal


@dataclass(frozen=True)
class ScoredWeek:
    """A finalized week, as stored in week_results."""

    week_id: int
    month_key: str  # YYYY-MM of the week's end
    void: bool
    effective: Mapping[int, Decimal]  # participant id → effective return (empty if void)
    winners: frozenset[int]


@dataclass(frozen=True)
class Metrics:
    participant_id: int
    weeks: int  # non-void weeks counted
    sum_return: Decimal
    wins: int
    picks_value: Decimal
    dollars_in: Decimal

    @property
    def picks_gain(self) -> Decimal:
        return self.picks_value - self.dollars_in


PickValues = Mapping[tuple[int, int], Decimal]  # (week id, participant id) → value of $1


def metrics(
    participant_ids: Iterable[int], weeks: Iterable[ScoredWeek], pick_values: PickValues
) -> dict[int, Metrics]:
    """All three metrics over `weeks` for each participant."""
    rows = {pid: Metrics(pid, 0, Decimal(0), 0, Decimal(0), Decimal(0)) for pid in participant_ids}
    for week in weeks:
        if week.void:
            continue
        for pid, r in week.effective.items():
            if (week.week_id, pid) not in pick_values:
                raise KeyError(f"no pick value for week {week.week_id}, player {pid}")
            m = rows.get(pid) or Metrics(pid, 0, Decimal(0), 0, Decimal(0), Decimal(0))
            rows[pid] = replace(
                m,
                weeks=m.weeks + 1,
                sum_return=m.sum_return + r,
                wins=m.wins + (pid in week.winners),
                picks_value=m.picks_value + pick_values[(week.week_id, pid)],
                dollars_in=m.dollars_in + 1,
            )
    return rows


def monthly_metrics(
    participant_ids: Iterable[int],
    weeks: Iterable[ScoredWeek],
    month_key: str,
    pick_values: PickValues,
) -> dict[int, Metrics]:
    """Weeks ending in `month_key`; `pick_values` valued at that month's end."""
    return metrics(participant_ids, (w for w in weeks if w.month_key == month_key), pick_values)


@dataclass(frozen=True)
class Ranked:
    rank: int  # 1 = first; tied players share a rank
    metrics: Metrics


def _rank(rows: Iterable[Metrics], key: Callable[[Metrics], tuple]) -> list[Ranked]:
    ordered = sorted(rows, key=lambda m: (key(m), -m.participant_id), reverse=True)
    out: list[Ranked] = []
    for i, m in enumerate(ordered):
        tied = out and key(out[-1].metrics) == key(m)
        out.append(Ranked(out[-1].rank if tied else i + 1, m))
    return out


def rank_by_sum(rows: Iterable[Metrics]) -> list[Ranked]:
    return _rank(rows, lambda m: (m.sum_return,))


def rank_by_wins(rows: Iterable[Metrics]) -> list[Ranked]:
    """Most wins first; tiebreak by sum of weekly %."""
    return _rank(rows, lambda m: (m.wins, m.sum_return))


def rank_by_picks_value(rows: Iterable[Metrics]) -> list[Ranked]:
    return _rank(rows, lambda m: (m.picks_value,))
