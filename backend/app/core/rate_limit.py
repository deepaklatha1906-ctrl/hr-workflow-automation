"""Small in-process sliding-window rate limiter for sensitive endpoints.

This is deliberately dependency-free. For a single-process academic demo it
protects the login endpoint from brute force; a production deployment should
move the counter to Redis or the reverse proxy.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class SlidingWindowRateLimiter:
    def __init__(self, limit: int, window_seconds: int = 60) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] < cutoff:
                hits.popleft()
            if len(hits) >= self.limit:
                retry_after = max(1, int(self.window_seconds - (now - hits[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please try again shortly.",
                    headers={"Retry-After": str(retry_after)},
                )
            hits.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


settings = get_settings()
login_rate_limiter = SlidingWindowRateLimiter(
    limit=settings.login_rate_limit_per_minute,
    window_seconds=60,
)


def login_rate_limit(request: Request) -> None:
    client_host = request.client.host if request.client else "unknown"
    login_rate_limiter.check(client_host)


def rate_limit_dependency(
    limiter: SlidingWindowRateLimiter,
) -> Callable[[Request], None]:
    def _dependency(request: Request) -> None:
        client_host = request.client.host if request.client else "unknown"
        limiter.check(client_host)

    return _dependency
