from datetime import UTC, date, datetime, time, timedelta

import pytest

from app.domain.calendar import (
    EASTERN,
    OutsideCalendarError,
    anchor_for,
    is_market_open,
    is_trading_day,
    last_closed_session,
    next_week,
    previous_week,
    running_week,
    session_close,
    session_open,
    trading_days,
    week_containing,
    week_for_anchor,
    week_open_for_picks,
)


def et(y, m, d, hh, mm=0) -> datetime:
    return datetime(y, m, d, hh, mm, tzinfo=EASTERN)


def D(s: str) -> date:  # noqa: N802
    return date.fromisoformat(s)


# anchor, start, end, lock (ET), month_key, number of trading days
WEEKS = [
    pytest.param(
        "2026-12-08",
        "2026-12-08",
        "2026-12-14",
        et(2026, 12, 7, 16),
        "2026-12",
        5,
        id="normal week: Tue open to Mon close, lock Mon 4pm",
    ),
    pytest.param(
        "2027-01-12",
        "2027-01-12",
        "2027-01-15",
        et(2027, 1, 11, 16),
        "2027-01",
        4,
        id="MLK Day: week before ends Friday",
    ),
    pytest.param(
        "2027-01-19",
        "2027-01-19",
        "2027-01-25",
        et(2027, 1, 15, 16),
        "2027-01",
        5,
        id="MLK Day: week after locks Friday close",
    ),
    pytest.param(
        "2026-11-24",
        "2026-11-24",
        "2026-11-30",
        et(2026, 11, 23, 16),
        "2026-11",
        4,
        id="Thanksgiving week: Thursday skipped",
    ),
    pytest.param(
        "2026-09-29",
        "2026-09-29",
        "2026-10-05",
        et(2026, 9, 28, 16),
        "2026-10",
        5,
        id="week crossing months counts in the month it ends",
    ),
    pytest.param(
        "2025-08-26",
        "2025-08-26",
        "2025-08-29",
        et(2025, 8, 25, 16),
        "2025-08",
        4,
        id="Labor Day pulls the end back into the earlier month",
    ),
    pytest.param(
        "2028-07-04",
        "2028-07-05",
        "2028-07-10",
        et(2028, 7, 3, 13),
        "2028-07",
        4,
        id="Tuesday holiday: starts Wednesday, locks at Monday's 1pm early close",
    ),
    pytest.param(
        "2029-12-25",
        "2029-12-26",
        "2029-12-31",
        et(2029, 12, 24, 13),
        "2029-12",
        4,
        id="Christmas Tuesday: locks at Christmas Eve 1pm early close",
    ),
    pytest.param(
        "2027-03-23",
        "2027-03-23",
        "2027-03-29",
        et(2027, 3, 22, 16),
        "2027-03",
        4,
        id="Good Friday: mid-week holiday just drops the day",
    ),
]


@pytest.mark.parametrize(("anchor", "start", "end", "lock", "month_key", "n_days"), WEEKS)
def test_week_edges(anchor, start, end, lock, month_key, n_days):
    week = week_for_anchor(D(anchor))
    assert week.start_date == D(start)
    assert week.end_date == D(end)
    assert week.lock_at == lock
    assert week.lock_at.utcoffset() == timedelta(0), "lock_at is stored in UTC"
    assert week.month_key == month_key
    assert len(week.trading_days) == n_days
    assert week.trading_days[0] == week.start_date
    assert week.trading_days[-1] == week.end_date


def test_thanksgiving_week_detail():
    week = week_for_anchor(D("2026-11-24"))
    assert week.trading_days == (D("2026-11-24"), D("2026-11-25"), D("2026-11-27"), D("2026-11-30"))
    assert not is_trading_day(D("2026-11-26"))
    # Black Friday is an early close; the week still ends Monday at 4pm.
    assert session_close(D("2026-11-27")) == et(2026, 11, 27, 13)
    assert week.end_at == et(2026, 11, 30, 16)


def test_start_and_end_moments():
    week = week_for_anchor(D("2026-12-08"))
    assert week.start_at == et(2026, 12, 8, 9, 30)
    assert week.end_at == et(2026, 12, 14, 16)


def test_lock_follows_daylight_saving():
    summer = week_for_anchor(D("2026-07-14"))
    winter = week_for_anchor(D("2026-12-08"))
    assert summer.lock_at.astimezone(UTC).time() == time(20, 0)
    assert winter.lock_at.astimezone(UTC).time() == time(21, 0)


