"""The worker container: runs the jobs on their schedule (context/PLAN.md, "Jobs").

All times America/New_York. Each job checks for itself whether it has anything to do
(trading day, market hours, a week due), so holidays and early closes need no special
schedule here, and a job that runs late or twice changes nothing.

| Job           | Runs                                          |
| ------------- | --------------------------------------------- |
| snapshot_live | every 15 min, 9:00 AM-4:00 PM, Mon-Fri        |
| lock_week     | 1:00 PM and 4:00 PM, Mon-Fri (early or normal close) |
| fetch_prices  | 6:00 PM, then batches at 7:30-10:30 PM, Mon-Fri |
| reconcile     | 6:30 PM, Mon-Fri                              |
| finalize_week | every hour on the hour (acts from 7:00 PM on a week's last day) |
| spin_wheel    | every hour at :05 (acts on a locked week the Wheel hasn't spun) |
| score_wheel   | every hour at :10 (acts once the week is final)               |
| draw_wildcard | every hour at :05 (acts on a week taking picks without a rule) |
| score_wildcard| every hour at :15 (acts once the week is final)               |
| settle_kalshi | every hour at :20 (Kalshi results and the NBA on-time check)  |

spin_wheel and draw_wildcard at :05 run just after each lock (1:00 PM or 4:00 PM). On start,
lock_week, finalize_week, spin_wheel, score_wheel, draw_wildcard, score_wildcard and
settle_kalshi run once to catch up on anything missed while down. The Wildcard's and Kalshi's
jobs are separate, so the game's lock and finalize never wait for them
(context/WILDCARD_PLAN.md WC-D12, WC-D14; context/KALSHI_PLAN.md KX-D8).

Run: python -m app.jobs.worker
"""

import contextlib
import logging

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import get_settings
from app.domain.calendar import EASTERN
from app.jobs.runner import run_job
from app.startup_check import check

log = logging.getLogger("worker")

SCHEDULE: dict[str, list[dict]] = {
    "snapshot_live": [dict(day_of_week="mon-fri", hour="9-16", minute="*/15")],
    "lock_week": [dict(day_of_week="mon-fri", hour="13,16", minute=0)],
    "fetch_prices": [
        dict(day_of_week="mon-fri", hour=18, minute=0),
        dict(day_of_week="mon-fri", hour="19-22", minute=30),
    ],
    "reconcile": [dict(day_of_week="mon-fri", hour=18, minute=30)],
    "finalize_week": [dict(minute=0)],
    "spin_wheel": [dict(minute=5)],
    "score_wheel": [dict(minute=10)],
    "draw_wildcard": [dict(minute=5)],
    "score_wildcard": [dict(minute=15)],
    "settle_kalshi": [dict(minute=20)],
}

CATCH_UP = (
    "lock_week",
    "finalize_week",
    "spin_wheel",
    "score_wheel",
    "draw_wildcard",
    "score_wildcard",
    "settle_kalshi",
)


def _safe(name: str) -> None:
    with contextlib.suppress(Exception):  # logged by run_job; keep the scheduler running
        run_job(name)


def build_scheduler() -> BlockingScheduler:
    scheduler = BlockingScheduler(
        timezone=EASTERN,
        job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 15 * 60},
    )
    for name, triggers in SCHEDULE.items():
        for i, fields in enumerate(triggers):
            scheduler.add_job(
                _safe,
                CronTrigger(timezone=EASTERN, **fields),
                args=[name],
                id=f"{name}-{i}",
                name=name,
            )
    return scheduler


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    logging.getLogger("apscheduler").setLevel(logging.WARNING)
    if not check(get_settings()):
        raise SystemExit(1)
    for name in CATCH_UP:
        _safe(name)
    scheduler = build_scheduler()
    for job in scheduler.get_jobs():
        log.info("scheduled %s: %s", job.name, job.trigger)
    scheduler.start()


if __name__ == "__main__":
    main()
