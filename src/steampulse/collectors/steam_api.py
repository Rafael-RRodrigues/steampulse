"""Asynchronous client for official Valve Steam Store, Review Histograms, UserStats (CCU), and News APIs."""

from __future__ import annotations

import html
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

import httpx

from steampulse.analytics.milestone_extractor import analyze_announcement
from steampulse.config import (
    STEAM_CURRENT_PLAYERS_URL,
    STEAM_NEWS_URL,
    STEAM_POPULAR_TAGS_URL,
    STEAM_REVIEW_HISTOGRAM_URL,
    STEAM_SEARCH_RESULTS_URL,
    STEAM_STORE_APPDETAILS_URL,
    current_year,
)

logger = logging.getLogger(__name__)

_APPID_RE = re.compile(r'data-ds-appid="(\d+)')
_TAGIDS_RE = re.compile(r'data-ds-tagids="(\[[0-9,\s]+\])"')
_TITLE_RE = re.compile(r'<span class="title">(.*?)</span>', re.DOTALL)
_RELEASED_RE = re.compile(
    r'<div class="search_released responsive_secondrow">\s*(.*?)\s*</div>', re.DOTALL
)
_TOOLTIP_REVIEWS_RE = re.compile(
    r"(\d+)%\s+of\s+the\s+([\d,]+)\s+user\s+reviews", re.IGNORECASE
)
_PRICE_FINAL_RE = re.compile(r'data-price-final="(\d+)"')
_DISCOUNT_RE = re.compile(r'data-discount="(\d+)"')
_YEAR_RE = re.compile(r"\b(19\d\d|20\d\d)\b")
_CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")


def _extract_year(date_str: str, default_year: int | None = None) -> int:
    """Extract a 4-digit release year from a Steam release date string."""
    match = _YEAR_RE.search(date_str or "")
    if match:
        return int(match.group(1))
    return default_year if default_year is not None else current_year()


