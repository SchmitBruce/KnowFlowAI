"""Small in-process sliding-window limiter for edge abuse controls.

This protects the single-process development deployment. If the API is run
with multiple workers or replicas, move the counter to Redis before relying on
it as a production-wide quota.
"""

from __future__ import annotations

import math
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException

RATE_LIMIT_WINDOW_SECONDS = 60


class RateLimitExceededError(RuntimeError):
    """Raised when a key has exhausted its allowance."""

    def __init__(self, retry_after: int) -> None:
        super().__init__("Rate limit exceeded.")
        self.retry_after = retry_after


class SlidingWindowRateLimiter:
    """Track request timestamps per key with bounded memory cleanup."""

    def __init__(self, window_seconds: int = RATE_LIMIT_WINDOW_SECONDS) -> None:
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, *, limit: int) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, math.ceil(bucket[0] + self.window_seconds - now))
                raise RateLimitExceededError(retry_after)
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def enforce_rate_limit(key: str, *, limit: int) -> None:
    try:
        rate_limiter.check(key, limit=limit)
    except RateLimitExceededError as exc:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Try again later.",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None
