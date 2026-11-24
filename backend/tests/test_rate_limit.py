"""Sliding-window limiter boundaries (KF-010)."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.core import rate_limit as rate_limit_module
from app.core.rate_limit import (
    RateLimitExceededError,
    SlidingWindowRateLimiter,
    enforce_rate_limit,
)


def _clock(monkeypatch: pytest.MonkeyPatch, start: float = 1000.0) -> dict[str, float]:
    now = {"value": start}
    monkeypatch.setattr(rate_limit_module.time, "monotonic", lambda: now["value"])
    return now


def test_allows_requests_up_to_the_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    _clock(monkeypatch)
    limiter = SlidingWindowRateLimiter(window_seconds=60)

    for _ in range(3):
        limiter.check("client", limit=3)


def test_reports_the_remaining_wait_when_the_allowance_is_spent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = _clock(monkeypatch)
    limiter = SlidingWindowRateLimiter(window_seconds=60)
    limiter.check("client", limit=1)

    clock["value"] += 15

    with pytest.raises(RateLimitExceededError) as excinfo:
        limiter.check("client", limit=1)

    assert excinfo.value.retry_after == 45


def test_recovers_once_the_window_rolls_over(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _clock(monkeypatch)
    limiter = SlidingWindowRateLimiter(window_seconds=60)
    limiter.check("client", limit=1)

    clock["value"] += 61
    limiter.check("client", limit=1)


def test_limits_are_tracked_per_key(monkeypatch: pytest.MonkeyPatch) -> None:
    _clock(monkeypatch)
    limiter = SlidingWindowRateLimiter(window_seconds=60)
    limiter.check("first", limit=1)

    limiter.check("second", limit=1)


def test_enforce_rate_limit_returns_429_with_retry_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clock(monkeypatch)
    limiter = SlidingWindowRateLimiter(window_seconds=60)
    monkeypatch.setattr(rate_limit_module, "rate_limiter", limiter)
    enforce_rate_limit("client", limit=1)

    with pytest.raises(HTTPException) as excinfo:
        enforce_rate_limit("client", limit=1)

    assert excinfo.value.status_code == 429
    assert excinfo.value.headers is not None
    assert int(excinfo.value.headers["Retry-After"]) >= 1
