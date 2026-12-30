"""Remembers recent failures, so guessing passwords or mass-creating accounts gets slow.

Memory only: it resets when the server restarts, and each server process keeps its own list.
That is fine for one server; with several, the counts would have to live in a shared store.
"""
import time
from collections import defaultdict, deque


class Limiter:
    def __init__(self, max_hits, window_seconds, clock=time.monotonic):
        self.max_hits = max_hits
        self.window = window_seconds
        self.clock = clock
        self.hits = defaultdict(deque)

    def _forget_old(self, key):
        times = self.hits[key]
        while times and self.clock() - times[0] > self.window:
            times.popleft()
        if not times:
            del self.hits[key]

    def blocked(self, key):
        self._forget_old(key)
        return len(self.hits.get(key, ())) >= self.max_hits

    def add(self, key):
        if len(self.hits) > 10_000:  # never let strangers grow this without limit
            self.hits.clear()
        self.hits[key].append(self.clock())

    def clear(self, key):
        self.hits.pop(key, None)
