"""Asynchronous client for the public SteamSpy API (tags, playtime, review totals, owner brackets)."""

from __future__ import annotations

import logging
import re
from typing import Any

import httpx

from steampulse.collectors.http_utils import AsyncRateLimiter, request_with_retry
from steampulse.config import STEAMSPY_API_URL

logger = logging.getLogger(__name__)

_OWNERS_RANGE_RE = re.compile(r"([\d,]+)\s*\.\.\s*([\d,]+)")


def _parse_owners_midpoint(owners_str: str) -> int | None:
    """Parse SteamSpy owner range string like '20,000,000 .. 50,000,000' into its geometric/arithmetic midpoint."""
    match = _OWNERS_RANGE_RE.search(owners_str or "")
    if not match:
        return None
    low = int(match.group(1).replace(",", ""))
    high = int(match.group(2).replace(",", ""))
    if high <= 20_000 and low == 0:
        return None
    return round((low + high) / 2.0)


class SteamSpyClient:
    """Async client for fetching community tag weights, review totals, and playtime telemetry from SteamSpy."""

    def __init__(
        self,
        timeout: float = 12.0,
        rate_limiter: AsyncRateLimiter | None = None,
        max_retries: int = 3,
        base_backoff: float = 0.5,
    ) -> None:
        self.timeout = timeout
        self.rate_limiter = (
            rate_limiter if rate_limiter is not None else AsyncRateLimiter(min_interval=1.05)
        )
        self.max_retries = max_retries
        self.base_backoff = base_backoff

    async def fetch_app_details(
        self,
        client: httpx.AsyncClient,
        app_id: int,
        *,
        retry_counter: dict[str, int] | None = None,
    ) -> dict[str, Any]:
        """Fetch SteamSpy appdetails record for a given Steam AppID."""
        try:
            await self.rate_limiter.acquire()
            resp = await request_with_retry(
                client,
                "GET",
                STEAMSPY_API_URL,
                params={"request": "appdetails", "appid": str(app_id)},
                timeout=self.timeout,
                max_retries=self.max_retries,
                base_backoff=self.base_backoff,
                retry_counter=retry_counter,
            )
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, dict) or data.get("name") is None:
                return {}

            tags_raw = data.get("tags")
            tags: dict[str, int] = {}
            if isinstance(tags_raw, dict):
                tags = {str(k): int(v) for k, v in tags_raw.items() if int(v) > 0}

            pos = int(data.get("positive") or 0)
            neg = int(data.get("negative") or 0)
            owners_str = str(data.get("owners") or "")

            return {
                "developer": str(data.get("developer") or "").strip(),
                "publisher": str(data.get("publisher") or "").strip(),
                "average_playtime_forever": int(data.get("average_forever") or 0),
                "median_playtime_forever": int(data.get("median_forever") or 0),
                "peak_ccu": int(data.get("ccu") or 0),
                "positive_reviews": pos,
                "negative_reviews": neg,
                "total_reviews": pos + neg,
                "owners_range_str": owners_str,
                "owners_midpoint": _parse_owners_midpoint(owners_str),
                "tags": tags,
            }
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
            logger.warning("Failed to fetch SteamSpy details for app_id=%s: %s", app_id, exc)
            return {}
