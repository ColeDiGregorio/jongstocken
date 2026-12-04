"""What a missed pick counts as (context/PLAN.md, "Missed pick = a loss").

The missing player gets that week's worst submitted return and can't win the week. In the
picks-value metric they are credited with $1 in that worst pick. If nobody submitted, the
week is void.

Swappable: change this one function to change the penalty. Pure.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class MissedPickPenalty:
    effective_return: Decimal  # the return a missing player is given
    credited_from: int  # whose pick a missing player holds $1 of, for picks value
    missed_can_win: bool = False


def missed_pick_penalty(submitted: Mapping[int, Decimal]) -> MissedPickPenalty | None:
    """From the submitted returns (participant id → r). None means the week is void.

    If several picks tie for worst, the credited pick is the one of the lowest participant
    id, so the choice is stable on every recompute.
    """
    if not submitted:
        return None
    worst = min(submitted.values())
    credited_from = min(pid for pid, r in submitted.items() if r == worst)
    return MissedPickPenalty(effective_return=worst, credited_from=credited_from)
