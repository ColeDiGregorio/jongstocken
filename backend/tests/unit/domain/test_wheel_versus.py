"""domain/wheel.py: each player's week against the Wheel, and the record over many weeks.
The Wheel never wins or ranks; this is only a comparison (WHEEL_PLAN W-D1)."""

from decimal import Decimal

from app.domain.wheel import WheelWeek, scoreboard, versus

D = Decimal


def test_versus():
    assert versus(D("0.05"), D("0.04")) == "beat"
    assert versus(D("-0.10"), D("0.04")) == "lost"
    assert versus(D("0.04000000"), D("0.04")) == "tied"


def test_no_comparison_in_a_void_week_or_without_a_wheel_result():
    assert WheelWeek(1, True, {}, D("0.1")).outcomes() == {}
    assert WheelWeek(1, False, {1: D("0.1")}, None).outcomes() == {}
    assert WheelWeek(1, False, {1: D("0.1"), 2: D("0")}, D("0")).outcomes() == {
        1: "beat",
        2: "tied",
    }


def test_scoreboard_hand_checked():
    # Week 10: 1 beats, 2 ties, 3 loses. Week 11: the Wheel beats everyone.
    # Week 12: void. Week 13: no Wheel result. Week 14: everyone beats its −20%.
    weeks = [
        WheelWeek(10, False, {1: D("0.10"), 2: D("0.05"), 3: D("-0.10")}, D("0.05")),
        WheelWeek(11, False, {1: D("0.05"), 2: D("0.05"), 3: D("0.05")}, D("0.06")),
        WheelWeek(12, True, {}, D("0.50")),
        WheelWeek(13, False, {1: D("-0.30"), 2: D("0.30"), 3: D("0")}, None),
        WheelWeek(14, False, {1: D("0.10"), 2: D("0.08"), 3: D("-0.10")}, D("-0.20")),
    ]
    board = scoreboard([1, 2, 3], weeks)
    assert board.weeks == (10, 11, 14)
    assert board.wheel_sum_return == D("-0.09")
    assert (board.any_beat, board.beat_all) == (2, 1)
    got = {
        r.participant_id: (r.weeks, r.beat, r.lost, r.tied, r.sum_return, r.edge)
        for r in board.records.values()
    }
    assert got == {
        1: (3, 2, 1, 0, D("0.25"), D("0.34")),
        2: (3, 1, 1, 1, D("0.18"), D("0.27")),
        3: (3, 1, 2, 0, D("-0.15"), D("-0.06")),
    }
    assert [r.participant_id for r in board.ranked()] == [1, 2, 3]


def test_a_player_without_a_result_that_week_isnt_compared():
    weeks = [
        WheelWeek(1, False, {1: D("0.1")}, D("0")),
        WheelWeek(2, False, {1: D("0.1"), 2: D("0.2")}, D("0")),
    ]
    board = scoreboard([1, 2], weeks)
    assert (board.records[1].weeks, board.records[2].weeks) == (2, 1)
    assert board.records[2].wheel_sum_return == 0


def test_empty():
    board = scoreboard([1, 2], [])
    assert board.weeks == ()
    assert board.records[1].weeks == 0
    assert board.records[1].edge == 0
