"""Run one job in its own transaction: commit on success, roll back on error.

Every job is a service function `(session, provider, now) -> result`, where the result is
None when the job had nothing to do at `now` (e.g. not a trading day). Jobs are idempotent,
so running one again, or late, is always safe.
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.db.session import get_engine
from app.providers import get_provider
from app.providers.base import PriceProvider
from app.services.fetching import fetch_prices, reconcile
from app.services.kalshi_settle import settle_kalshi
from app.services.lifecycle import lock_due_weeks
from app.services.live import snapshot_live
from app.services.results import finalize_due_weeks
from app.services.wheel import score_wheel, spin_due_weeks
from app.services.wildcard import draw_due_weeks, finnhub_configured, score_due_weeks

log = logging.getLogger("jobs")

Job = Callable[[Session, PriceProvider, datetime], Any]

JOBS: dict[str, Job] = {
    "snapshot_live": snapshot_live,
    "lock_week": lambda session, _provider, now: lock_due_weeks(session, now),
    "fetch_prices": fetch_prices,
    "reconcile": reconcile,
    "finalize_week": finalize_due_weeks,
    "spin_wheel": lambda session, provider, now: spin_due_weeks(session, provider, now),
    "score_wheel": score_wheel,
    "draw_wildcard": lambda session, _provider, now: draw_due_weeks(
        session, now, finnhub=finnhub_configured()
    ),
    "score_wildcard": score_due_weeks,
    # The Kalshi section (context/KALSHI_PLAN.md K2): its own clients, never the provider.
    "settle_kalshi": lambda session, _provider, now: settle_kalshi(session, now),
}


def run_job(
    name: str,
    *,
    session: Session | None = None,
    provider: PriceProvider | None = None,
    now: datetime | None = None,
) -> Any:
    """Run job `name` now (or at `now`). Tests pass their own session and provider."""
    job = JOBS[name]
    now = now or datetime.now(UTC)
    provider = provider or get_provider()
    own = session is None
    session = session or Session(get_engine(), expire_on_commit=False)
    try:
        result = job(session, provider, now)
        session.commit()
    except Exception:
        session.rollback()
        log.exception("%s failed", name)
        raise
    finally:
        if own:
            session.close()
    if result is None:
        log.info("%s: nothing to do now", name)
    else:
        log.info("%s: %s", name, result)
    return result
