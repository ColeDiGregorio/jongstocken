"""The Wheel (context/WHEEL_PLAN.md): a benchmark that "picks" a random stock each week.
Pure: the caller passes the pool and the source of randomness.

The worker passes `secrets.SystemRandom()` (the OS's randomness, unseeded, so nobody can
predict a spin); tests pass a seeded `random.Random`.
"""

from collections.abc import Collection
from random import Random


class EmptyPoolError(ValueError):
    """Nothing left to spin from."""


def spin(pool: Collection[int], rng: Random) -> int:
    """One security id from `pool`, each equally likely. The pool is sorted first, so the
    same seed always lands on the same stock whatever order the pool came in."""
    if not pool:
        raise EmptyPoolError("no stock to spin from")
    return rng.choice(sorted(pool))
