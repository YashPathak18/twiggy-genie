"""In-memory sliding-window limiter. Counts are per process and reset on restart."""

import time
from collections import deque
from collections.abc import Callable

WINDOW_SECONDS = 60.0
MAX_KEYS = 10_000


class RateLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str, limit: int) -> bool:
        now = self._clock()
        if key not in self._hits and len(self._hits) >= MAX_KEYS:
            self._drop_idle(now)
        hits = self._hits.setdefault(key, deque())
        while hits and now - hits[0] >= WINDOW_SECONDS:
            hits.popleft()
        if len(hits) >= limit:
            return False
        hits.append(now)
        return True

    def _drop_idle(self, now: float) -> None:
        idle = [k for k, hits in self._hits.items() if now - hits[-1] >= WINDOW_SECONDS]
        for key in idle:
            del self._hits[key]