class SteamAPIClient:
    """Async client for querying Steam Store Top Sellers, Review Histograms, CCU, and Developer News."""

    def __init__(self, timeout: float = 15.0) -> None:
        self.timeout = timeout
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "en-US,en;q=0.9",
        }

    async def fetch_popular_tag_map(self, client: httpx.AsyncClient) -> dict[int, str]:
        """Fetch the official Steam tagid -> English tag name mapping."""
        try:
            resp = await client.get(STEAM_POPULAR_TAGS_URL, timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
            return {int(item["tagid"]): str(item["name"]) for item in data if "tagid" in item}
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
            logger.warning("Failed to fetch Steam popular tag map: %s", exc)
            return {}

    async def fetch_top_sellers(
        self, client: httpx.AsyncClient, limit: int = 100
    ) -> list[dict[str, Any]]:
        """
        Fetch the top `limit` best-selling games directly from Steam's Top Sellers tab
        (`filter=topsellers&category1=998` where category1=998 filters for standalone games).
        """
        tag_map = await self.fetch_popular_tag_map(client)
        collected: list[dict[str, Any]] = []
        seen_app_ids: set[int] = set()
        start = 0
        page_size = 100

        while len(collected) < limit and start < 300:
            params = {
                "query": "",
                "start": str(start),
                "count": str(page_size),
                "filter": "topsellers",
                "category1": "998",
                "infinite": "1",
                "cc": "us",
                "l": "en",
            }
            resp = await client.get(
                STEAM_SEARCH_RESULTS_URL, params=params, timeout=self.timeout
            )
            resp.raise_for_status()
            payload = resp.json()
            results_html = payload.get("results_html", "")
            if not results_html:
                break

            parts = results_html.split('<a href="https://store.steampowered.com/')
            for part in parts[1:]:
                block = '<a href="https://store.steampowered.com/' + part
                appid_m = _APPID_RE.search(block)
                if not appid_m:
                    continue
                app_id = int(appid_m.group(1))
                if app_id in seen_app_ids:
                    continue

                title_m = _TITLE_RE.search(block)
                name = html.unescape(title_m.group(1).strip()) if title_m else f"App {app_id}"

                rel_m = _RELEASED_RE.search(block)
                default_yr = current_year()
                release_date = (
                    html.unescape(rel_m.group(1).strip()) if rel_m else str(default_yr)
                )
                release_year = _extract_year(release_date, default_year=default_yr)

                price_m = _PRICE_FINAL_RE.search(block)
                price_cents = int(price_m.group(1)) if price_m else 0
                price_usd = round(price_cents / 100.0, 2)

                disc_m = _DISCOUNT_RE.search(block)
                discount_pct = int(disc_m.group(1)) if disc_m else 0

                rev_m = _TOOLTIP_REVIEWS_RE.search(block)
                if rev_m:
                    score_pct = float(rev_m.group(1))
                    tot_reviews = int(rev_m.group(2).replace(",", ""))
                    pos_reviews = round(tot_reviews * (score_pct / 100.0))
                    neg_reviews = max(0, tot_reviews - pos_reviews)
                else:
                    score_pct = 0.0
                    tot_reviews = 0
                    pos_reviews = 0
                    neg_reviews = 0

                platforms = []
                if "platform_img win" in block:
                    platforms.append("Windows")
                if "platform_img mac" in block:
                    platforms.append("Mac")
                if "platform_img linux" in block:
                    platforms.append("Linux")
                if not platforms:
                    platforms.append("Windows")

                tag_names: list[str] = []
                tagids_m = _TAGIDS_RE.search(block)
                if tagids_m:
                    try:
                        tid_list = json.loads(tagids_m.group(1))
                        for tid in tid_list:
                            tname = tag_map.get(int(tid))
                            if tname and tname not in tag_names:
                                tag_names.append(tname)
                    except (ValueError, TypeError) as exc:
                        logger.debug("Skipping malformed tag IDs for app_id=%s: %s", app_id, exc)

                # Identify Free-to-Play titles accurately even if a paid Prime/Upgrade package exists
                is_free = price_cents == 0 or ("Free to Play" in tag_names[:5])

                seen_app_ids.add(app_id)
                rank = len(collected) + 1
                collected.append(
                    {
                        "app_id": app_id,
                        "name": name,
                        "top_seller_rank": rank,
                        "developer": "Steam Studio",
                        "publisher": "Steam Publisher",
                        "release_date": release_date,
                        "release_year": release_year,
                        "price_usd": 0.0 if is_free else price_usd,
                        "discount_pct": discount_pct,
                        "is_free": is_free,
                        "positive_reviews": pos_reviews,
                        "negative_reviews": neg_reviews,
                        "total_reviews": tot_reviews,
                        "review_score_pct": score_pct,
                        "current_ccu": 0,
                        "peak_ccu": 0,
                        "average_playtime_forever": 0,
                        "median_playtime_forever": 0,
                        "platforms": ", ".join(platforms),
                        "genres": ", ".join(tag_names[:3]),
                        "initial_tags": tag_names,
                        "is_dlc": False,
                        "data_source": "steam_top_sellers",
                    }
                )
                if len(collected) >= limit:
                    break

            start += page_size

        return collected

    async def fetch_review_histogram(
        self, client: httpx.AsyncClient, app_id: int
    ) -> dict[str, Any]:
        """
        Fetch verified all-time global review totals from Steam's appreviewhistogram endpoint.
        Works reliably without age-gate redirects for both standalone games and DLCs.
        """
        url = STEAM_REVIEW_HISTOGRAM_URL.format(app_id=app_id)
        try:
            resp = await client.get(url, params={"l": "english"}, timeout=self.timeout)
            resp.raise_for_status()
            rollups = resp.json().get("results", {}).get("rollups", [])
            if not rollups:
                return {}
            pos = sum(int(r.get("recommendations_up") or 0) for r in rollups)
            neg = sum(int(r.get("recommendations_down") or 0) for r in rollups)
            tot = pos + neg
            score = round((pos / tot) * 100.0, 2) if tot > 0 else 0.0
            return {
                "positive_reviews": pos,
                "negative_reviews": neg,
                "total_reviews": tot,
                "review_score_pct": score,
            }
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
            logger.warning("Failed to fetch review histogram for app_id=%s: %s", app_id, exc)
            return {}

    async def fetch_current_ccu(self, client: httpx.AsyncClient, app_id: int) -> int:
        """Fetch live concurrent active players (CCU) from ISteamUserStats."""
        try:
            resp = await client.get(
                STEAM_CURRENT_PLAYERS_URL,
                params={"appid": str(app_id)},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json().get("response", {})
            return int(data.get("player_count") or 0)
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
            logger.warning("Failed to fetch current CCU for app_id=%s: %s", app_id, exc)
            return 0

    async def fetch_dev_announcements(
        self,
        client: httpx.AsyncClient,
        app_id: int,
        max_keep: int = 15,
        is_dlc: bool = False,
    ) -> list[dict[str, Any]]:
        """
        Fetch the full history (up to 100 posts, untruncated `maxlength=0`) of official
        developer announcements (`feeds=steam_community_announcements`) from ISteamNews.
        Retains ALL celebratory sales/player milestone posts across the game's history
        plus the most recent updates/patches.
        """
        params: dict[str, str] = {
            "appid": str(app_id),
            "count": "100",
            "maxlength": "0",
            "format": "json",
        }
        if not is_dlc:
            params["feeds"] = "steam_community_announcements"

        try:
            resp = await client.get(STEAM_NEWS_URL, params=params, timeout=self.timeout)
            resp.raise_for_status()
            newsitems = resp.json().get("appnews", {}).get("newsitems", [])

            # If an app (such as a DLC) has 0 community announcements, fallback to unfiltered English press
            if not newsitems and not is_dlc:
                fallback_params = {
                    "appid": str(app_id),
                    "count": "50",
                    "maxlength": "0",
                    "format": "json",
                }
                resp2 = await client.get(
                    STEAM_NEWS_URL, params=fallback_params, timeout=self.timeout
                )
                if resp2.status_code == 200:
                    newsitems = resp2.json().get("appnews", {}).get("newsitems", [])

            milestone_items: list[dict[str, Any]] = []
            regular_items: list[dict[str, Any]] = []

            for item in newsitems:
                title = str(item.get("title") or "")
                contents = str(item.get("contents") or "")
                feedlabel = str(item.get("feedlabel") or "Community Announcements")

                if (
                    _CYRILLIC_RE.search(title)
                    or _CYRILLIC_RE.search(feedlabel)
                    or _CYRILLIC_RE.search(contents[:300])
                ):
                    continue

                ts = int(item.get("date") or 0)
                dt = (
                    datetime.fromtimestamp(ts, tz=UTC).replace(tzinfo=None)
                    if ts > 0
                    else datetime.now(UTC).replace(tzinfo=None)
                )
                raw = {
                    "gid": str(item.get("gid") or f"{app_id}_{ts}"),
                    "app_id": app_id,
                    "title": title,
                    "contents": contents[:1500],
                    "published_at": dt,
                    "feedlabel": feedlabel,
                }
                enriched = analyze_announcement(raw, is_dlc_app=is_dlc)
                if enriched.get("extracted_sales_milestone") is not None:
                    milestone_items.append(enriched)
                else:
                    regular_items.append(enriched)

            # Always preserve every milestone post found in the 100-post history + recent updates
            seen_gids = {m["gid"] for m in milestone_items}
            combined = list(milestone_items)
            for reg in regular_items:
                if len(combined) >= max(max_keep, len(milestone_items) + 5):
                    break
                if reg["gid"] not in seen_gids:
                    combined.append(reg)

            return combined
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
            logger.warning("Failed to fetch dev announcements for app_id=%s: %s", app_id, exc)
            return []

    async def fetch_app_store_details(
        self, client: httpx.AsyncClient, app_id: int
    ) -> dict[str, Any]:
        """Fetch single-app store metadata from store.steampowered.com/api/appdetails."""
        try:
            resp = await client.get(
                STEAM_STORE_APPDETAILS_URL,
                params={"appids": str(app_id), "cc": "us", "l": "en"},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            payload = resp.json().get(str(app_id), {})
            if not payload.get("success"):
                return {}
            data = payload.get("data", {})
            app_type = str(data.get("type") or "game").lower()
            devs = ", ".join(data.get("developers") or []) or "Unknown"
            pubs = ", ".join(data.get("publishers") or []) or "Unknown"
            genres = ", ".join(
                g.get("description", "")
                for g in (data.get("genres") or [])
                if g.get("description")
            )
            price_overview = data.get("price_overview") or {}
            price_usd = round(int(price_overview.get("final", 0)) / 100.0, 2)
            discount_pct = int(price_overview.get("discount_percent", 0))
            default_yr = current_year()
            rel_date = str((data.get("release_date") or {}).get("date") or default_yr)
            is_free = bool(data.get("is_free", False))
            return {
                "name": str(data.get("name") or f"App {app_id}"),
                "is_dlc": app_type == "dlc",
                "developer": devs,
                "publisher": pubs,
                "genres": genres,
                "price_usd": 0.0 if is_free else price_usd,
                "discount_pct": discount_pct,
                "is_free": is_free,
                "release_date": rel_date,
                "release_year": _extract_year(rel_date, default_yr),
            }
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
            logger.warning("Failed to fetch app store details for app_id=%s: %s", app_id, exc)
            return {}
