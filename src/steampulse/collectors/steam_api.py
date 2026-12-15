"""Asynchronous client for official Valve Steam Store, Review Histograms, UserStats (CCU), and News APIs."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any

import httpx

from steampulse.analytics.milestone_extractor import analyze_announcement
from steampulse.collectors.http_utils import request_with_retry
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

_TOOLTIP_REVIEWS_RE = re.compile(
    r"(\d+)%\s+of\s+the\s+([\d,]+)\s+user\s+reviews", re.IGNORECASE
)
_YEAR_RE = re.compile(r"\b(19\d\d|20\d\d)\b")
_CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")


def _extract_year(date_str: str, default_year: int | None = None) -> int:
    """Extract a 4-digit release year from a Steam release date string."""
    match = _YEAR_RE.search(date_str or "")
    if match:
        return int(match.group(1))
    return default_year if default_year is not None else current_year()


def _is_predominantly_cyrillic(text: str, threshold: float = 0.25) -> bool:
    """Return True when Cyrillic characters exceed `threshold` of alphabetic letters."""
    if not text:
        return False
    cyrillic_count = len(_CYRILLIC_RE.findall(text))
    if cyrillic_count == 0:
        return False
    alpha_count = sum(1 for ch in text if ch.isalpha())
    if alpha_count == 0:
        return False
    return (cyrillic_count / alpha_count) > threshold


class _SteamSearchResultParser(HTMLParser):
    """Structured HTML parser for Steam's search/results infinite-scroll markup."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[dict[str, Any]] = []
        self._current: dict[str, Any] | None = None
        self._anchor_depth = 0
        self._title_depth = 0
        self._released_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        classes = set(attr_map.get("class", "").split())

        if tag == "a" and self._current is None:
            raw_appid = attr_map.get("data-ds-appid", "").strip()
            if "search_result_row" in classes or raw_appid:
                first_id = raw_appid.split(",")[0].strip()
                if first_id.isdigit():
                    self._current = {
                        "app_id": int(first_id),
                        "tag_ids_raw": attr_map.get("data-ds-tagids", ""),
                        "title_parts": [],
                        "released_parts": [],
                        "price_final": None,
                        "discount": None,
                        "review_tooltip": "",
                        "platforms": [],
                    }
                    self._anchor_depth = 1
                    return

        if self._current is None:
            return

        if tag == "a":
            self._anchor_depth += 1

        if tag == "span" and "title" in classes and self._title_depth == 0:
            self._title_depth = 1
        elif self._title_depth > 0:
            self._title_depth += 1

        if tag == "div" and "search_released" in classes and self._released_depth == 0:
            self._released_depth = 1
        elif self._released_depth > 0:
            self._released_depth += 1

        if "data-price-final" in attr_map and attr_map["data-price-final"].isdigit():
            self._current["price_final"] = int(attr_map["data-price-final"])
        if "data-discount" in attr_map and attr_map["data-discount"].isdigit():
            self._current["discount"] = int(attr_map["data-discount"])

        tooltip = attr_map.get("data-tooltip-html", "")
        if tooltip and "user review" in tooltip.lower():
            self._current["review_tooltip"] = tooltip

        if "platform_img" in classes:
            if "win" in classes and "Windows" not in self._current["platforms"]:
                self._current["platforms"].append("Windows")
            if "mac" in classes and "Mac" not in self._current["platforms"]:
                self._current["platforms"].append("Mac")
            if "linux" in classes and "Linux" not in self._current["platforms"]:
                self._current["platforms"].append("Linux")

    def handle_data(self, data: str) -> None:
        if self._current is None:
            return
        if self._title_depth > 0:
            self._current["title_parts"].append(data)
        if self._released_depth > 0:
            self._current["released_parts"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._current is None:
            return
        if self._title_depth > 0:
            self._title_depth -= 1
        if self._released_depth > 0:
            self._released_depth -= 1
        if tag == "a":
            self._anchor_depth -= 1
            if self._anchor_depth <= 0:
                self.rows.append(self._current)
                self._current = None
                self._anchor_depth = 0
                self._title_depth = 0
                self._released_depth = 0


def parse_top_sellers_html(results_html: str) -> list[dict[str, Any]]:
    """Parse Steam Top Sellers HTML rows into normalized raw row dictionaries."""
    parser = _SteamSearchResultParser()
    parser.feed(results_html or "")
    parser.close()
    if parser._current is not None:
        parser.rows.append(parser._current)
    return parser.rows


class SteamAPIClient:
    """Async client for querying Steam Store Top Sellers, Review Histograms, CCU, and Developer News."""

    def __init__(
        self,
        timeout: float = 15.0,
        max_retries: int = 3,
        base_backoff: float = 0.5,
    ) -> None:
        self.timeout = timeout
        self.max_retries = max_retries
        self.base_backoff = base_backoff
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "en-US,en;q=0.9",
        }

    async def _get(
        self,
        client: httpx.AsyncClient,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        retry_counter: dict[str, int] | None = None,
    ) -> httpx.Response:
        return await request_with_retry(
            client,
            "GET",
            url,
            params=params,
            timeout=self.timeout,
            max_retries=self.max_retries,
            base_backoff=self.base_backoff,
            retry_counter=retry_counter,
        )

    async def fetch_popular_tag_map(
        self,
        client: httpx.AsyncClient,
        *,
        retry_counter: dict[str, int] | None = None,
    ) -> dict[int, str]:
        """Fetch the official Steam tagid -> English tag name mapping."""
        try:
            resp = await self._get(
                client, STEAM_POPULAR_TAGS_URL, retry_counter=retry_counter
            )
            resp.raise_for_status()
            data = resp.json()
            return {int(item["tagid"]): str(item["name"]) for item in data if "tagid" in item}
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
            logger.warning("Failed to fetch Steam popular tag map: %s", exc)
            return {}

    async def _fetch_search_results(
        self,
        client: httpx.AsyncClient,
        *,
        limit: int,
        search_filter: str,
        data_source: str,
        assign_ranks: bool,
        start_offset: int = 0,
        max_start: int = 300,
        sort_by: str | None = None,
        exclude_app_ids: set[int] | None = None,
        tag_map: dict[int, str] | None = None,
        retry_counter: dict[str, int] | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch paginated standalone game listings (`category1=998`) from Steam Store search."""
        resolved_tags = (
            tag_map
            if tag_map is not None
            else await self.fetch_popular_tag_map(client, retry_counter=retry_counter)
        )
        collected: list[dict[str, Any]] = []
        seen_app_ids: set[int] = set(exclude_app_ids or set())
        start = start_offset
        page_size = 100

        while len(collected) < limit and start < max_start:
            params: dict[str, str] = {
                "query": "",
                "start": str(start),
                "count": str(page_size),
                "category1": "998",
                "infinite": "1",
                "cc": "us",
                "l": "en",
            }
            if search_filter:
                params["filter"] = search_filter
            if sort_by:
                params["sort_by"] = sort_by

            resp = await self._get(
                client,
                STEAM_SEARCH_RESULTS_URL,
                params=params,
                retry_counter=retry_counter,
            )
            resp.raise_for_status()
            payload = resp.json()
            results_html = payload.get("results_html", "")
            if not results_html:
                break

            parsed_rows = parse_top_sellers_html(results_html)
            if not parsed_rows:
                break

            for row in parsed_rows:
                app_id = int(row["app_id"])
                if app_id in seen_app_ids:
                    continue

                raw_title = "".join(row["title_parts"]).strip()
                name = raw_title if raw_title else f"App {app_id}"

                default_yr = current_year()
                raw_release = "".join(row["released_parts"]).strip()
                release_date = raw_release if raw_release else str(default_yr)
                release_year = _extract_year(release_date, default_year=default_yr)

                price_cents = int(row["price_final"]) if row["price_final"] is not None else 0
                price_usd = round(price_cents / 100.0, 2)
                discount_pct = int(row["discount"]) if row["discount"] is not None else 0

                rev_m = _TOOLTIP_REVIEWS_RE.search(row["review_tooltip"])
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

                platforms = list(row["platforms"]) or ["Windows"]

                tag_names: list[str] = []
                raw_tagids = row["tag_ids_raw"]
                if raw_tagids:
                    try:
                        tid_list = json.loads(raw_tagids)
                        for tid in tid_list:
                            tname = resolved_tags.get(int(tid))
                            if tname and tname not in tag_names:
                                tag_names.append(tname)
                    except (ValueError, TypeError) as exc:
                        logger.debug("Skipping malformed tag IDs for app_id=%s: %s", app_id, exc)

                # Identify Free-to-Play titles accurately even if a paid Prime/Upgrade package exists
                is_free = price_cents == 0 or ("Free to Play" in tag_names[:5])

                seen_app_ids.add(app_id)
                rank = (len(collected) + 1) if assign_ranks else None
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
                        "data_source": data_source,
                    }
                )
                if len(collected) >= limit:
                    break

            start += page_size

        return collected

    async def fetch_top_sellers(
        self,
        client: httpx.AsyncClient,
        limit: int = 100,
        *,
        retry_counter: dict[str, int] | None = None,
    ) -> list[dict[str, Any]]:
        """
        Fetch the top `limit` best-selling games directly from Steam's Top Sellers tab
        (`filter=topsellers&category1=998` where category1=998 filters for standalone games).
        """
        return await self._fetch_search_results(
            client,
            limit=limit,
            search_filter="topsellers",
            data_source="steam_top_sellers",
            assign_ranks=True,
            start_offset=0,
            max_start=300,
            retry_counter=retry_counter,
        )

    async def fetch_broad_sample(
        self,
        client: httpx.AsyncClient,
        limit: int = 50,
        *,
        exclude_app_ids: set[int] | None = None,
        retry_counter: dict[str, int] | None = None,
    ) -> list[dict[str, Any]]:
        """
        Fetch a stratified broader Steam catalog sample across 'New & Trending' (`popularnew`)
        and deeper catalog search strata to mitigate Top-Seller survivorship bias.
        """
        if limit <= 0:
            return []

        tag_map = await self.fetch_popular_tag_map(client, retry_counter=retry_counter)
        seen_ids: set[int] = set(exclude_app_ids or set())
        sampled: list[dict[str, Any]] = []

        # Strata: (filter_name, sort_by, start_offset, max_start, target_fraction)
        strata: list[tuple[str, str | None, int, int, float]] = [
            ("popularnew", None, 0, 200, 0.50),
            ("", "Released_DESC", 100, 400, 0.50),
        ]

        for filter_name, sort_by, start_off, max_start, frac in strata:
            remaining = limit - len(sampled)
            if remaining <= 0:
                break
            quota = remaining if filter_name == "" else max(1, round(limit * frac))
            batch = await self._fetch_search_results(
                client,
                limit=min(quota, remaining),
                search_filter=filter_name,
                sort_by=sort_by,
                data_source="broad_sample",
                assign_ranks=False,
                start_offset=start_off,
                max_start=max_start,
                exclude_app_ids=seen_ids,
                tag_map=tag_map,
                retry_counter=retry_counter,
            )
            for item in batch:
                aid = int(item["app_id"])
                if aid not in seen_ids:
                    seen_ids.add(aid)
                    sampled.append(item)

        return sampled[:limit]

    async def fetch_review_histogram(
        self,
        client: httpx.AsyncClient,
        app_id: int,
        *,
        retry_counter: dict[str, int] | None = None,
    ) -> dict[str, Any]:
        """
        Fetch verified all-time global review totals from Steam's appreviewhistogram endpoint.
        Works reliably without age-gate redirects for both standalone games and DLCs.
        """
        url = STEAM_REVIEW_HISTOGRAM_URL.format(app_id=app_id)
        try:
            resp = await self._get(
                client, url, params={"l": "english"}, retry_counter=retry_counter
            )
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

    async def fetch_current_ccu(
        self,
        client: httpx.AsyncClient,
        app_id: int,
        *,
        retry_counter: dict[str, int] | None = None,
    ) -> int:
        """Fetch live concurrent active players (CCU) from ISteamUserStats."""
        try:
            resp = await self._get(
                client,
                STEAM_CURRENT_PLAYERS_URL,
                params={"appid": str(app_id)},
                retry_counter=retry_counter,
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
        *,
        retry_counter: dict[str, int] | None = None,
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
            resp = await self._get(
                client, STEAM_NEWS_URL, params=params, retry_counter=retry_counter
            )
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
                resp2 = await self._get(
                    client,
                    STEAM_NEWS_URL,
                    params=fallback_params,
                    retry_counter=retry_counter,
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
                    _is_predominantly_cyrillic(title)
                    or _is_predominantly_cyrillic(feedlabel)
                    or _is_predominantly_cyrillic(contents[:500])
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
        self,
        client: httpx.AsyncClient,
        app_id: int,
        *,
        retry_counter: dict[str, int] | None = None,
    ) -> dict[str, Any]:
        """Fetch single-app store metadata from store.steampowered.com/api/appdetails."""
        try:
            resp = await self._get(
                client,
                STEAM_STORE_APPDETAILS_URL,
                params={"appids": str(app_id), "cc": "us", "l": "en"},
                retry_counter=retry_counter,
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
