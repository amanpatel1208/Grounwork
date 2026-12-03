import math
import os
import threading
import time
from collections import deque
from typing import Optional

from fastapi import Request
from fastapi.responses import JSONResponse

HOUR_SECONDS = 3600
DAY_SECONDS = 86400
DEFAULT_PER_IP_PER_HOUR = 5
DEFAULT_GLOBAL_PER_DAY = 50


def _read_limit(env_var: str, default: int) -> int:
    raw = os.environ.get(env_var, "").strip()
    if not raw:
        return default
    try:
        return max(0, int(raw))
    except ValueError:
        return default


def _prune(timestamps: deque[float], cutoff: float) -> None:
    while timestamps and timestamps[0] <= cutoff:
        timestamps.popleft()


class InMemoryRunRateLimiter:
    """In-process sliding-window rate limiter for Gemini-backed run triggers."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ip_hits: dict[str, deque[float]] = {}
        self._global_hits: deque[float] = deque()

    def reset(self) -> None:
        with self._lock:
            self._ip_hits.clear()
            self._global_hits.clear()

    def check_and_record(
        self,
        client_ip: str,
        now: Optional[float] = None,
    ) -> tuple[bool, Optional[str], int]:
        current = time.monotonic() if now is None else now
        per_ip_limit = _read_limit("RUN_RATE_LIMIT_PER_IP_PER_HOUR", DEFAULT_PER_IP_PER_HOUR)
        global_limit = _read_limit("RUN_RATE_LIMIT_GLOBAL_PER_DAY", DEFAULT_GLOBAL_PER_DAY)

        with self._lock:
            _prune(self._global_hits, current - DAY_SECONDS)
            ip_hits = self._ip_hits.get(client_ip)
            if ip_hits is not None:
                _prune(ip_hits, current - HOUR_SECONDS)
                if not ip_hits:
                    del self._ip_hits[client_ip]
                    ip_hits = None

            if len(self._global_hits) >= global_limit:
                retry_after = (
                    max(1, math.ceil(self._global_hits[0] + DAY_SECONDS - current))
                    if self._global_hits
                    else DAY_SECONDS
                )
                return False, "daily_limit_reached", retry_after

            if ip_hits is not None and len(ip_hits) >= per_ip_limit:
                retry_after = max(1, math.ceil(ip_hits[0] + HOUR_SECONDS - current))
                return False, "rate_limit_exceeded", retry_after

            if per_ip_limit == 0:
                return False, "rate_limit_exceeded", HOUR_SECONDS

            self._global_hits.append(current)
            if ip_hits is None:
                ip_hits = deque()
                self._ip_hits[client_ip] = ip_hits
            ip_hits.append(current)
            return True, None, 0


run_rate_limiter = InMemoryRunRateLimiter()


def check_run_rate_limit(request: Request) -> Optional[JSONResponse]:
    """Enforce per-IP hourly and global daily caps on run-triggering endpoints."""
    client_ip = request.client.host if request.client and request.client.host else "unknown"
    allowed, code, retry_after = run_rate_limiter.check_and_record(client_ip)
    if allowed:
        return None

    if code == "daily_limit_reached":
        message = "Daily global run limit reached. Please try again later."
    else:
        message = f"Rate limit exceeded for this IP. Try again in {retry_after} seconds."

    return JSONResponse(
        status_code=429,
        content={"error": {"code": code, "message": message}},
        headers={"Retry-After": str(retry_after)},
    )
