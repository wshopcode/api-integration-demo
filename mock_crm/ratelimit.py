import threading
import time
from collections import deque


class RateLimiter:
    """Rolling 60-second window request limiter, with an admin override to
    force the next N requests to be blocked regardless of actual volume --
    used to reliably trigger a 429 + backoff on demand during a demo, rather
    than waiting for the real request volume to hit the threshold."""

    def __init__(self, limit_per_min: int):
        self.limit_per_min = limit_per_min
        self._lock = threading.Lock()
        self._timestamps: deque[float] = deque()
        self._force_block_remaining = 0

    def set_limit(self, limit_per_min: int) -> None:
        with self._lock:
            self.limit_per_min = limit_per_min

    def force_block(self, n: int) -> None:
        with self._lock:
            self._force_block_remaining = n

    def allow(self) -> bool:
        now = time.monotonic()
        with self._lock:
            if self._force_block_remaining > 0:
                self._force_block_remaining -= 1
                return False
            window_start = now - 60
            while self._timestamps and self._timestamps[0] < window_start:
                self._timestamps.popleft()
            if len(self._timestamps) >= self.limit_per_min:
                return False
            self._timestamps.append(now)
            return True
