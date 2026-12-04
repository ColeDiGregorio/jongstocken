"""Monthly and overall metrics, hand-checked.

Players 1 Cole, 2 Jon, 3 Aditya. Four weeks:

| week | month   | Cole  | Jon   | Aditya          | winners     |
| 10   | 2026-11 | +5%   | +2%   | −1%             | Cole        |
| 11   | 2026-12 | −3%   | +4%   | +4%             | Jon, Aditya |
| 12   | 2026-12 | void (nobody picked)                            |
| 13   | 2026-12 | +1%   | −2%   | missed → −2%    | Cole        |
"""

from decimal import Decimal as Dec

import pytest

from app.domain.standings import (
    ScoredWeek,
    metrics,
    monthly_metrics,
    rank_by_picks_value,
    rank_by_sum,
    rank_by_wins,
)

PLAYERS = [1, 2, 3]


def week(week_id, month, returns, winners, void=False):
    return ScoredWeek(
        week_id, month, void, {pid: Dec(r) for pid, r in returns.items()}, frozenset(winners)
    )


WEEKS = [
    week(10, "2026-11", {1: "0.05", 2: "0.02", 3: "-0.01"}, {1}),
    week(11, "2026-12", {1: "-0.03", 2: "0.04", 3: "0.04"}, {2, 3}),
    week(12, "2026-12", {}, set(), void=True),
    week(13, "2026-12", {1: "0.01", 2: "-0.02", 3: "-0.02"}, {1}),
]

# Value of each $1 now (overall). Aditya's week-13 $1 is credited in Jon's pick (the worst).
NOW_VALUES = {
    (10, 1): Dec("1.10"), (10, 2): Dec("0.95"), (10, 3): Dec("1.00"),
    (11, 1): Dec("0.97"), (11, 2): Dec("1.08"), (11, 3): Dec("1.02"),
    (13, 1): Dec("1.01"), (13, 2): Dec("0.98"), (13, 3): Dec("0.98"),
}  # fmt: skip

# Value of each December $1 at December's month end.
DEC_END_VALUES = {
    (11, 1): Dec("0.96"), (11, 2): Dec("1.06"), (11, 3): Dec("1.03"),
    (13, 1): Dec("1.02"), (13, 2): Dec("0.99"), (13, 3): Dec("0.99"),
}  # fmt: skip


def table(rows):
    return {
        pid: (m.weeks, m.sum_return, m.wins, m.picks_value, m.dollars_in) for pid, m in rows.items()
    }


def test_overall():
    # Cole: 0.05 − 0.03 + 0.01 = 0.03, 2 wins, 1.10 + 0.97 + 1.01 = 3.08 for $3
    # Jon: 0.02 + 0.04 − 0.02 = 0.04, 1 win, 0.95 + 1.08 + 0.98 = 3.01
    # Aditya: −0.01 + 0.04 − 0.02 = 0.01, 1 win, 1.00 + 1.02 + 0.98 = 3.00
    assert table(metrics(PLAYERS, WEEKS, NOW_VALUES)) == {
        1: (3, Dec("0.03"), 2, Dec("3.08"), Dec(3)),
        2: (3, Dec("0.04"), 1, Dec("3.01"), Dec(3)),
        3: (3, Dec("0.01"), 1, Dec("3.00"), Dec(3)),
    }


def test_overall_rankings():
    rows = metrics(PLAYERS, WEEKS, NOW_VALUES).values()
    ranked = lambda r: [(x.rank, x.metrics.participant_id) for x in r]  # noqa: E731
    assert ranked(rank_by_sum(rows)) == [(1, 2), (2, 1), (3, 3)]
    # Cole has the most wins; Jon and Aditya have one each, Jon ahead on sum of %.
    assert ranked(rank_by_wins(rows)) == [(1, 1), (2, 2), (3, 3)]
    assert ranked(rank_by_picks_value(rows)) == [(1, 1), (2, 2), (3, 3)]
    assert next(iter(rank_by_picks_value(rows))).metrics.picks_gain == Dec("0.08")


def test_december():
    # Cole: −0.03 + 0.01 = −0.02, 1 win, 0.96 + 1.02 = 1.98
    # Jon: 0.04 − 0.02 = 0.02, 1 win, 1.06 + 0.99 = 2.05
    # Aditya: 0.04 − 0.02 = 0.02, 1 win, 1.03 + 0.99 = 2.02
    rows = monthly_metrics(PLAYERS, WEEKS, "2026-12", DEC_END_VALUES)
    assert table(rows) == {
        1: (2, Dec("-0.02"), 1, Dec("1.98"), Dec(2)),
        2: (2, Dec("0.02"), 1, Dec("2.05"), Dec(2)),
        3: (2, Dec("0.02"), 1, Dec("2.02"), Dec(2)),
    }
    ranked = lambda r: [(x.rank, x.metrics.participant_id) for x in r]  # noqa: E731
    # Jon and Aditya tie on sum (shared rank 1); on wins all have 1, sum breaks it.
    assert ranked(rank_by_sum(rows.values())) == [(1, 2), (1, 3), (3, 1)]
    assert ranked(rank_by_wins(rows.values())) == [(1, 2), (1, 3), (3, 1)]
    assert ranked(rank_by_picks_value(rows.values())) == [(1, 2), (2, 3), (3, 1)]


def test_november_only_counts_weeks_ending_in_november():
    rows = monthly_metrics(PLAYERS, WEEKS, "2026-11", NOW_VALUES)
    assert table(rows)[1] == (1, Dec("0.05"), 1, Dec("1.10"), Dec(1))


def test_month_without_weeks_is_all_zero():
    rows = monthly_metrics(PLAYERS, WEEKS, "2027-01", {})
    assert all(v == (0, Dec(0), 0, Dec(0), Dec(0)) for v in table(rows).values())


def test_void_weeks_count_for_nothing():
    only_void = [week(12, "2026-12", {}, set(), void=True)]
    assert all(m.weeks == 0 for m in metrics(PLAYERS, only_void, {}).values())


def test_missing_pick_value_is_an_error():
    with pytest.raises(KeyError, match="week 13, player 3"):
        metrics(PLAYERS, WEEKS, {k: v for k, v in NOW_VALUES.items() if k != (13, 3)})
