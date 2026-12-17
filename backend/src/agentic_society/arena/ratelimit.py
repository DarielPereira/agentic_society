"""Lightweight bounded in-memory sliding-window rate limiter (zero external dependencies)."""

import math
import threading
import time
from collections import deque
from collections.abc import Callable


class SlidingWindowRateLimiter:
    """Thread-safe per-key sliding-window rate limiter with bounded memory footprint."""

    def __init__(
        self,
        *,
        limit: int,
        window_seconds: float,
        max_keys: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if limit < 1:
            raise ValueError("limit must be >= 1.")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be > 0.")
        if max_keys < 1:
            raise ValueError("max_keys must be >= 1.")
        self._limit = limit
        self._window = window_seconds
        self._max_keys = max_keys
        self._clock = clock
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    @property
    def tracked_key_count(self) -> int:
        with self._lock:
            return len(self._buckets)

    def _prune_key(self, bucket: deque[float], cutoff: float) -> None:
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    def _evict_if_needed(self, cutoff: float) -> None:
        if len(self._buckets) < self._max_keys:
            return
        expired_keys = [
            key for key, bucket in self._buckets.items() if not bucket or bucket[-1] <= cutoff
        ]
        for key in expired_keys:
            del self._buckets[key]
        while len(self._buckets) >= self._max_keys:
            oldest_key = next(iter(self._buckets))
            del self._buckets[oldest_key]

    def check_and_record(self, key: str) -> tuple[bool, int]:
        """Check whether `key` is within limit; record hit if allowed.

        Returns `(allowed, retry_after_seconds)`.
        """
        now = self._clock()
        cutoff = now - self._window
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is not None:
                self._prune_key(bucket, cutoff)
                if len(bucket) >= self._limit:
                    retry_after = max(1, math.ceil(bucket[0] + self._window - now))
                    return False, retry_after
                bucket.append(now)
                return True, 0

            self._evict_if_needed(cutoff)
            self._buckets[key] = deque([now])
            return True, 0
