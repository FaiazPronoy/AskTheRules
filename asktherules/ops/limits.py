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
    """Daily LLM spend in USD. Memory or Redis backed. Resets at UTC midnight.

    An answer reserves its worst-case cost before calling the model and releases the
    reservation when it records the real cost. Answers running at the same time therefore
    cannot pass the cap together: the check and the reservation are one atomic step.
    """

    def __init__(self, cap_usd: float, client: Any | None = None) -> None:
        self.cap = cap_usd
        self.r = client
        self._mem: dict[str, float] = {}
        self._lock = threading.Lock()
        # Day of each open reservation, so one released after UTC midnight goes back to
        # the day it was taken from instead of making the new day's total negative.
        self._held: list[tuple[str, float]] = []

    @staticmethod
    def _day() -> str:
        return dt.datetime.now(dt.UTC).date().isoformat()

    def _held_day(self, usd: float) -> str:
        with self._lock:
            for i, (day, amount) in enumerate(self._held):
                if abs(amount - usd) < 1e-12:
                    del self._held[i]
                    return day
        return self._day()

    def spent(self) -> float:
        key = f"asktherules:spend:{self._day()}"
        if self.r is not None:
            return float(self.r.get(key) or 0.0)
        with self._lock:
            return self._mem.get(key, 0.0)

    def allowed(self) -> bool:
        return self.spent() < self.cap

    def reserve(self, usd: float) -> bool:
        """Hold usd of today's budget. False, holding nothing, if it would pass the cap."""
        day = self._day()
        key = f"asktherules:spend:{day}"
        if self.r is not None:
            total = float(self.r.incrbyfloat(key, usd))
            self.r.expire(key, 2 * 86400)
            if total > self.cap:
                self.r.incrbyfloat(key, -usd)
                return False
            with self._lock:
                self._held.append((day, usd))
            return True
        with self._lock:
            total = self._mem.get(key, 0.0) + usd
            if total > self.cap:
                return False
            self._mem[key] = total
            self._held.append((day, usd))
            return True

    def release(self, usd: float) -> None:
        """Give back a reservation (the real cost is recorded separately)."""
        if usd <= 0:
            return
        key = f"asktherules:spend:{self._held_day(usd)}"
        if self.r is not None:
            self.r.incrbyfloat(key, -usd)
            return
        with self._lock:
            self._mem[key] = max(0.0, self._mem.get(key, 0.0) - usd)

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
