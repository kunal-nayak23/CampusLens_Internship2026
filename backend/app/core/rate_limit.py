"""In-memory sliding-window rate limits (one server process; use a shared store such as Redis if you scale out)."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, Request

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import current_user


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-client sliding-window rate limiter."""

    MAX_KEYS = 20_000

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _fresh(self, key: str, now: float, window: int) -> deque[float]:
        q = self._hits[key]
        while q and q[0] < now - window:
            q.popleft()
        return q

    def _raise_if_full(self, q, limit, window, now, message, code) -> None:
        if len(q) >= limit:
            wait = max(1, int(window - (now - q[0])))
            human = f"{wait} seconds" if wait < 90 else f"{round(wait / 60)} minutes"
            raise AppError(429, code, message.format(wait=human), details={"retry_after_seconds": wait})

    def _prune(self) -> None:
        if len(self._hits) > self.MAX_KEYS:  # bound memory: forget the keys that have been idle longest
            for k in sorted(self._hits, key=lambda k: self._hits[k][-1] if self._hits[k] else 0)[:self.MAX_KEYS // 2]:
                del self._hits[k]

    def check(self, key: str, limit: int, window_seconds: int = 60, *,
              message: str = "Too many AI requests. Please wait about {wait} and try again.",
              code: str = "rate_limited") -> None:
        """Count one hit, or raise 429 if the limit is reached."""
        if limit <= 0:
            return
        now = time.monotonic()
        with self._lock:
            q = self._fresh(key, now, window_seconds)
            self._raise_if_full(q, limit, window_seconds, now, message, code)
            q.append(now)
            self._prune()

    def peek(self, key: str, limit: int, window_seconds: int, *, message: str, code: str) -> None:
        """Raise 429 if the limit is already reached, without counting a hit."""
        if limit <= 0:
            return
        now = time.monotonic()
        with self._lock:
            self._raise_if_full(self._fresh(key, now, window_seconds), limit, window_seconds, now, message, code)

    def hit(self, key: str) -> None:
        with self._lock:
            self._hits[key].append(time.monotonic())
            self._prune()

    def clear(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


ai_rate_limiter = SlidingWindowRateLimiter()
auth_rate_limiter = SlidingWindowRateLimiter()


def client_address(request: Request, settings: Settings) -> str:
    """The caller's network address. X-Forwarded-For can be forged, so it is used only when a trusted proxy
    is configured; the LAST entry is the one that proxy added."""
    if settings.trust_proxy_headers:
        forwarded = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if forwarded:
            return forwarded[-1]
    return request.client.host if request.client else "unknown"


def enforce_ai_rate_limit(user=Depends(current_user), settings: Settings = Depends(get_settings)) -> None:
    """FastAPI dependency that throttles expensive Gemini-backed endpoints, per account."""
    ai_rate_limiter.check(f"user:{user.id}", settings.rate_limit_ai_per_minute, window_seconds=60)
