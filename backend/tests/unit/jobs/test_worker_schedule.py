"""The worker's schedule (context/PLAN.md, "Jobs"). Nothing is run; only triggers checked."""

from datetime import datetime

from app.domain.calendar import EASTERN
from app.jobs.runner import JOBS
from app.jobs.worker import build_scheduler


def et(month, day, hh, mm=0) -> datetime:
    return datetime(2026, month, day, hh, mm, tzinfo=EASTERN)


def fire_times(scheduler, name, start, count=6):
    """The next `count` fire times of job `name` after `start`, in ET."""
    times = []
    for job in scheduler.get_jobs():
        if job.name != name:
            continue
        t = start
        for _ in range(count):
            t = job.trigger.get_next_fire_time(None, t)
            times.append(t)
            t = t.replace(second=1)
    return sorted({t.astimezone(EASTERN).strftime("%a %H:%M") for t in times})


def test_every_job_is_scheduled():
    assert {job.name for job in build_scheduler().get_jobs()} == set(JOBS)


def test_times_in_eastern():
    s = build_scheduler()
    thu = et(12, 3, 0)
    assert fire_times(s, "lock_week", thu, 2) == ["Thu 13:00", "Thu 16:00"]
    assert fire_times(s, "reconcile", thu, 1) == ["Thu 18:30"]
    assert fire_times(s, "fetch_prices", thu, 1) == ["Thu 18:00", "Thu 19:30"]
    assert fire_times(s, "snapshot_live", et(12, 3, 9), 3) == [
        "Thu 09:00",
        "Thu 09:15",
        "Thu 09:30",
    ]
    assert fire_times(s, "finalize_week", et(12, 5, 18, 30), 1) == ["Sat 19:00"]  # hourly


def test_weekday_jobs_skip_the_weekend():
    s = build_scheduler()
    friday_night = et(12, 4, 23)
    assert fire_times(s, "reconcile", friday_night, 1) == ["Mon 18:30"]
