"""The Wheel page's slot machine (context/WHEEL_PLAN.md W4): a stock pulled just for fun, and
a handful of tickers to show on the reels while they spin.

Display only: a pull is never stored, never touches a week, the Wheel's own spin or anyone's
pick, and makes no provider call. It draws from the same pool as the Wheel's spin (every
stock the players can pick), all equally likely, with the same pure `spin`.
"""

from dataclasses import dataclass
from datetime import datetime
from random import Random

from sqlalchemy.orm import Session

from app.db import repositories as repo
from app.db.models import Participant, Security
from app.domain.wheel import EmptyPoolError, spin
from app.services import wheel as wheel_svc
from app.services.errors import ConflictError, NotFoundError
from app.services.prices import current_security
from app.services.weeks import current_week

REEL_MAX = 60


@dataclass(frozen=True)
class Pull:
    security: Security
    pool_size: int
    taken_by: Participant | None  # someone already picked it for the week taking picks


def _taken_by(session: Session, security: Security, now: datetime) -> Participant | None:
    try:
        week = current_week(session, now)
    except NotFoundError:
        return None
    for pick in repo.list_picks(session, week.id):
        picked = session.get_one(Security, pick.security_id)
        if security.id in (picked.id, current_security(session, picked).id):
            return session.get_one(Participant, pick.participant_id)
    return None


def pull(session: Session, now: datetime, rng: Random | None = None) -> Pull:
    """One random stock from everything the players can pick. 409 `empty_pool` if none."""
    pool = repo.active_security_ids(session)
    try:
        security_id = spin(pool, rng or wheel_svc.RNG)
    except EmptyPoolError:
        raise ConflictError("empty_pool", "There are no stocks to pull from yet.") from None
    security = session.get_one(Security, security_id)
    return Pull(security, len(pool), _taken_by(session, security, now))


@dataclass(frozen=True)
class Reel:
    pool_size: int
    tickers: list[str]


def reel(session: Session, n: int, rng: Random | None = None) -> Reel:
    """Up to `n` (at most REEL_MAX) distinct random tickers from the pool, for decoration."""
    pool = list(repo.active_security_ids(session))
    ids = (rng or wheel_svc.RNG).sample(pool, min(max(n, 0), REEL_MAX, len(pool)))
    return Reel(len(pool), [session.get_one(Security, i).ticker for i in ids])
