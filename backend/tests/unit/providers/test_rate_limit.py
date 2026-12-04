import pytest

from app.providers.base import RateLimitedError
from app.providers.rate_limit import DAY, HOUR, RateLimiter


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_hourly_cap_then_frees_up_after_an_hour():
    clock = Clock()
    limiter = RateLimiter(hourly_cap=3, daily_cap=100, clock=clock)
    for _ in range(3):
        limiter.acquire()
    with pytest.raises(RateLimitedError, match="hourly") as exc:
        limiter.acquire()
    assert exc.value.retry_after == pytest.approx(HOUR)

    clock.now = HOUR - 1
    with pytest.raises(RateLimitedError):
        limiter.acquire()
    clock.now = HOUR + 0.001
    limiter.acquire()
    assert limiter.used() == (1, 4)


def test_daily_cap_across_hours():
    clock = Clock()
    limiter = RateLimiter(hourly_cap=2, daily_cap=5, clock=clock)
    for hour, calls in [(0, 2), (1, 2), (2, 1)]:
        clock.now = hour * HOUR + 1
        for _ in range(calls):
            limiter.acquire()
    assert limiter.used()[1] == 5
    clock.now = 4 * HOUR
    with pytest.raises(RateLimitedError, match="daily"):
        limiter.acquire()
    clock.now = DAY + 2
    limiter.acquire()


def test_refused_requests_are_not_counted():
    clock = Clock()
    limiter = RateLimiter(hourly_cap=1, daily_cap=10, clock=clock)
    limiter.acquire()
    for _ in range(5):
        with pytest.raises(RateLimitedError):
            limiter.acquire()
    assert limiter.used() == (1, 1)


def test_default_caps_from_settings():
    from app.config import Settings

    s = Settings(_env_file=None)
    assert (s.tiingo_hourly_cap, s.tiingo_daily_cap) == (40, 900)
