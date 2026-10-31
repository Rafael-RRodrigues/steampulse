"""Asynchronous client for the public SteamSpy API (tags, playtime, developer, publisher)."""

from __future__ import annotations

from typing import Any

import httpx

from steampulse.config import STEAMSPY_API_URL


class SteamSpyClient:
    """Async client for fetching community tag weights and playtime telemetry from SteamSpy."""

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout

    async def fetch_app_details(
        self, client: httpx.AsyncClient, app_id: int
    ) -> dict[str, Any]:
        """Fetch SteamSpy appdetails record for a given Steam AppID."""
        try:
            resp = await client.get(
                STEAMSPY_API_URL,
                params={"request": "appdetails", "appid": str(app_id)},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, dict) or data.get("name") is None:
                return {}

            tags_raw = data.get("tags")
            tags: dict[str, int] = {}
            if isinstance(tags_raw, dict):
                tags = {str(k): int(v) for k, v in tags_raw.items() if int(v) > 0}

            return {
                "developer": str(data.get("developer") or "").strip(),
                "publisher": str(data.get("publisher") or "").strip(),
                "average_playtime_forever": int(data.get("average_forever") or 0),
                "median_playtime_forever": int(data.get("median_forever") or 0),
                "peak_ccu": int(data.get("ccu") or 0),
                "positive_reviews": int(data.get("positive") or 0),
                "negative_reviews": int(data.get("negative") or 0),
                "tags": tags,
            }
        except Exception:
            return {}
