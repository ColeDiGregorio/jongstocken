from decimal import Decimal as Dec

import pytest

from app.domain.missed_pick_rule import MissedPickPenalty, missed_pick_penalty


@pytest.mark.parametrize(
    ("submitted", "expected"),
    [
        ({1: "0.05", 2: "-0.02", 3: "0.01"}, ("-0.02", 2)),
        ({1: "0.05", 3: "0.07"}, ("0.05", 1)),  # worst can still be a gain
        ({2: "-0.10"}, ("-0.10", 2)),
        ({3: "-0.04", 2: "-0.04"}, ("-0.04", 2)),  # tie for worst: lowest id credited
    ],
)
def test_missed_gets_worst_submitted_return(submitted, expected):
    r, credited_from = expected
    assert missed_pick_penalty({k: Dec(v) for k, v in submitted.items()}) == MissedPickPenalty(
        effective_return=Dec(r), credited_from=credited_from, missed_can_win=False
    )


def test_nobody_submitted_is_void():
    assert missed_pick_penalty({}) is None
