"""Retry with exponential backoff + jitter, and a per-source async rate limiter."""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


class RetryableError(Exception):
    """Temporary failure (timeout, 429, 5xx). Safe to retry."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class PermanentError(Exception):
    """Will not succeed on retry (bad request, auth, schema)."""


def backoff_delay(attempt: int, base: float = 1.0, cap: float = 60.0) -> float:
    """attempt starts at 1. Full jitter: random between 0 and min(cap, base * 2^(attempt-1))."""
    return random.uniform(0, min(cap, base * (2 ** (attempt - 1))))  # noqa: S311 - not crypto


async def retry_async(
    fn: Callable[[], Awaitable[T]],
    *,
    attempts: int = 4,
    base: float = 1.0,
    cap: float = 30.0,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    on_retry: Callable[[int, BaseException, float], None] | None = None,
) -> T:
    for attempt in range(1, attempts + 1):
        try:
            return await fn()
        except RetryableError as e:
            if attempt == attempts:
                raise
            delay = e.retry_after if e.retry_after is not None else backoff_delay(attempt, base, cap)
            delay = min(delay, cap)
            if on_retry:
                on_retry(attempt, e, delay)
            await sleep(delay)
    raise AssertionError("unreachable")


class RateLimiter:
    """Minimum interval between requests to one source (token-free, simple, async-safe)."""

    def __init__(self, per_minute: int):
        self.interval = 60.0 / max(1, per_minute)
        self._next = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            if self._next > now:
                await asyncio.sleep(self._next - now)
            self._next = max(now, self._next) + self.interval
