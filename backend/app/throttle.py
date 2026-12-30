"""Slow down password guessing and mass sign-ups. Kept in memory: a restart clears it."""
import threading
import time
from collections import defaultdict, deque


class Throttle:
    """Allows a number of events per key in a time window."""

    def __init__(self, limit: int, seconds: float, clock=time.monotonic):
        self.limit, self.seconds, self.clock = limit, seconds, clock
        self.events: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def is_blocked(self, key: str) -> bool:
        with self.lock:
            self._forget_old()
            return len(self.events.get(key, ())) >= self.limit

    def add(self, key: str) -> None:
        with self.lock:
            self.events[key].append(self.clock())

    def clear(self) -> None:
        with self.lock:
            self.events.clear()

    def _forget_old(self) -> None:
        oldest = self.clock() - self.seconds
        for key in list(self.events):
            while self.events[key] and self.events[key][0] <= oldest:
                self.events[key].popleft()
            if not self.events[key]:
                del self.events[key]
