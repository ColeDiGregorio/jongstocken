"""Wildcard and Regular points (context/WILDCARD_PLAN.md WC-D3–WC-D5, WC-D11, WC-D20),
hand-checked."""

from decimal import Decimal

import pytest

from app.domain.wildcard_points import (
    RegularWeek,
    WildcardWeek,
    places,
    regular_points,
    regular_season,
    shared_ranks,
    wildcard_points,
    wildcard_season,
)

COLE, JON, ADITYA = 1, 2, 3


def d(text: str) -> Decimal:
    return Decimal(text)


def test_places_share_the_higher_place():
    assert places({1: d("0.05"), 2: d("0.01"), 3: d("-0.02")}) == {1: 1, 2: 2, 3: 3}
    assert places({1: d("0.05"), 2: d("0.05"), 3: d("-0.02")}) == {1: 1, 2: 1, 3: 3}
    assert places({1: d("0.05"), 2: d("0.01"), 3: d("0.01")}) == {1: 1, 2: 2, 3: 2}


# --- Wildcard -------------------------------------------------------------------------------


def test_three_entrants_first_doubles_middle_breaks_even_last_loses():
    returns = {COLE: d("0.04"), JON: d("0.01"), ADITYA: d("-0.03")}
    assert wildcard_points(returns, {COLE: 5, JON: 3, ADITYA: 2}) == {COLE: 5, JON: 0, ADITYA: -2}


def test_two_entrants_first_wins_second_loses():
    returns = {COLE: d("0.01"), JON: d("0.02")}
    assert wildcard_points(returns, {COLE: 4, JON: 1}) == {COLE: -4, JON: 1}


def test_one_entrant_scores_nothing():
    assert wildcard_points({COLE: d("0.10")}, {COLE: 5}) == {COLE: 0}
    assert wildcard_points({}, {}) == {}


def test_tie_for_first_both_win_the_other_is_last():
    returns = {COLE: d("0.03"), JON: d("0.03"), ADITYA: d("0.01")}
    assert wildcard_points(returns, {COLE: 2, JON: 5, ADITYA: 4}) == {COLE: 2, JON: 5, ADITYA: -4}


def test_tie_for_second_of_three_is_not_last():
    returns = {COLE: d("0.03"), JON: d("0.01"), ADITYA: d("0.01")}
    assert wildcard_points(returns, {COLE: 1, JON: 5, ADITYA: 5}) == {COLE: 1, JON: 0, ADITYA: 0}


def test_everyone_tied_everyone_wins():
    returns = {COLE: d("0"), JON: d("0"), ADITYA: d("0")}
    assert wildcard_points(returns, {COLE: 1, JON: 2, ADITYA: 3}) == {COLE: 1, JON: 2, ADITYA: 3}


def test_a_zero_wager_still_takes_a_place():
    # Aditya wagers 0 and finishes last: he loses nothing, and Jon (2nd) loses nothing either.
    returns = {COLE: d("0.04"), JON: d("0.01"), ADITYA: d("-0.03")}
    assert wildcard_points(returns, {COLE: 3, JON: 5, ADITYA: 0}) == {COLE: 3, JON: 0, ADITYA: 0}


def test_wager_out_of_range():
    with pytest.raises(ValueError):
        wildcard_points({COLE: d("0.1"), JON: d("0")}, {COLE: 6, JON: 0})


# --- Regular --------------------------------------------------------------------------------


def test_regular_points_by_place():
    returns = {COLE: d("0.02"), JON: d("0.05"), ADITYA: d("-0.01")}
    assert regular_points(returns, [COLE, JON, ADITYA]) == {COLE: 3, JON: 5, ADITYA: 1}


def test_regular_missed_pick_scores_zero_below_third():
    returns = {COLE: d("0.02"), JON: d("0.05")}
    assert regular_points(returns, [COLE, JON, ADITYA]) == {COLE: 3, JON: 5, ADITYA: 0}


def test_regular_tie_for_first():
    returns = {COLE: d("0.05"), JON: d("0.05"), ADITYA: d("0.01")}
    assert regular_points(returns, [COLE, JON, ADITYA]) == {COLE: 5, JON: 5, ADITYA: 1}


def test_regular_void_week():
    assert regular_points({}, [COLE, JON, ADITYA]) == {COLE: 0, JON: 0, ADITYA: 0}


# --- seasons --------------------------------------------------------------------------------


def test_shared_ranks():
    assert shared_ranks({COLE: 7, JON: 7, ADITYA: 2}) == {COLE: 1, JON: 1, ADITYA: 3}


def test_wildcard_season():
    weeks = [
        # Cole +5, Jon 0, Aditya −2
        WildcardWeek(1, {COLE: d("0.04"), JON: d("0.01"), ADITYA: d("-0.03")},
                     {COLE: 5, JON: 3, ADITYA: 2}),
        # Jon +1, Aditya −4 (Cole not entered)
        WildcardWeek(2, {JON: d("0.02"), ADITYA: d("0.01")}, {JON: 1, ADITYA: 4}),
        # one entrant: 0
        WildcardWeek(3, {ADITYA: d("0.09")}, {ADITYA: 5}),
    ]  # fmt: skip
    rows = wildcard_season([COLE, JON, ADITYA], weeks)
    assert [(r.participant_id, r.rank, r.points, r.entries, r.wins, r.wagered) for r in rows] == [
        (COLE, 1, 5, 1, 1, 5),
        (JON, 2, 1, 2, 1, 4),
        (ADITYA, 3, -6, 3, 0, 11),
    ]


def test_regular_season_ties_share_a_rank_and_void_weeks_count_for_nothing():
    weeks = [
        RegularWeek(1, False, {COLE: d("0.05"), JON: d("0.01"), ADITYA: d("-0.01")}),  # 5 3 1
        RegularWeek(2, False, {JON: d("0.04"), ADITYA: d("0.02")}),  # Cole missed: 0 5 3
        RegularWeek(3, True, {}),
    ]
    rows = regular_season([COLE, JON, ADITYA], weeks)
    assert [(r.participant_id, r.rank, r.points, r.wins, r.weeks) for r in rows] == [
        (JON, 1, 8, 1, 2),
        (COLE, 2, 5, 1, 2),
        (ADITYA, 3, 4, 0, 2),
    ]