def test_weeks_chain_without_gaps_or_overlaps():
    """2026–2030: every session belongs to exactly one week, and each lock is the
    previous week's final close."""
    week = week_for_anchor(D("2026-01-06"))
    seen: list[date] = []
    while week.anchor < D("2030-12-31"):
        nxt = next_week(week)
        assert nxt.lock_at == session_close(week.end_date)
        assert week.end_date < nxt.start_date
        assert week.lock_at < week.start_at < week.end_at <= nxt.lock_at
        seen.extend(week.trading_days)
        week = nxt
    assert seen == list(trading_days(D("2026-01-06"), seen[-1]))


@pytest.mark.parametrize(
    ("day", "anchor"),
    [
        ("2026-12-08", "2026-12-08"),  # Tue
        ("2026-12-09", "2026-12-08"),  # Wed
        ("2026-12-12", "2026-12-08"),  # Sat
        ("2026-12-14", "2026-12-08"),  # Mon
        ("2026-12-15", "2026-12-15"),  # next Tue
    ],
)
def test_anchor_for(day, anchor):
    assert anchor_for(D(day)) == D(anchor)
    assert week_containing(D(day)).anchor == D(anchor)


@pytest.mark.parametrize(
    ("at", "open_anchor", "running_anchor"),
    [
        pytest.param(et(2026, 12, 9, 12), "2026-12-15", "2026-12-08", id="midweek"),
        pytest.param(et(2026, 12, 14, 15, 59), "2026-12-15", "2026-12-08", id="1 min before lock"),
        pytest.param(et(2026, 12, 14, 16), "2026-12-22", "2026-12-15", id="exactly at lock"),
        pytest.param(et(2026, 12, 15, 9), "2026-12-22", "2026-12-15", id="locked, pre-open"),
        pytest.param(et(2027, 1, 15, 15, 59), "2027-01-19", "2027-01-12", id="MLK Fri pre-close"),
        pytest.param(et(2027, 1, 15, 16), "2027-01-26", "2027-01-19", id="MLK Friday at close"),
        pytest.param(et(2027, 1, 18, 12), "2027-01-26", "2027-01-19", id="on MLK Day"),
        pytest.param(et(2028, 7, 3, 12, 59), "2028-07-04", "2028-06-27", id="before 1pm lock"),
        pytest.param(et(2028, 7, 3, 13), "2028-07-11", "2028-07-04", id="at 1pm lock"),
    ],
)
def test_week_open_for_picks_and_running_week(at, open_anchor, running_anchor):
    assert week_open_for_picks(at).anchor == D(open_anchor)
    assert running_week(at).anchor == D(running_anchor)
    # The same moment given in UTC gives the same answer.
    assert week_open_for_picks(at.astimezone(UTC)).anchor == D(open_anchor)


def test_previous_and_next_week_are_inverse():
    week = week_for_anchor(D("2027-01-19"))
    assert previous_week(next_week(week)) == week


def test_session_open_is_930_et():
    assert session_open(D("2026-12-08")) == et(2026, 12, 8, 9, 30)


def test_rejects_non_tuesday_anchor():
    with pytest.raises(ValueError, match="Tuesday"):
        week_for_anchor(D("2026-12-07"))


def test_rejects_naive_datetime():
    with pytest.raises(ValueError, match="timezone-aware"):
        week_open_for_picks(datetime(2026, 12, 9, 12))


def test_rejects_dates_outside_calendar():
    with pytest.raises(OutsideCalendarError):
        week_for_anchor(D("2045-01-03"))


# --- last closed session / market hours (phase 7 jobs) -------------------------------------


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (et(2026, 12, 3, 15, 59), date(2026, 12, 2)),  # Thu before the close
        (et(2026, 12, 3, 16, 0), date(2026, 12, 3)),  # at the close
        (et(2026, 12, 5, 12), date(2026, 12, 4)),  # Saturday → Friday
        (et(2026, 12, 7, 9), date(2026, 12, 4)),  # Monday morning → Friday
        (et(2026, 11, 27, 13, 0), date(2026, 11, 27)),  # day after Thanksgiving, 1 PM close
        (et(2026, 11, 26, 18), date(2026, 11, 25)),  # Thanksgiving Day itself
    ],
)
def test_last_closed_session(moment, expected):
    assert last_closed_session(moment) == expected


@pytest.mark.parametrize(
    ("moment", "is_open"),
    [
        (et(2026, 12, 3, 9, 29), False),
        (et(2026, 12, 3, 9, 30), True),
        (et(2026, 12, 3, 16, 0), True),
        (et(2026, 12, 3, 16, 1), False),
        (et(2026, 11, 27, 13, 30), False),  # early close
        (et(2026, 12, 5, 12), False),  # Saturday
    ],
)
def test_is_market_open(moment, is_open):
    assert is_market_open(moment) is is_open


def test_job_helpers_need_aware_times():
    with pytest.raises(ValueError):
        last_closed_session(datetime(2026, 12, 3, 12))
    with pytest.raises(ValueError):
        is_market_open(datetime(2026, 12, 3, 12))
