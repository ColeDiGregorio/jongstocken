"""The Wheel (context/WHEEL_PLAN.md): a benchmark that "picks" a random stock each week.
Pure: the caller passes the pool, the source of randomness and the stored returns.

- spin: the draw.
- versus / scoreboard: each player's week against the Wheel's (beat, lost or tied), and
  their record over many weeks. The Wheel never wins a week or ranks (W-D1); this is the
  only place it is compared with the players.

The worker passes `secrets.SystemRandom()` (the OS's randomness, unseeded, so nobody can
predict a spin); tests pass a seeded `random.Random`.
"""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from random import Random
from typing import Literal


class EmptyPoolError(ValueError):
    """Nothing left to spin from."""


def spin(pool: Collection[int], rng: Random) -> int:
    """One security id from `pool`, each equally likely. The pool is sorted first, so the
    same seed always lands on the same stock whatever order the pool came in."""
    if not pool:
        raise EmptyPoolError("no stock to spin from")
    return rng.choice(sorted(pool))


# --- vs the Wheel ---------------------------------------------------------------------------

Outcome = Literal["beat", "lost", "tied"]


def versus(player_return: Decimal, wheel_return: Decimal) -> Outcome:
    """One player's week against the Wheel's, on the stored (8-place) returns. The player's
    return is the effective one, so a missed pick is compared with its penalty."""
    if player_return > wheel_return:
        return "beat"
    if player_return < wheel_return:
        return "lost"
    return "tied"


@dataclass(frozen=True)
class WheelWeek:
    """What a finalized week needs for the comparison."""

    week_id: int
    void: bool
    effective: Mapping[int, Decimal]  # participant id → effective return
    wheel: Decimal | None  # None: no spin, its stock sat the week out, or not scored yet

    @property
    def compared(self) -> bool:
        """A void week and a week without a Wheel result have no comparison."""
        return not self.void and self.wheel is not None

    def outcomes(self) -> dict[int, Outcome]:
        if not self.compared:
            return {}
        assert self.wheel is not None
        return {pid: versus(r, self.wheel) for pid, r in self.effective.items()}


@dataclass(frozen=True)
class VersusRecord:
    participant_id: int
    weeks: int  # weeks compared
    beat: int
    lost: int
    tied: int
    sum_return: Decimal  # the player's effective returns over those weeks
    wheel_sum_return: Decimal  # the Wheel's over the same weeks

    @property
    def edge(self) -> Decimal:
        """How far ahead of the Wheel, in summed weekly %, over the weeks compared."""
        return self.sum_return - self.wheel_sum_return


@dataclass(frozen=True)
class Scoreboard:
    weeks: tuple[int, ...]  # week ids compared
    wheel_sum_return: Decimal  # over every compared week
    records: dict[int, VersusRecord]  # participant id → record
    any_beat: int  # weeks at least one player beat the Wheel
    beat_all: int  # weeks the Wheel beat every player

    def ranked(self) -> list[VersusRecord]:
        """Biggest edge first; ties by participant id."""
        return sorted(self.records.values(), key=lambda r: (-r.edge, r.participant_id))


def scoreboard(participant_ids: Iterable[int], weeks: Iterable[WheelWeek]) -> Scoreboard:
    """Every player's record against the Wheel over the compared weeks. A player without a
    result in a week (not playing yet) isn't compared that week."""
    tally = {pid: [0, 0, 0, 0, Decimal(0), Decimal(0)] for pid in participant_ids}
    compared, wheel_sum, any_beat, beat_all = [], Decimal(0), 0, 0
    for week in weeks:
        outcomes = week.outcomes()
        if not outcomes:
            continue
        assert week.wheel is not None
        compared.append(week.week_id)
        wheel_sum += week.wheel
        any_beat += any(o == "beat" for o in outcomes.values())
        beat_all += all(o == "lost" for o in outcomes.values())
        for pid, outcome in outcomes.items():
            if pid not in tally:
                continue
            t = tally[pid]
            t[0] += 1
            t[{"beat": 1, "lost": 2, "tied": 3}[outcome]] += 1
            t[4] += week.effective[pid]
            t[5] += week.wheel
    records = {
        pid: VersusRecord(pid, t[0], t[1], t[2], t[3], t[4], t[5])  # type: ignore[arg-type]
        for pid, t in tally.items()
    }
    return Scoreboard(tuple(compared), wheel_sum, records, any_beat, beat_all)
