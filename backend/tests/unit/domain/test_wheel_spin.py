"""domain/wheel.py: the spin is a fair draw from the pool, reproducible with a seed."""

from collections import Counter
from random import Random

import pytest

from app.domain.wheel import EmptyPoolError, spin


def test_same_seed_same_stock_whatever_the_pool_order():
    assert spin([5, 3, 9, 1], Random(7)) == spin({9, 1, 5, 3}, Random(7))


def test_only_lands_in_the_pool():
    rng = Random(1)
    assert {spin([4, 8, 15], rng) for _ in range(200)} == {4, 8, 15}


def test_every_stock_about_equally_likely():
    rng = Random(42)
    counts = Counter(spin(range(10), rng) for _ in range(10_000))
    assert set(counts) == set(range(10))
    assert all(800 < n < 1200 for n in counts.values())  # 1,000 each expected


def test_single_stock_pool():
    assert spin([42], Random()) == 42


def test_empty_pool():
    with pytest.raises(EmptyPoolError):
        spin([], Random())
