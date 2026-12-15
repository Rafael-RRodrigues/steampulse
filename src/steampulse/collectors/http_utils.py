"""Shared HTTP resilience utilities: async rate limiting and retry with exponential backoff."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})


class AsyncRateLimiter:
    """Async interval rate limiter enforcing a minimum spacing between requests."""

    def __init__(self, min_interval: float = 1.05) -> None:
        self.min_interval = max(0.0, float(min_interval))
        self._lock = asyncio.Lock()
        self._next_allowed = 0.0

    async def acquire(self) -> None:
        """Wait until the next request slot is available."""
        if self.min_interval <= 0.0:
            return
        async with self._lock:
            now = time.monotonic()
            wait_seconds = self._next_allowed - now
            if wait_seconds > 0.0:
                await asyncio.sleep(wait_seconds)
                now = time.monotonic()
            self._next_allowed = now + self.min_interval


def parse_retry_after(header_value: str | None, max_wait: float = 60.0) -> float | None:
    """Parse an HTTP Retry-After header (seconds or HTTP-date) clamped to [0, max_wait]."""
    if not header_value:
        return None
    raw = header_value.strip()
    try:
        seconds = float(raw)
        return max(0.0, min(seconds, max_wait))
    except ValueError:
        pass
    try:
        retry_dt = parsedate_to_datetime(raw)
        if retry_dt.tzinfo is None:
            retry_dt = retry_dt.replace(tzinfo=UTC)
        delta = (retry_dt - datetime.now(UTC)).total_seconds()
        return max(0.0, min(delta, max_wait))
    except (TypeError, ValueError, OverflowError):
        return None


async def request_with_retry(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    timeout: float = 15.0,
    max_retries: int = 3,
    base_backoff: float = 0.5,
    max_backoff: float = 16.0,
    retry_counter: dict[str, int] | None = None,
) -> httpx.Response:
    """Execute an HTTP request with exponential backoff, jitter, and Retry-After handling."""
    attempts = max(0, int(max_retries))
    for attempt in range(attempts + 1):
        try:
            response = await client.request(method, url, params=params, timeout=timeout)
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            if attempt >= attempts:
                raise
            if retry_counter is not None:
                retry_counter["retries"] = int(retry_counter.get("retries", 0)) + 1
            delay = _compute_backoff_delay(attempt, base_backoff, max_backoff)
            logger.warning(
                "Transient HTTP error on %s %s (attempt %d/%d): %s; retrying in %.2fs",
                method,
                url,
                attempt + 1,
                attempts + 1,
                exc,
                delay,
            )
            if delay > 0.0:
                await asyncio.sleep(delay)
            continue

        if response.status_code in RETRYABLE_STATUS_CODES and attempt < attempts:
            if retry_counter is not None:
                retry_counter["retries"] = int(retry_counter.get("retries", 0)) + 1
            retry_after = parse_retry_after(response.headers.get("Retry-After"))
            delay = (
                retry_after
                if retry_after is not None
                else _compute_backoff_delay(attempt, base_backoff, max_backoff)
            )
            logger.warning(
                "Retryable HTTP %d on %s %s (attempt %d/%d); retrying in %.2fs",
                response.status_code,
                method,
                url,
                attempt + 1,
                attempts + 1,
                delay,
            )
            if delay > 0.0:
                await asyncio.sleep(delay)
            continue

        return response

    raise RuntimeError(f"Unreachable retry state for {method} {url}")


def _compute_backoff_delay(attempt: int, base_backoff: float, max_backoff: float) -> float:
    """Compute bounded exponential backoff with ±25% jitter."""
    if base_backoff <= 0.0:
        return 0.0
    raw = min(max_backoff, base_backoff * float(2**attempt))
    return float(raw * random.uniform(0.75, 1.25))
