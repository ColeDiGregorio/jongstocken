from decimal import Decimal as Dec

import pytest

from app.domain.tie_rule import week_winners


@pytest.mark.parametrize(
    ("returns", "winners"),
    [
        ({1: "0.05", 2: "0.01", 3: "-0.02"}, {1}),
        ({1: "0.05", 2: "0.05", 3: "-0.02"}, {1, 2}),
        ({1: "0.05", 2: "0.05", 3: "0.05"}, {1, 2, 3}),
        ({1: "-0.30", 2: "-0.31"}, {1}),
        ({1: "0.00000001", 2: "0.00000000"}, {1}),  # one step at stored precision
        ({2: "0.1"}, {2}),
        ({}, set()),
    ],
)
def test_shared_win(returns, winners):
    assert week_winners({k: Dec(v) for k, v in returns.items()}) == winners
