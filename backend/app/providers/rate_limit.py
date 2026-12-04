"""Caps our own Tiingo use below the free tier (50/hour, 1,000/day): defaults 40 and 900.

Rolling windows (the last 60 minutes, the last 24 hours) are stricter than Tiingo's
clock-hour and midnight resets, so staying under them always stays under Tiingo's.
Counts live in memory: one limiter per process. The worker is the only process that calls
Tiingo on a schedule; occasional CLI runs add a handful of requests at most.
"""

import threading
import time
from collections import deque
from collections.abc import Callable

from app.providers.base import RateLimitedError

HOUR = 3600.0
DAY = 86400.0


class RateLimiter:
    def __init__(
        self,
        hourly_cap: int,
        daily_cap: int,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.hourly_cap = hourly_cap
        self.daily_cap = daily_cap
        self._clock = clock
        self._calls: deque[float] = deque()  # call times within the last day, oldest first
        self._lock = threading.Lock()

    def acquire(self) -> None:
        """Record one request, or raise RateLimitedError without recording it."""
        with self._lock:
            now = self._clock()
            while self._calls and self._calls[0] <= now - DAY:
                self._calls.popleft()
            if len(self._calls) >= self.daily_cap:
                raise RateLimitedError(
                    f"daily cap of {self.daily_cap} requests reached",
                    retry_after=self._calls[0] + DAY - now,
                )
            last_hour = [t for t in self._calls if t > now - HOUR]
            if len(last_hour) >= self.hourly_cap:
                raise RateLimitedError(
                    f"hourly cap of {self.hourly_cap} requests reached",
                    retry_after=last_hour[0] + HOUR - now,
                )
            self._calls.append(now)

    def used(self) -> tuple[int, int]:
        """(requests in the last hour, requests in the last day)."""
        with self._lock:
            now = self._clock()
            day = [t for t in self._calls if t > now - DAY]
            return sum(t > now - HOUR for t in day), len(day)
