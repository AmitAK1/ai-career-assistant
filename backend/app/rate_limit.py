"""One limiter for the whole server, because all users share one Gemini key."""
import threading
import time
from collections import deque
from contextlib import contextmanager


class Busy(Exception):
    pass


class RateLimiter:
    def __init__(self, per_minute: int, parallel: int, max_wait: float,
                 clock=time.monotonic, sleep=time.sleep):
        self.per_minute, self.max_wait = per_minute, max_wait
        self.clock, self.sleep = clock, sleep
        self.starts = deque()  # start times of requests in the last minute
        self.paused_until = float("-inf")
        self.lock = threading.Lock()
        self.parallel = threading.BoundedSemaphore(parallel)

    @contextmanager
    def slot(self):
        """Wait for a free place, or raise Busy if that would take too long."""
        deadline = self.clock() + self.max_wait
        if not self.parallel.acquire(timeout=self.max_wait):
            raise Busy
        try:
            while (wait := self._reserve()) > 0:
                if self.clock() + wait > deadline:
                    raise Busy
                self.sleep(wait)
            yield
        finally:
            self.parallel.release()

    def pause(self, seconds: float) -> None:
        """Hold back every request, after the service says we sent too many."""
        with self.lock:
            self.paused_until = max(self.paused_until, self.clock() + seconds)

    def _reserve(self) -> float:
        """Take a place and return 0, or return the seconds until one is free."""
        with self.lock:
            current = self.clock()
            if current < self.paused_until:
                return self.paused_until - current
            while self.starts and current - self.starts[0] >= 60:
                self.starts.popleft()
            if len(self.starts) < self.per_minute:
                self.starts.append(current)
                return 0
            return 60 - (current - self.starts[0])
