"""Rate limits per user and per IP, and a daily spend cap for the LLM.

Fixed one-minute windows: simple, cheap in Redis (INCR + EXPIRE), and the burst at a
window edge (at most twice the limit) is acceptable for this service.
"""

from __future__ import annotations

import datetime as dt
import threading
import time
from typing import Any, Protocol


class RateLimiter(Protocol):
    def hit(self, key: str, limit: int, window_s: int = 60) -> tuple[bool, int]:
        """Count one request. Return (allowed, seconds until the window resets)."""
        ...


class MemoryRateLimiter:
    def __init__(self) -> None:
        self._counts: dict[str, tuple[int, int]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_s: int = 60) -> tuple[bool, int]:
        now = time.time()
        window = int(now // window_s)
        with self._lock:
            w, n = self._counts.get(key, (window, 0))
            if w != window:
                w, n = window, 0
            n += 1
            self._counts[key] = (w, n)
            if len(self._counts) > 50_000:  # drop old windows
                self._counts = {k: v for k, v in self._counts.items() if v[0] == window}
        retry = int((window + 1) * window_s - now) + 1
        return n <= limit, retry


class RedisRateLimiter:
    def __init__(self, client: Any) -> None:
        self.r = client

    def hit(self, key: str, limit: int, window_s: int = 60) -> tuple[bool, int]:
        now = time.time()
        window = int(now // window_s)
        k = f"asktherules:rate:{key}:{window}"
        pipe = self.r.pipeline()
        pipe.incr(k)
        pipe.expire(k, window_s + 5)
        n = int(pipe.execute()[0])
        return n <= limit, int((window + 1) * window_s - now) + 1


class SpendCap:
    """Daily LLM spend in USD. Memory or Redis backed. Resets at UTC midnight."""

    def __init__(self, cap_usd: float, client: Any | None = None) -> None:
        self.cap = cap_usd
        self.r = client
        self._mem: dict[str, float] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _day() -> str:
        return dt.datetime.now(dt.UTC).date().isoformat()

    def spent(self) -> float:
        key = f"asktherules:spend:{self._day()}"
        if self.r is not None:
            return float(self.r.get(key) or 0.0)
        with self._lock:
            return self._mem.get(key, 0.0)

    def allowed(self) -> bool:
        return self.spent() < self.cap

    def record(self, usd: float) -> None:
        if usd <= 0:
            return
        key = f"asktherules:spend:{self._day()}"
        if self.r is not None:
            self.r.incrbyfloat(key, usd)
            self.r.expire(key, 2 * 86400)
            return
        with self._lock:
            self._mem[key] = self._mem.get(key, 0.0) + usd
