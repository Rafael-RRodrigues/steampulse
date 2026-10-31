"""Asynchronous client for official Valve Steam Store, Reviews, UserStats (CCU), and News APIs."""

from __future__ import annotations

import html
import json
import re
from datetime import datetime, timezone
from typing import Any

import httpx

from steampulse.analytics.milestone_extractor import analyze_announcement
from steampulse.config import (
    STEAM_APPREVIEWS_URL,
    STEAM_CURRENT_PLAYERS_URL,
    STEAM_NEWS_URL,
    STEAM_POPULAR_TAGS_URL,
    STEAM_SEARCH_RESULTS_URL,
    STEAM_STORE_APPDETAILS_URL,
)

_ROW_SPLIT_RE = re.compile(r'<a\s+href="https://store\.steampowered\.com/app/[^"]+"[^>]*>', re.DOTALL)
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


def _extract_year(date_str: str, default_year: int = 2026) -> int:
    """Extract a 4-digit release year from a Steam release date string."""
    match = _YEAR_RE.search(date_str or "")
    if match:
        return int(match.group(1))
    return default_year


class SteamAPIClient:
    """Async client for querying Steam Store Top Sellers, Reviews, CCU, and Developer News."""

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
        except Exception:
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

            # Split each <a ... class="search_result_row"> block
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
                release_date = html.unescape(rel_m.group(1).strip()) if rel_m else "2026"
                release_year = _extract_year(release_date, default_year=2026)

                price_m = _PRICE_FINAL_RE.search(block)
                price_cents = int(price_m.group(1)) if price_m else 0
                price_usd = round(price_cents / 100.0, 2)
                is_free = price_cents == 0

                disc_m = _DISCOUNT_RE.search(block)
                discount_pct = int(disc_m.group(1)) if disc_m else 0

                # Extract review summary from tooltip if present
                rev_m = _TOOLTIP_REVIEWS_RE.search(block)
                if rev_m:
                    score_pct = float(rev_m.group(1))
                    tot_reviews = int(rev_m.group(2).replace(",", ""))
                    pos_reviews = int(round(tot_reviews * (score_pct / 100.0)))
                    neg_reviews = max(0, tot_reviews - pos_reviews)
                else:
                    score_pct = 0.0
                    tot_reviews = 0
                    pos_reviews = 0
                    neg_reviews = 0

                # Platforms
                platforms = []
                if "platform_img win" in block:
                    platforms.append("Windows")
                if "platform_img mac" in block:
                    platforms.append("Mac")
                if "platform_img linux" in block:
                    platforms.append("Linux")
                if not platforms:
                    platforms.append("Windows")

                # Tags from data-ds-tagids
                tag_names: list[str] = []
                tagids_m = _TAGIDS_RE.search(block)
                if tagids_m:
                    try:
                        tid_list = json.loads(tagids_m.group(1))
                        for tid in tid_list:
                            tname = tag_map.get(int(tid))
                            if tname and tname not in tag_names:
                                tag_names.append(tname)
                    except Exception:
                        pass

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
                        "price_usd": price_usd,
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
                        "data_source": "steam_top_sellers",
                    }
                )
                if len(collected) >= limit:
                    break

            start += page_size

        return collected

    async def fetch_global_reviews(
        self, client: httpx.AsyncClient, app_id: int
    ) -> dict[str, Any]:
        """Fetch global all-language review counts from the official Steam appreviews endpoint."""
        url = STEAM_APPREVIEWS_URL.format(app_id=app_id)
        params = {
            "json": "1",
            "language": "all",
            "purchase_type": "all",
            "num_per_page": "0",
        }
        try:
            resp = await client.get(url, params=params, timeout=self.timeout)
            resp.raise_for_status()
            summary = resp.json().get("query_summary", {})
            pos = int(summary.get("total_positive") or 0)
            neg = int(summary.get("total_negative") or 0)
            tot = int(summary.get("total_reviews") or (pos + neg))
            score = round((pos / tot) * 100.0, 2) if tot > 0 else 0.0
            return {
                "positive_reviews": pos,
                "negative_reviews": neg,
                "total_reviews": tot,
                "review_score_pct": score,
            }
        except Exception:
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
        except Exception:
            return 0

    async def fetch_dev_announcements(
        self, client: httpx.AsyncClient, app_id: int, count: int = 8
    ) -> list[dict[str, Any]]:
        """
        Fetch recent official developer announcements and patch notes from ISteamNews in English.
        Excludes non-English syndicated RSS feeds (such as PlayGround.ru / Gamemag.ru).
        """
        params = {
            "appid": str(app_id),
            "count": str(max(count * 3, 25)),
            "maxlength": "900",
            "format": "json",
        }
        cyrillic_re = re.compile(r"[\u0400-\u04FF]")
        try:
            resp = await client.get(STEAM_NEWS_URL, params=params, timeout=self.timeout)
            resp.raise_for_status()
            newsitems = resp.json().get("appnews", {}).get("newsitems", [])

            official_items: list[dict[str, Any]] = []
            fallback_en_items: list[dict[str, Any]] = []

            for item in newsitems:
                title = str(item.get("title") or "")
                contents = str(item.get("contents") or "")
                feedlabel = str(item.get("feedlabel") or "Community Announcements")
                feedname = str(item.get("feedname") or "")

                # Skip Russian / Cyrillic external syndication feeds
                if (
                    cyrillic_re.search(title)
                    or cyrillic_re.search(feedlabel)
                    or cyrillic_re.search(contents[:300])
                ):
                    continue

                ts = int(item.get("date") or 0)
                dt = (
                    datetime.fromtimestamp(ts, tz=timezone.utc).replace(tzinfo=None)
                    if ts > 0
                    else datetime.now(timezone.utc).replace(tzinfo=None)
                )
                raw = {
                    "gid": str(item.get("gid") or f"{app_id}_{ts}"),
                    "app_id": app_id,
                    "title": title,
                    "contents": contents,
                    "published_at": dt,
                    "feedlabel": feedlabel,
                }
                enriched = analyze_announcement(raw)
                if feedname == "steam_community_announcements" or feedlabel == "Community Announcements":
                    official_items.append(enriched)
                else:
                    fallback_en_items.append(enriched)

            combined = official_items + fallback_en_items
            return combined[:count]
        except Exception:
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
            devs = ", ".join(data.get("developers") or []) or "Unknown"
            pubs = ", ".join(data.get("publishers") or []) or "Unknown"
            genres = ", ".join(g.get("description", "") for g in (data.get("genres") or []) if g.get("description"))
            price_overview = data.get("price_overview") or {}
            price_usd = round(int(price_overview.get("final", 0)) / 100.0, 2)
            discount_pct = int(price_overview.get("discount_percent", 0))
            rel_date = str((data.get("release_date") or {}).get("date") or "2026")
            return {
                "name": str(data.get("name") or f"App {app_id}"),
                "developer": devs,
                "publisher": pubs,
                "genres": genres,
                "price_usd": price_usd,
                "discount_pct": discount_pct,
                "is_free": bool(data.get("is_free", False)),
                "release_date": rel_date,
                "release_year": _extract_year(rel_date, 2026),
            }
        except Exception:
            return {}
