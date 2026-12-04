"""Who wins a week (context/PLAN.md: "The highest r wins the week. Ties share the win.").

Swappable: change this one function to change how ties are handled. Pure.
"""

from collections.abc import Mapping
from decimal import Decimal


def week_winners(contenders: Mapping[int, Decimal]) -> frozenset[int]:
    """Participant ids that win, from the returns of everyone allowed to win.
    Shared win: everyone tied on the highest return wins."""
    if not contenders:
        return frozenset()
    best = max(contenders.values())
    return frozenset(pid for pid, r in contenders.items() if r == best)
