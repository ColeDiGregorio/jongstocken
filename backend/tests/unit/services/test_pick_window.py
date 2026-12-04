"""When a week takes picks: from the previous week's lock up to (not including) its own."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.db.models import Week
from app.domain.calendar import week_for_anchor
from app.services.errors import ConflictError
from app.services.weeks import accepting_picks, check_accepting_picks, picks_open_at


def week(anchor: str, status: str = "open") -> Week:
    span = week_for_anchor(date.fromisoformat(anchor))
    return Week(
        start_date=span.start_date,
        end_date=span.end_date,
        lock_at=span.lock_at,
        month_key=span.month_key,
        status=status,
    )


def code(w: Week, now: datetime) -> str | None:
    try:
        check_accepting_picks(w, now)
    except ConflictError as e:
        return e.code
    return None


ONE_SECOND = timedelta(seconds=1)


def test_normal_week_window():
    w = week("2026-12-08")
    opens = datetime(2026, 11, 30, 21, tzinfo=UTC)
    assert picks_open_at(w) == opens
    assert code(w, opens - ONE_SECOND) == "week_not_open"
    assert code(w, opens) is None
    assert code(w, w.lock_at - ONE_SECOND) is None
    assert code(w, w.lock_at) == "pick_locked"
    assert code(w, w.lock_at + timedelta(days=30)) == "pick_locked"


def test_mlk_day_week_locks_friday():
    # Mon 2027-01-18 is MLK Day: the week starting Tue 01-19 locks Fri 01-15 at 4 PM ET.
    w = week("2027-01-19")
    assert w.lock_at == datetime(2027, 1, 15, 21, tzinfo=UTC)
    assert code(w, datetime(2027, 1, 15, 20, 59, tzinfo=UTC)) is None
    assert code(w, datetime(2027, 1, 18, 15, tzinfo=UTC)) == "pick_locked"  # on the holiday


def test_week_after_mlk_opens_at_its_friday_lock():
    w = week("2027-01-26")
    assert picks_open_at(w) == datetime(2027, 1, 15, 21, tzinfo=UTC)


@pytest.mark.parametrize("status", ["locked", "final", "void"])
def test_not_open_status_is_locked_even_before_lock_time(status):
    w = week("2026-12-08", status)
    assert code(w, datetime(2026, 12, 3, 15, tzinfo=UTC)) == "pick_locked"
    assert accepting_picks(w, datetime(2026, 12, 3, 15, tzinfo=UTC)) is False


def test_lock_message_in_eastern_time():
    w = week("2026-12-08")
    with pytest.raises(ConflictError, match=r"locked at Mon Dec 7, 4:00 PM ET"):
        check_accepting_picks(w, w.lock_at)
