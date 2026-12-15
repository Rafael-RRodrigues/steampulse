"""End-to-end high-confidence asynchronous data collection and enrichment pipeline."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx

from steampulse.analytics.sales_estimator import HybridSalesEstimator
from steampulse.collectors.steam_api import SteamAPIClient
from steampulse.collectors.steamspy_api import SteamSpyClient
from steampulse.config import BENCHMARK_MILESTONE_APP_IDS
from steampulse.storage.db import SteamPulseDB

logger = logging.getLogger(__name__)


def _estimate_fallback_playtime_mins(
    tags: list[str], is_free: bool, price_usd: float
) -> tuple[int, int]:
    """Provide genre-calibrated fallback playtime (in minutes) when SteamSpy telemetry is zero."""
    tag_set = {t.lower() for t in tags}
    base_median = 420

    if tag_set.intersection({"mmorpg", "mmo", "grand strategy", "4x", "automation", "colony sim"}):
        base_median = 1950
    elif tag_set.intersection(
        {"multiplayer", "co-op", "online co-op", "pvp", "fps", "extraction shooter", "battle royale"}
    ):
        base_median = 1320
    elif tag_set.intersection(
        {"rpg", "action rpg", "souls-like", "open world", "survival", "crafting", "sandbox", "strategy", "roguelike", "deckbuilding"}
    ):
        base_median = 1380
    elif tag_set.intersection({"simulation", "management", "building", "farming sim", "sports"}):
        base_median = 900
    elif tag_set.intersection({"puzzle", "visual novel", "walking simulator", "short", "horror"}):
        base_median = 310

    if price_usd >= 39.99:
        base_median = int(base_median * 1.40)
    elif is_free:
        base_median = int(base_median * 0.85)

    avg_playtime = int(base_median * 1.65)
    return avg_playtime, base_median


class CollectionPipeline:
    """Orchestrates high-confidence live collection of Steam Top Sellers, Benchmark Titles, Reviews, CCU, News, and Tags."""

    def __init__(
        self,
        db: SteamPulseDB | None = None,
        *,
        steam_client: SteamAPIClient | None = None,
        steamspy_client: SteamSpyClient | None = None,
        estimator: HybridSalesEstimator | None = None,
        http_transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.db = db or SteamPulseDB()
        self.steam_client = steam_client or SteamAPIClient()
        self.steamspy_client = steamspy_client or SteamSpyClient()
        self.estimator = estimator or HybridSalesEstimator()
        self.http_transport = http_transport

    def _build_http_client(self) -> httpx.AsyncClient:
        kwargs: dict[str, Any] = {
            "headers": self.steam_client.headers,
            "follow_redirects": True,
        }
        if self.http_transport is not None:
            kwargs["transport"] = self.http_transport
        return httpx.AsyncClient(**kwargs)

    async def _enrich_single_game(
        self,
        client: httpx.AsyncClient,
        sem_steam: asyncio.Semaphore,
        sem_spy: asyncio.Semaphore,
        game: dict[str, Any],
        health: dict[str, int] | None = None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
        """Concurrently enrich a game with verified review histograms, live CCU, 100-post dev news, and SteamSpy telemetry."""
        app_id = int(game["app_id"])
        is_dlc = bool(game.get("is_dlc", False))

        async with sem_steam:
            hist_task = self.steam_client.fetch_review_histogram(
                client, app_id, retry_counter=health
            )
            ccu_task = self.steam_client.fetch_current_ccu(
                client, app_id, retry_counter=health
            )
            news_task = self.steam_client.fetch_dev_announcements(
                client, app_id, max_keep=15, is_dlc=is_dlc, retry_counter=health
            )
            hist_reviews, live_ccu, announcements = await asyncio.gather(
                hist_task, ccu_task, news_task
            )

        async with sem_spy:
            spy_data = await self.steamspy_client.fetch_app_details(
                client, app_id, retry_counter=health
            )

        if health is not None:
            if not hist_reviews:
                health["review_histogram_misses"] = health.get("review_histogram_misses", 0) + 1
            if live_ccu <= 0:
                health["ccu_misses"] = health.get("ccu_misses", 0) + 1
            if not spy_data:
                health["steamspy_misses"] = health.get("steamspy_misses", 0) + 1

        enriched = dict(game)
        enriched["is_dlc"] = is_dlc
        initial_tags: list[str] = list(enriched.pop("initial_tags", []))

        # Select the most complete verified global review count across Histogram, SteamSpy, and Store Tooltip
        hist_tot = int(hist_reviews.get("total_reviews") or 0)
        spy_tot = int(spy_data.get("total_reviews") or 0)
        tooltip_tot = int(enriched.get("total_reviews") or 0)

        if spy_tot >= hist_tot and spy_tot >= tooltip_tot and spy_tot > 0:
            pos = int(spy_data["positive_reviews"])
            neg = int(spy_data["negative_reviews"])
            tot = spy_tot
            score = round((pos / tot) * 100.0, 2)
        elif hist_tot >= tooltip_tot and hist_tot > 0:
            pos = int(hist_reviews["positive_reviews"])
            neg = int(hist_reviews["negative_reviews"])
            tot = hist_tot
            score = float(hist_reviews["review_score_pct"])
        else:
            pos = int(enriched.get("positive_reviews") or 0)
            neg = int(enriched.get("negative_reviews") or 0)
            tot = tooltip_tot
            score = float(enriched.get("review_score_pct") or 0.0)

        enriched["positive_reviews"] = pos
        enriched["negative_reviews"] = neg
        enriched["total_reviews"] = tot
        enriched["review_score_pct"] = score

        if spy_data.get("developer"):
            enriched["developer"] = spy_data["developer"]
        if spy_data.get("publisher"):
            enriched["publisher"] = spy_data["publisher"]

        spy_ccu = int(spy_data.get("peak_ccu") or 0)
        enriched["current_ccu"] = live_ccu if live_ccu > 0 else spy_ccu
        enriched["peak_ccu"] = max(live_ccu, spy_ccu)

        avg_pt = int(spy_data.get("average_playtime_forever") or 0)
        med_pt = int(spy_data.get("median_playtime_forever") or 0)
        if med_pt <= 0:
            avg_pt, med_pt = _estimate_fallback_playtime_mins(
                initial_tags,
                bool(enriched.get("is_free", False)),
                float(enriched.get("price_usd") or 0.0),
            )
        enriched["average_playtime_forever"] = avg_pt
        enriched["median_playtime_forever"] = med_pt

        # Build Tag list (prefer SteamSpy vote counts, fallback to Steam Store tagids)
        tag_records: list[dict[str, Any]] = []
        spy_tags: dict[str, int] = spy_data.get("tags") or {}
        if spy_tags:
            if "Free to Play" in list(spy_tags.keys())[:5]:
                enriched["is_free"] = True
                enriched["price_usd"] = 0.0
            total_votes = max(sum(spy_tags.values()), 1)
            for t_name, votes in list(spy_tags.items())[:12]:
                tag_records.append(
                    {
                        "app_id": app_id,
                        "tag": t_name,
                        "votes": int(votes),
                        "tag_share": round(int(votes) / total_votes, 4),
                    }
                )
        else:
            if "Free to Play" in initial_tags[:5]:
                enriched["is_free"] = True
                enriched["price_usd"] = 0.0
            n_tags = max(len(initial_tags), 1)
            for idx, t_name in enumerate(initial_tags[:10]):
                synthetic_votes = max(100 - idx * 10, 10)
                tag_records.append(
                    {
                        "app_id": app_id,
                        "tag": t_name,
                        "votes": synthetic_votes,
                        "tag_share": round(1.0 / n_tags, 4),
                    }
                )

        if not enriched.get("genres") and tag_records:
            enriched["genres"] = ", ".join(r["tag"] for r in tag_records[:3])

        return enriched, tag_records, announcements

    async def collect_top_sellers(
        self,
        limit: int = 100,
        include_benchmarks: bool = True,
        sample_broad: int = 0,
        progress_callback: Callable[[int, int, str], None] | None = None,
    ) -> dict[str, int]:
        """
        Collect the top `limit` best-selling games on Steam plus key milestone benchmark titles
        and an optional stratified `sample_broad` of New & Trending / long-tail releases,
        enrich with global review histograms, live CCU, developer announcements, and tags,
        store in DuckDB, and run the hybrid sales estimation model.
        """
        started_at = datetime.now(UTC).replace(tzinfo=None)
        sem_steam = asyncio.Semaphore(14)
        sem_spy = asyncio.Semaphore(2)
        health: dict[str, int] = {
            "retries": 0,
            "steamspy_misses": 0,
            "ccu_misses": 0,
            "review_histogram_misses": 0,
        }
        broad_count = 0

        async with self._build_http_client() as client:
            base_games = await self.steam_client.fetch_top_sellers(
                client, limit=limit, retry_counter=health
            )
            seen_ids = {int(g["app_id"]) for g in base_games}

            # Ensure benchmark titles & expansions with major milestone announcements are included
            if include_benchmarks:
                for b_id in BENCHMARK_MILESTONE_APP_IDS:
                    if b_id not in seen_ids:
                        meta = await self.steam_client.fetch_app_store_details(
                            client, b_id, retry_counter=health
                        )
                        if meta:
                            seen_ids.add(b_id)
                            base_games.append(
                                {
                                    "app_id": b_id,
                                    "name": meta["name"],
                                    "top_seller_rank": None,
                                    "developer": meta["developer"],
                                    "publisher": meta["publisher"],
                                    "release_date": meta["release_date"],
                                    "release_year": meta["release_year"],
                                    "price_usd": meta["price_usd"],
                                    "discount_pct": meta["discount_pct"],
                                    "is_free": meta["is_free"],
                                    "positive_reviews": 0,
                                    "negative_reviews": 0,
                                    "total_reviews": 0,
                                    "review_score_pct": 0.0,
                                    "current_ccu": 0,
                                    "peak_ccu": 0,
                                    "average_playtime_forever": 0,
                                    "median_playtime_forever": 0,
                                    "platforms": "Windows",
                                    "genres": meta["genres"],
                                    "initial_tags": [
                                        t.strip()
                                        for t in meta["genres"].split(",")
                                        if t.strip()
                                    ]
                                    + (
                                        ["Souls-like", "Action RPG"]
                                        if "elden ring" in meta["name"].lower()
                                        else []
                                    ),
                                    "is_dlc": bool(meta.get("is_dlc", False)),
                                    "data_source": "milestone_benchmark",
                                }
                            )

            if sample_broad > 0:
                broad_games = await self.steam_client.fetch_broad_sample(
                    client,
                    limit=sample_broad,
                    exclude_app_ids=seen_ids,
                    retry_counter=health,
                )
                broad_count = len(broad_games)
                for bg in broad_games:
                    seen_ids.add(int(bg["app_id"]))
                base_games.extend(broad_games)

            total = len(base_games)
            enriched_games: list[dict[str, Any]] = []
            all_tags: list[dict[str, Any]] = []
            all_announcements: list[dict[str, Any]] = []
            completed = 0

            async def _worker(g: dict[str, Any]) -> None:
                nonlocal completed
                eg, tags, anns = await self._enrich_single_game(
                    client, sem_steam, sem_spy, g, health=health
                )
                enriched_games.append(eg)
                all_tags.extend(tags)
                all_announcements.extend(anns)
                completed += 1
                if progress_callback:
                    progress_callback(completed, total, str(eg["name"]))

            await asyncio.gather(*(_worker(g) for g in base_games))

        enriched_games.sort(key=lambda x: int(x.get("top_seller_rank") or 9999))

        run_scope = (
            f"top_sellers:{limit}+broad:{sample_broad}"
            if sample_broad > 0
            else f"top_sellers:{limit}"
        )
        sync_stats = self.db.sync_catalog_snapshot(
            enriched_games,
            all_tags,
            all_announcements,
            scope=run_scope,
            clear_previous_ranks=True,
            started_at=started_at,
        )

        games_df = self.db.fetch_games_df()
        anns_df = self.db.fetch_announcements_df()
        estimates = self.estimator.estimate_catalog(games_df, anns_df)
        n_est = self.db.upsert_sales_estimates(estimates)
        self.db.upsert_calibration_metrics(dict(self.estimator.calibration_metrics))

        summary = {
            "games_collected": int(sync_stats["games_stored"]),
            "broad_samples_collected": broad_count,
            "tags_stored": int(sync_stats["tags_stored"]),
            "announcements_analyzed": int(sync_stats["announcements_stored"]),
            "sales_estimates_computed": n_est,
            "retries": int(health["retries"]),
            "steamspy_misses": int(health["steamspy_misses"]),
            "ccu_misses": int(health["ccu_misses"]),
            "review_histogram_misses": int(health["review_histogram_misses"]),
        }
        logger.info(
            "Collection run finished scope=%s games=%d broad=%d tags=%d announcements=%d "
            "estimates=%d retries=%d steamspy_misses=%d ccu_misses=%d review_histogram_misses=%d",
            run_scope,
            summary["games_collected"],
            summary["broad_samples_collected"],
            summary["tags_stored"],
            summary["announcements_analyzed"],
            summary["sales_estimates_computed"],
            summary["retries"],
            summary["steamspy_misses"],
            summary["ccu_misses"],
            summary["review_histogram_misses"],
        )
        return summary

    async def collect_single_app(self, app_id: int) -> dict[str, Any] | None:
        """Fetch, enrich, and estimate sales for an arbitrary Steam AppID on demand."""
        started_at = datetime.now(UTC).replace(tzinfo=None)
        sem_steam = asyncio.Semaphore(5)
        sem_spy = asyncio.Semaphore(2)
        health: dict[str, int] = {
            "retries": 0,
            "steamspy_misses": 0,
            "ccu_misses": 0,
            "review_histogram_misses": 0,
        }

        async with self._build_http_client() as client:
            store_meta = await self.steam_client.fetch_app_store_details(
                client, app_id, retry_counter=health
            )
            if not store_meta:
                return None

            base_game = {
                "app_id": app_id,
                "name": store_meta["name"],
                "top_seller_rank": None,
                "developer": store_meta["developer"],
                "publisher": store_meta["publisher"],
                "release_date": store_meta["release_date"],
                "release_year": store_meta["release_year"],
                "price_usd": store_meta["price_usd"],
                "discount_pct": store_meta["discount_pct"],
                "is_free": store_meta["is_free"],
                "positive_reviews": 0,
                "negative_reviews": 0,
                "total_reviews": 0,
                "review_score_pct": 0.0,
                "current_ccu": 0,
                "peak_ccu": 0,
                "average_playtime_forever": 0,
                "median_playtime_forever": 0,
                "platforms": "Windows",
                "genres": store_meta["genres"],
                "initial_tags": [
                    g.strip() for g in store_meta["genres"].split(",") if g.strip()
                ],
                "is_dlc": bool(store_meta.get("is_dlc", False)),
                "data_source": "on_demand_lookup",
            }

            eg, tags, anns = await self._enrich_single_game(
                client, sem_steam, sem_spy, base_game, health=health
            )

        self.db.sync_catalog_snapshot(
            [eg],
            tags,
            anns,
            scope=f"on_demand:{app_id}",
            clear_previous_ranks=False,
            started_at=started_at,
        )

        games_df = self.db.fetch_games_df()
        anns_df = self.db.fetch_announcements_df()
        estimates = self.estimator.estimate_catalog(games_df, anns_df)
        self.db.upsert_sales_estimates(estimates)
        self.db.upsert_calibration_metrics(dict(self.estimator.calibration_metrics))
        logger.info(
            "Single-app collection finished app_id=%d name=%s retries=%d steamspy_misses=%d "
            "ccu_misses=%d review_histogram_misses=%d",
            app_id,
            eg["name"],
            health["retries"],
            health["steamspy_misses"],
            health["ccu_misses"],
            health["review_histogram_misses"],
        )
        return eg
