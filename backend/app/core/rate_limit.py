"""Small in-memory per-IP sliding-window rate limiter (owner W2).

Used for ``/auth/register`` and ``/auth/login`` (and available to W3 for
``POST /scans``). State is per process and resettable for tests. Disabled when
``settings.rate_limit_enabled`` is false.
"""

from __future__ import annotations

import math
import threading
import time
from collections import defaultdict, deque

from app.core.config import settings
from app.core.errors import AppError

DEFAULT_LIMIT = 20
DEFAULT_WINDOW_SECONDS = 300.0


class SlidingWindowRateLimiter:
    """Per-(scope, ip) sliding window counter."""

    def __init__(
        self,
        limit: int = DEFAULT_LIMIT,
        window_seconds: float = DEFAULT_WINDOW_SECONDS,
    ) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, scope: str, ip: str) -> None:
        """Record a hit and raise ``429 RATE_LIMITED`` when over the limit."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        key = (scope, ip)
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self.limit:
                oldest = hits[0]
                retry_after = max(1, math.ceil(oldest + self.window_seconds - now))
                raise AppError(
                    "RATE_LIMITED",
                    "Too many requests. Please try again later.",
                    429,
                    {"retry_after_seconds": retry_after},
                    headers={"Retry-After": str(retry_after)},
                )
            hits.append(now)
            if len(self._hits) > 10_000:
                # Opportunistic cleanup of idle keys to bound memory.
                stale = [k for k, v in self._hits.items() if not v or v[-1] <= cutoff]
                for k in stale:
                    self._hits.pop(k, None)

    def reset(self) -> None:
        """Clear all recorded hits (used between tests)."""
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowRateLimiter()


def check_rate_limit(scope: str, ip: str) -> None:
    """Apply rate limiting when enabled in settings."""
    if not settings.rate_limit_enabled:
        return
    limiter.check(scope, ip)


def reset_rate_limits() -> None:
    """Reset the process-wide limiter."""
    limiter.reset()


__all__ = [
    "DEFAULT_LIMIT",
    "DEFAULT_WINDOW_SECONDS",
    "SlidingWindowRateLimiter",
    "check_rate_limit",
    "limiter",
    "reset_rate_limits",
]
