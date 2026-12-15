"""Static GitHub Pages dashboard exporter for SteamPulse."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from steampulse.analytics.sales_estimator import HybridSalesEstimator
from steampulse.analytics.trend_analyzer import BROAD_DESCRIPTOR_TAGS, MarketTrendAnalyzer
from steampulse.config import (
    AVERAGE_DISCOUNT_REALIZATION,
    DEFAULT_DB_PATH,
    PRICE_TIER_AA_MAX,
    PRICE_TIER_INDIE_MAX,
    PRICE_TIER_MID_MAX,
    REFUND_AND_VAT_FACTOR,
    REGIONAL_PRICING_FACTOR,
    STEAM_PLATFORM_CUT,
    STEAM_TIER2_CUT,
    STEAM_TIER2_THRESHOLD_USD,
    STEAM_TIER3_CUT,
    STEAM_TIER3_THRESHOLD_USD,
    current_year,
)
from steampulse.storage.db import SteamPulseDB

logger = logging.getLogger(__name__)


def _json_safe(obj: Any) -> Any:
    """Convert datetime/path/numpy-like values cleanly to JSON-serializable primitives."""
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, Path):
        return str(obj)
    if hasattr(obj, "item"):
        return obj.item()
    return str(obj)


def _seed_demo_catalog(db: SteamPulseDB) -> None:
    """Populate a representative sample catalog when exporting without a live DuckDB snapshot."""
    ref_year = current_year()
    demo_games: list[dict[str, Any]] = [
        {
            "app_id": 1245620,
            "name": "ELDEN RING",
            "top_seller_rank": 1,
            "developer": "FromSoftware Inc.",
            "publisher": "Bandai Namco Entertainment",
            "release_date": "Feb 24, 2022",
            "release_year": 2022,
            "price_usd": 59.99,
            "discount_pct": 0,
            "is_free": False,
            "is_dlc": False,
            "positive_reviews": 710_000,
            "negative_reviews": 55_000,
            "total_reviews": 765_000,
            "current_ccu": 48_500,
            "peak_ccu": 95_000,
            "average_playtime_forever": 6400,
            "median_playtime_forever": 4200,
            "platforms": "Windows",
            "genres": "Action RPG, Souls-like, Open World",
            "data_source": "demo_snapshot",
        },
        {
            "app_id": 1623730,
            "name": "Palworld",
            "top_seller_rank": 2,
            "developer": "Pocketpair",
            "publisher": "Pocketpair",
            "release_date": "Jan 19, 2024",
            "release_year": 2024,
            "price_usd": 29.99,
            "discount_pct": 0,
            "is_free": False,
            "is_dlc": False,
            "positive_reviews": 325_000,
            "negative_reviews": 22_000,
            "total_reviews": 347_000,
            "current_ccu": 41_200,
            "peak_ccu": 85_000,
            "average_playtime_forever": 3800,
            "median_playtime_forever": 2400,
            "platforms": "Windows",
            "genres": "Survival, Crafting, Creature Collector",
            "data_source": "demo_snapshot",
        },
        {
            "app_id": 2379780,
            "name": "Balatro",
            "top_seller_rank": 3,
            "developer": "LocalThunk",
            "publisher": "Playstack",
            "release_date": "Feb 20, 2024",
            "release_year": 2024,
            "price_usd": 14.99,
            "discount_pct": 0,
            "is_free": False,
            "is_dlc": False,
            "positive_reviews": 135_000,
            "negative_reviews": 3_200,
            "total_reviews": 138_200,
            "current_ccu": 19_400,
            "peak_ccu": 34_000,
            "average_playtime_forever": 2900,
            "median_playtime_forever": 1650,
            "platforms": "Windows, Mac",
            "genres": "Roguelike, Deckbuilding, Card Game",
            "data_source": "demo_snapshot",
        },
        {
            "app_id": 1771300,
            "name": "Kingdom Come: Deliverance II",
            "top_seller_rank": 4,
            "developer": "Warhorse Studios",
            "publisher": "Deep Silver",
            "release_date": "Feb 4, 2025",
            "release_year": 2025,
            "price_usd": 59.99,
            "discount_pct": 0,
            "is_free": False,
            "is_dlc": False,
            "positive_reviews": 98_000,
            "negative_reviews": 7_500,
            "total_reviews": 105_500,
            "current_ccu": 36_800,
            "peak_ccu": 72_000,
            "average_playtime_forever": 4100,
            "median_playtime_forever": 2700,
            "platforms": "Windows",
            "genres": "Action RPG, Historical, Open World",
            "data_source": "demo_snapshot",
        },
        {
            "app_id": 1203620,
            "name": "Enshrouded",
            "top_seller_rank": 5,
            "developer": "Keen Games GmbH",
            "publisher": "Keen Games GmbH",
            "release_date": "Jan 24, 2024",
            "release_year": 2024,
            "price_usd": 29.99,
            "discount_pct": 20,
            "is_free": False,
            "is_dlc": False,
            "positive_reviews": 68_000,
            "negative_reviews": 10_500,
            "total_reviews": 78_500,
            "current_ccu": 14_300,
            "peak_ccu": 26_000,
            "average_playtime_forever": 2800,
            "median_playtime_forever": 1750,
            "platforms": "Windows",
            "genres": "Survival, Crafting, Base Building",
            "data_source": "demo_snapshot",
        },
        {
            "app_id": 2778580,
            "name": "ELDEN RING Shadow of the Erdtree",
            "top_seller_rank": 6,
            "developer": "FromSoftware Inc.",
            "publisher": "Bandai Namco Entertainment",
            "release_date": "Jun 20, 2024",
            "release_year": 2024,
            "price_usd": 39.99,
            "discount_pct": 0,
            "is_free": False,
            "is_dlc": True,
            "positive_reviews": 64_000,
            "negative_reviews": 22_000,
            "total_reviews": 86_000,
            "current_ccu": 12_000,
            "peak_ccu": 25_000,
            "average_playtime_forever": 2200,
            "median_playtime_forever": 1500,
            "platforms": "Windows",
            "genres": "Souls-like, Action RPG, Dark Fantasy",
            "data_source": "demo_snapshot",
        },
        {
            "app_id": 1145350,
            "name": "Hades II",
            "top_seller_rank": 7,
            "developer": "Supergiant Games",
            "publisher": "Supergiant Games",
            "release_date": "May 6, 2024",
            "release_year": 2024,
            "price_usd": 29.99,
            "discount_pct": 0,
            "is_free": False,
            "is_dlc": False,
            "positive_reviews": 78_000,
            "negative_reviews": 4_200,
            "total_reviews": 82_200,
            "current_ccu": 16_500,
            "peak_ccu": 31_000,
            "average_playtime_forever": 2400,
            "median_playtime_forever": 1400,
            "platforms": "Windows, Mac",
            "genres": "Roguelike, Action Roguelike, Hack and Slash",
            "data_source": "demo_snapshot",
        },
        {
            "app_id": 646570,
            "name": "Slay the Spire",
            "top_seller_rank": 8,
            "developer": "Mega Crit",
            "publisher": "Mega Crit",
            "release_date": "Jan 23, 2019",
            "release_year": 2019,
            "price_usd": 24.99,
            "discount_pct": 0,
            "is_free": False,
            "is_dlc": False,
            "positive_reviews": 168_000,
            "negative_reviews": 4_100,
            "total_reviews": 172_100,
            "current_ccu": 13_900,
            "peak_ccu": 21_000,
            "average_playtime_forever": 5400,
            "median_playtime_forever": 2300,
            "platforms": "Windows, Mac, Linux",
            "genres": "Roguelike, Deckbuilding, Turn-Based Strategy",
            "data_source": "demo_snapshot",
        },
        {
            "app_id": 730,
            "name": "Counter-Strike 2",
            "top_seller_rank": 9,
            "developer": "Valve",
            "publisher": "Valve",
            "release_date": "Aug 21, 2012",
            "release_year": 2012,
            "price_usd": 0.0,
            "discount_pct": 0,
            "is_free": True,
            "is_dlc": False,
            "positive_reviews": 7_450_000,
            "negative_reviews": 1_120_000,
            "total_reviews": 8_570_000,
            "current_ccu": 980_000,
            "peak_ccu": 1_450_000,
            "average_playtime_forever": 24_000,
            "median_playtime_forever": 8_400,
            "platforms": "Windows, Linux",
            "genres": "FPS, Tactical, Competitive",
            "data_source": "demo_snapshot",
        },
        {
            "app_id": 2358720,
            "name": "Black Myth: Wukong",
            "top_seller_rank": 10,
            "developer": "Game Science",
            "publisher": "Game Science",
            "release_date": "Aug 19, 2024",
            "release_year": 2024,
            "price_usd": 59.99,
            "discount_pct": 0,
            "is_free": False,
            "is_dlc": False,
            "positive_reviews": 815_000,
            "negative_reviews": 32_000,
            "total_reviews": 847_000,
            "current_ccu": 44_000,
            "peak_ccu": 92_000,
            "average_playtime_forever": 3100,
            "median_playtime_forever": 2200,
            "platforms": "Windows",
            "genres": "Action RPG, Souls-like, Mythology",
            "data_source": "demo_snapshot",
        },
        {
            "app_id": 892970,
            "name": "Valheim",
            "top_seller_rank": 11,
            "developer": "Iron Gate AB",
            "publisher": "Coffee Stain Publishing",
            "release_date": "Feb 2, 2021",
            "release_year": 2021,
            "price_usd": 19.99,
            "discount_pct": 0,
            "is_free": False,
            "is_dlc": False,
            "positive_reviews": 430_000,
            "negative_reviews": 22_000,
            "total_reviews": 452_000,
            "current_ccu": 24_000,
            "peak_ccu": 48_000,
            "average_playtime_forever": 4600,
            "median_playtime_forever": 2600,
            "platforms": "Windows, Mac, Linux",
            "genres": "Survival, Crafting, Base Building",
            "data_source": "demo_snapshot",
        },
        {
            "app_id": 1942280,
            "name": "Brotato",
            "top_seller_rank": 12,
            "developer": "Blobfish",
            "publisher": "Blobfish",
            "release_date": "Jun 23, 2023",
            "release_year": 2023,
            "price_usd": 4.99,
            "discount_pct": 0,
            "is_free": False,
            "is_dlc": False,
            "positive_reviews": 94_000,
            "negative_reviews": 2_800,
            "total_reviews": 96_800,
            "current_ccu": 11_200,
            "peak_ccu": 19_000,
            "average_playtime_forever": 1850,
            "median_playtime_forever": 1150,
            "platforms": "Windows, Linux",
            "genres": "Roguelike, Action Roguelike, Arena Shooter",
            "data_source": "demo_snapshot",
        },
        {
            "app_id": 553850,
            "name": "HELLDIVERS 2",
            "top_seller_rank": 13,
            "developer": "Arrowhead Game Studios",
            "publisher": "PlayStation Publishing LLC",
            "release_date": "Feb 8, 2024",
            "release_year": 2024,
            "price_usd": 39.99,
            "discount_pct": 0,
            "is_free": False,
            "is_dlc": False,
            "positive_reviews": 530_000,
            "negative_reviews": 150_000,
            "total_reviews": 680_000,
            "current_ccu": 42_000,
            "peak_ccu": 78_000,
            "average_playtime_forever": 3100,
            "median_playtime_forever": 1900,
            "platforms": "Windows",
            "genres": "Online Co-Op, Third-Person Shooter, Action",
            "data_source": "demo_snapshot",
        },
        {
            "app_id": 1086940,
            "name": "Baldur's Gate 3",
            "top_seller_rank": 14,
            "developer": "Larian Studios",
            "publisher": "Larian Studios",
            "release_date": "Aug 3, 2023",
            "release_year": 2023,
            "price_usd": 59.99,
            "discount_pct": 0,
            "is_free": False,
            "is_dlc": False,
            "positive_reviews": 615_000,
            "negative_reviews": 22_000,
            "total_reviews": 637_000,
            "current_ccu": 58_000,
            "peak_ccu": 98_000,
            "average_playtime_forever": 7200,
            "median_playtime_forever": 4400,
            "platforms": "Windows, Mac",
            "genres": "CRPG, Action RPG, Story Rich",
            "data_source": "demo_snapshot",
        },
        {
            "app_id": 413150,
            "name": "Stardew Valley",
            "top_seller_rank": 15,
            "developer": "ConcernedApe",
            "publisher": "ConcernedApe",
            "release_date": "Feb 26, 2016",
            "release_year": 2016,
            "price_usd": 14.99,
            "discount_pct": 0,
            "is_free": False,
            "is_dlc": False,
            "positive_reviews": 710_000,
            "negative_reviews": 12_000,
            "total_reviews": 722_000,
            "current_ccu": 65_000,
            "peak_ccu": 110_000,
            "average_playtime_forever": 5600,
            "median_playtime_forever": 2900,
            "platforms": "Windows, Mac, Linux",
            "genres": "Farming Sim, Life Sim, Pixel Graphics",
            "data_source": "demo_snapshot",
        },
        {
            "app_id": 548430,
            "name": "Deep Rock Galactic",
            "top_seller_rank": 16,
            "developer": "Ghost Ship Games",
            "publisher": "Coffee Stain Publishing",
            "release_date": "May 13, 2020",
            "release_year": 2020,
            "price_usd": 29.99,
            "discount_pct": 0,
            "is_free": False,
            "is_dlc": False,
            "positive_reviews": 265_000,
            "negative_reviews": 7_500,
            "total_reviews": 272_500,
            "current_ccu": 15_800,
            "peak_ccu": 29_000,
            "average_playtime_forever": 4200,
            "median_playtime_forever": 2100,
            "platforms": "Windows",
            "genres": "Co-op, FPS, Procedural Generation",
            "data_source": "demo_snapshot",
        },
    ]

    tag_map = {
        1245620: ["Souls-like", "Action RPG", "Open World", "Dark Fantasy"],
        1623730: ["Survival", "Crafting", "Base Building", "Creature Collector", "Open World"],
        2379780: ["Roguelike", "Deckbuilding", "Card Game", "Turn-Based Strategy"],
        1771300: ["Action RPG", "Open World", "Medieval", "Survival"],
        1203620: ["Survival", "Crafting", "Base Building", "Action RPG", "Open World"],
        2778580: ["Souls-like", "Action RPG", "Dark Fantasy"],
        1145350: ["Roguelike", "Action Roguelike", "Hack and Slash"],
        646570: ["Roguelike", "Deckbuilding", "Card Game", "Turn-Based Strategy"],
        730: ["FPS", "Tactical", "Competitive", "Free to Play"],
        2358720: ["Souls-like", "Action RPG", "Hack and Slash"],
        892970: ["Survival", "Crafting", "Base Building", "Open World"],
        1942280: ["Roguelike", "Action Roguelike", "Deckbuilding"],
        553850: ["Online Co-Op", "Third-Person Shooter", "Action", "PvE"],
        1086940: ["CRPG", "Action RPG", "Story Rich", "Turn-Based Strategy"],
        413150: ["Farming Sim", "Crafting", "Life Sim", "Co-op"],
        548430: ["Co-op", "FPS", "Procedural Generation", "Sci-fi"],
    }
    demo_tags = [
        {"app_id": aid, "tag": tag, "votes": max(500 - idx * 70, 50), "tag_share": round(1.0 / len(tags), 4)}
        for aid, tags in tag_map.items()
        for idx, tag in enumerate(tags)
    ]

    demo_anns = [
        {
            "gid": "demo_er_30m",
            "app_id": 1245620,
            "title": "30 Million Tarnished Worldwide",
            "contents": "Dearest Tarnished, we are profoundly thankful for 30 million players.",
            "published_at": datetime(2025, 4, 28),
            "feedlabel": "Community Announcements",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 30_000_000,
            "extracted_milestone_kind": "players_reached",
        },
        {
            "gid": "demo_pal_25m",
            "app_id": 1623730,
            "title": "Palworld Surpasses 15 Million Steam Copies Sold!",
            "contents": "Thank you for your incredible support — 15 million copies sold on Steam!",
            "published_at": datetime(2024, 2, 22),
            "feedlabel": "Community Announcements",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 15_000_000,
            "extracted_milestone_kind": "copies_sold",
        },
        {
            "gid": "demo_balatro_5m",
            "app_id": 2379780,
            "title": "Celebrating 5 Million Copies Sold!",
            "contents": "Balatro has officially sold over 5 million copies worldwide!",
            "published_at": datetime(2025, 1, 21),
            "feedlabel": "Community Announcements",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 5_000_000,
            "extracted_milestone_kind": "copies_sold",
        },
        {
            "gid": "demo_kcd2_3m",
            "app_id": 1771300,
            "title": "3 Million Copies Sold of Kingdom Come: Deliverance II",
            "contents": "We surpassed 3 million copies sold across all platforms!",
            "published_at": datetime(2025, 5, 4),
            "feedlabel": "Community Announcements",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 3_000_000,
            "extracted_milestone_kind": "copies_sold",
        },
        {
            "gid": "demo_enshrouded_4m",
            "app_id": 1203620,
            "title": "4 Million Flameborn in Embervale!",
            "contents": "Thank you to 4 million Flameborn who joined our Early Access journey.",
            "published_at": datetime(2025, 4, 15),
            "feedlabel": "Community Announcements",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 4_000_000,
            "extracted_milestone_kind": "players_reached",
        },
        {
            "gid": "demo_sote_5m",
            "app_id": 2778580,
            "title": "5 Million Tarnished in the Realm of Shadow",
            "contents": "Shadow of the Erdtree reached 5 million units sold worldwide.",
            "published_at": datetime(2024, 6, 27),
            "feedlabel": "Community Announcements",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 5_000_000,
            "extracted_milestone_kind": "copies_sold",
        },
        {
            "gid": "demo_wukong_20m",
            "app_id": 2358720,
            "title": "Black Myth: Wukong Reaches 20 Million Copies Sold",
            "contents": "Thank you to over 20 million players who journeyed west.",
            "published_at": datetime(2024, 9, 20),
            "feedlabel": "Community Announcements",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 20_000_000,
            "extracted_milestone_kind": "copies_sold",
        },
        {
            "gid": "demo_valheim_12m",
            "app_id": 892970,
            "title": "Valheim Surpasses 12 Million Copies Sold",
            "contents": "Over 12 million Vikings have entered Valheim!",
            "published_at": datetime(2023, 9, 14),
            "feedlabel": "Community Announcements",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 12_000_000,
            "extracted_milestone_kind": "copies_sold",
        },
        {
            "gid": "demo_brotato_1m",
            "app_id": 1942280,
            "title": "Brotato Celebrates 1 Million Copies Sold!",
            "contents": "Thank you all for 1 million copies sold on Steam!",
            "published_at": datetime(2023, 6, 23),
            "feedlabel": "Community Announcements",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 1_000_000,
            "extracted_milestone_kind": "copies_sold",
        },
        {
            "gid": "demo_hd2_12m",
            "app_id": 553850,
            "title": "12 Million Copies Sold Worldwide!",
            "contents": "HELLDIVERS 2 surpassed 12 million copies sold.",
            "published_at": datetime(2024, 5, 14),
            "feedlabel": "Community Announcements",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 12_000_000,
            "extracted_milestone_kind": "copies_sold",
        },
        {
            "gid": "demo_bg3_15m",
            "app_id": 1086940,
            "title": "Baldur's Gate 3 Reaches 15 Million Copies Sold",
            "contents": "Thank you for celebrating 15 million copies sold!",
            "published_at": datetime(2024, 3, 21),
            "feedlabel": "Community Announcements",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 15_000_000,
            "extracted_milestone_kind": "copies_sold",
        },
        {
            "gid": "demo_sdv_26m",
            "app_id": 413150,
            "title": "Stardew Valley Passes 26 Million PC Copies Sold",
            "contents": "Over 26 million copies sold on PC alone.",
            "published_at": datetime(2024, 12, 29),
            "feedlabel": "Community Announcements",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 26_000_000,
            "extracted_milestone_kind": "copies_sold",
        },
        {
            "gid": "demo_drg_8m",
            "app_id": 548430,
            "title": "Deep Rock Galactic Hits 8 Million Units Sold",
            "contents": "Celebrating 8 million units sold across our dwarf community!",
            "published_at": datetime(2024, 1, 11),
            "feedlabel": "Community Announcements",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 8_000_000,
            "extracted_milestone_kind": "copies_sold",
        },
    ]

    db.sync_catalog_snapshot(
        demo_games,
        demo_tags,
        demo_anns,
        scope="demo_snapshot",
        clear_previous_ranks=True,
    )
    now_utc = datetime.now(UTC).replace(tzinfo=None)
    # Seed multi-week demo CCU snapshots strictly earlier than the latest sync
    # so 7d/30d velocity curves work out-of-the-box for static demo exports.
    demo_curves: list[tuple[int, float, float, float, float]] = [
        (30, 0.82, 0.90, 0.96, 1.04),
        (14, 0.88, 0.94, 0.98, 1.02),
        (7, 0.92, 0.96, 1.01, 0.97),
        (3, 0.96, 0.99, 1.00, 0.99),
    ]
    hist_snapshots: list[tuple[int, datetime, int]] = []
    for idx, dg in enumerate(demo_games):
        base_ccu = int(dg["current_ccu"])
        for days_ago, f0, f1, f2, f3 in demo_curves:
            factors = (f0, f1, f2, f3)
            scale = factors[(idx + days_ago) % len(factors)]
            # Give selected titles distinct positive/negative momentum for visual clarity
            if idx % 3 == 0:
                scale = {30: 0.78, 14: 0.84, 7: 0.90, 3: 0.96}[days_ago]
            elif idx % 3 == 1:
                scale = {30: 1.14, 14: 1.09, 7: 1.05, 3: 1.02}[days_ago]
            hist_snapshots.append(
                (
                    int(dg["app_id"]),
                    now_utc - timedelta(days=days_ago, hours=1),
                    max(round(base_ccu * scale), 10),
                )
            )
    db.insert_ccu_snapshots(hist_snapshots)

    estimator = HybridSalesEstimator()
    estimates = estimator.estimate_catalog(
        db.fetch_games_df(),
        db.fetch_announcements_df(),
        reference_year=ref_year,
    )
    db.upsert_sales_estimates(estimates)
    db.upsert_calibration_metrics(dict(estimator.calibration_metrics))


def build_dashboard_payload(
    db: SteamPulseDB,
    *,
    allow_demo_fallback: bool = True,
) -> dict[str, Any]:
    """Build the complete JSON payload consumed by the static interactive dashboard."""
    is_demo = False
    games_df = db.fetch_enriched_games_df()
    if games_df.is_empty():
        if not allow_demo_fallback:
            raise ValueError("Database is empty and demo fallback is disabled.")
        logger.warning("DuckDB catalog is empty; generating representative demo snapshot for static export.")
        _seed_demo_catalog(db)
        games_df = db.fetch_enriched_games_df()
        is_demo = True
    else:
        sources = set(games_df["data_source"].to_list()) if "data_source" in games_df.columns else set()
        is_demo = sources == {"demo_snapshot"}

    tags_df = db.fetch_tags_df()
    anns_df = db.fetch_announcements_df()
    ccu_snapshots_df = db.fetch_ccu_snapshots_df(days=90)
    ccu_velocity_df = db.fetch_ccu_velocity_df()

    analyzer = MarketTrendAnalyzer()
    overview_min_games = 3 if games_df.height >= 25 else 2
    subgenre_trends_df = analyzer.analyze_tag_trends(
        games_df, tags_df, min_games=overview_min_games, subgenres_only=True
    )
    all_trends_df = analyzer.analyze_tag_trends(
        games_df, tags_df, min_games=overview_min_games, subgenres_only=False
    )
    synergies_df = analyzer.analyze_tag_synergies(games_df, tags_df, min_pair_count=2)
    brackets_df = analyzer.analyze_price_brackets(games_df)
    yearly_all_df = analyzer.analyze_yearly_trends(games_df, tags_df, subgenres_only=False)
    yearly_sub_df = analyzer.analyze_yearly_trends(games_df, tags_df, subgenres_only=True)
    yearly_mom_sub_df = analyzer.summarize_yearly_momentum(yearly_sub_df, min_years=2)
    yearly_mom_all_df = analyzer.summarize_yearly_momentum(yearly_all_df, min_years=2)

    games_records = games_df.to_dicts()
    tags_records = tags_df.to_dicts()
    anns_records = []
    for row in anns_df.to_dicts():
        published = row.get("published_at")
        pub_str = published.strftime("%Y-%m-%d") if isinstance(published, datetime) else str(published or "")[:10]
        anns_records.append(
            {
                "gid": str(row.get("gid") or ""),
                "app_id": int(row["app_id"]),
                "title": str(row.get("title") or ""),
                "published_at": pub_str,
                "feedlabel": str(row.get("feedlabel") or "Community Announcements"),
                "announcement_type": str(row.get("announcement_type") or "general"),
                "extracted_sales_milestone": (
                    int(row["extracted_sales_milestone"])
                    if row.get("extracted_sales_milestone") is not None
                    else None
                ),
                "extracted_milestone_kind": row.get("extracted_milestone_kind"),
            }
        )

    ccu_velocity_records = ccu_velocity_df.to_dicts() if not ccu_velocity_df.is_empty() else []
    top_ccu_ids = {int(r["app_id"]) for r in ccu_velocity_records[:25]}
    ccu_snapshot_records: list[dict[str, Any]] = []
    if not ccu_snapshots_df.is_empty():
        for row in ccu_snapshots_df.to_dicts():
            aid = int(row["app_id"])
            if top_ccu_ids and aid not in top_ccu_ids:
                continue
            cap_ts = row.get("captured_at")
            cap_str = (
                cap_ts.strftime("%Y-%m-%dT%H:%M:%S")
                if isinstance(cap_ts, datetime)
                else str(cap_ts or "")
            )
            ccu_snapshot_records.append(
                {
                    "app_id": aid,
                    "name": str(row.get("name") or f"App #{aid}"),
                    "captured_at": cap_str,
                    "ccu": int(row.get("ccu") or 0),
                }
            )

    cal_metrics = db.fetch_latest_calibration_metrics()
    cohort_summary = analyzer.summarize_catalog_cohorts(games_df)

    return {
        "generated_at_utc": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "reference_year": current_year(),
        "is_demo_snapshot": is_demo,
        "calibration_metrics": cal_metrics or {},
        "cohort_summary": cohort_summary,
        "economic_constants": {
            "regional_pricing_factor": REGIONAL_PRICING_FACTOR,
            "average_discount_realization": AVERAGE_DISCOUNT_REALIZATION,
            "refund_and_vat_factor": REFUND_AND_VAT_FACTOR,
            "steam_platform_cut": STEAM_PLATFORM_CUT,
            "steam_tier2_threshold_usd": STEAM_TIER2_THRESHOLD_USD,
            "steam_tier2_cut": STEAM_TIER2_CUT,
            "steam_tier3_threshold_usd": STEAM_TIER3_THRESHOLD_USD,
            "steam_tier3_cut": STEAM_TIER3_CUT,
            "price_tier_indie_max": PRICE_TIER_INDIE_MAX,
            "price_tier_mid_max": PRICE_TIER_MID_MAX,
            "price_tier_aa_max": PRICE_TIER_AA_MAX,
        },
        "broad_descriptor_tags": sorted(BROAD_DESCRIPTOR_TAGS),
        "games": games_records,
        "tags": tags_records,
        "announcements": anns_records,
        "ccu_snapshots": ccu_snapshot_records,
        "ccu_velocity": ccu_velocity_records,
        "subgenre_trends": subgenre_trends_df.to_dicts() if not subgenre_trends_df.is_empty() else [],
        "all_trends": all_trends_df.to_dicts() if not all_trends_df.is_empty() else [],
        "yearly_trends": yearly_all_df.to_dicts() if not yearly_all_df.is_empty() else [],
        "yearly_momentum_subgenres": (
            yearly_mom_sub_df.to_dicts() if not yearly_mom_sub_df.is_empty() else []
        ),
        "yearly_momentum_all": (
            yearly_mom_all_df.to_dicts() if not yearly_mom_all_df.is_empty() else []
        ),
        "synergies": synergies_df.to_dicts() if not synergies_df.is_empty() else [],
        "price_brackets": brackets_df.to_dicts() if not brackets_df.is_empty() else [],
    }


def _render_static_html(payload_json: str) -> str:
    """Render the self-contained Executive SaaS Bento static web application."""
    safe_embedded_json = payload_json.replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>SteamPulse — Steam Market Intelligence &amp; Sales Estimation</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap" rel="stylesheet" />
  <script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
  <style>
    :root {{
      --bg-canvas: #F4F7FB;
      --bg-sidebar: #141619;
      --bg-card: #FFFFFF;
      --border: #E2E8F0;
      --text-primary: #0F172A;
      --text-secondary: #475569;
      --text-muted: #64748B;
      --accent-lime: #D9F938;
      --blue: #2563EB;
      --emerald: #10B981;
      --amber: #F59E0B;
      --purple: #8B5CF6;
      --rose: #EF4444;
    }}
    * {{ box-sizing: border-box; }}
    html, body {{
      margin: 0;
      padding: 0;
      font-family: 'Plus Jakarta Sans', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
      background: var(--bg-canvas);
      color: var(--text-primary);
      min-height: 100vh;
    }}
    .layout {{
      display: flex;
      min-height: 100vh;
    }}
    .sidebar {{
      width: 266px;
      flex-shrink: 0;
      background: var(--bg-sidebar);
      border-right: 1px solid #23272F;
      padding: 20px 16px;
      display: flex;
      flex-direction: column;
      gap: 16px;
      position: sticky;
      top: 0;
      height: 100vh;
      overflow-y: auto;
    }}
    .brand {{
      display: flex;
      align-items: center;
      gap: 12px;
      padding: 4px 2px 10px 2px;
    }}
    .brand-icon {{
      width: 38px;
      height: 38px;
      border-radius: 10px;
      background: var(--accent-lime);
      color: #141619;
      display: flex;
      align-items: center;
      justify-content: center;
      font-weight: 900;
      font-size: 1.15rem;
      flex-shrink: 0;
    }}
    .brand-title {{ font-size: 1.14rem; font-weight: 800; color: #FFFFFF; letter-spacing: -0.02em; }}
    .brand-sub {{ font-size: 0.68rem; color: #94A3B8; font-weight: 700; letter-spacing: 0.06em; }}
    .nav-label {{
      font-size: 0.68rem;
      font-weight: 700;
      letter-spacing: 0.08em;
      color: #94A3B8;
      text-transform: uppercase;
      margin-bottom: 6px;
    }}
    .nav-list {{
      display: flex;
      flex-direction: column;
      gap: 6px;
    }}
    .nav-btn {{
      width: 100%;
      text-align: left;
      background: rgba(255,255,255,0.03);
      border: 1px solid rgba(255,255,255,0.07);
      border-radius: 10px;
      color: #E2E8F0;
      font-family: inherit;
      font-size: 0.86rem;
      font-weight: 600;
      padding: 10px 14px;
      cursor: pointer;
      transition: all 0.16s ease;
    }}
    .nav-btn:hover {{
      background: rgba(217,249,56,0.10);
      border-color: rgba(217,249,56,0.35);
    }}
    .nav-btn.active {{
      background: rgba(217,249,56,0.16);
      border-color: var(--accent-lime);
      color: var(--accent-lime);
      font-weight: 700;
      box-shadow: 0 0 18px rgba(217,249,56,0.12);
    }}
    .sidebar-hr {{ border: none; border-top: 1px solid rgba(148,163,184,0.16); margin: 4px 0; }}
    .sidebar-btn {{
      width: 100%;
      border-radius: 10px;
      padding: 10px 14px;
      font-family: inherit;
      font-size: 0.82rem;
      font-weight: 700;
      cursor: pointer;
      border: 1px solid #333A48;
      background: #1E2229;
      color: #F8FAFC;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      transition: border-color 0.15s ease;
    }}
    .sidebar-btn:hover {{ border-color: var(--accent-lime); }}
    .sidebar-btn-primary {{
      background: linear-gradient(135deg, #D9F938 0%, #B8E619 100%);
      color: #141619;
      border: none;
      font-weight: 800;
    }}
    .sidebar-footer {{
      margin-top: auto;
      padding: 12px 14px;
      border-radius: 12px;
      background: rgba(255,255,255,0.04);
      border: 1px solid rgba(255,255,255,0.08);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }}
    .main {{
      flex: 1;
      min-width: 0;
      padding: 20px 28px 40px 28px;
    }}
    .topbar {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 12px 20px;
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 16px 22px;
      margin-bottom: 18px;
      box-shadow: 0 4px 20px -4px rgba(15,23,42,0.04);
    }}
    .topbar-title {{ font-size: 1.38rem; font-weight: 800; letter-spacing: -0.02em; margin: 0; }}
    .topbar-sub {{ font-size: 0.80rem; color: var(--text-muted); margin-top: 3px; }}
    .topbar-badges {{ display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }}
    .chip {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 0.74rem;
      font-weight: 700;
      white-space: nowrap;
      border: 1px solid var(--border);
      background: #F8FAFC;
      color: #334155;
    }}
    .chip-live {{ background: #ECFDF5; border-color: #A7F3D0; color: #047857; }}
    .chip-demo {{ background: #FEF3C7; border-color: #FDE68A; color: #92400E; }}
    .grid-4 {{
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 16px;
      margin-bottom: 16px;
    }}
    .grid-2 {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 16px;
      margin-bottom: 16px;
    }}
    .grid-asymmetric {{
      display: grid;
      grid-template-columns: 1.05fr 1.25fr;
      gap: 16px;
      margin-bottom: 16px;
    }}
    .card {{
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 18px 20px;
      box-shadow: 0 4px 20px -4px rgba(15,23,42,0.04);
      min-width: 0;
    }}
    .card-title {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      font-size: 0.90rem;
      font-weight: 800;
      color: var(--text-primary);
      margin-bottom: 12px;
    }}
    .kpi-label {{ font-size: 0.76rem; font-weight: 700; color: var(--text-muted); margin-bottom: 6px; }}
    .kpi-value {{ font-size: 1.65rem; font-weight: 800; letter-spacing: -0.025em; font-variant-numeric: tabular-nums; }}
    .kpi-sub {{ font-size: 0.74rem; color: var(--text-muted); margin-top: 4px; }}
    .kpi-row {{ display: flex; align-items: flex-end; justify-content: space-between; gap: 10px; }}
    .summary-list {{ display: flex; flex-direction: column; gap: 11px; }}
    .summary-item {{ display: flex; align-items: center; gap: 11px; }}
    .summary-icon {{
      width: 36px; height: 36px; border-radius: 10px;
      display: flex; align-items: center; justify-content: center;
      font-size: 1rem; flex-shrink: 0;
    }}
    .summary-label {{ font-size: 0.72rem; color: var(--text-muted); font-weight: 600; }}
    .summary-val {{ font-size: 0.92rem; font-weight: 800; color: var(--text-primary); }}
    .donut-wrap {{ display: flex; align-items: center; gap: 14px; }}
    .donut-box {{ position: relative; width: 108px; height: 108px; flex-shrink: 0; }}
    .donut-center {{
      position: absolute; inset: 0;
      display: flex; flex-direction: column; align-items: center; justify-content: center;
    }}
    .donut-center-lbl {{ font-size: 0.65rem; color: var(--text-muted); font-weight: 700; }}
    .donut-center-num {{ font-size: 1.05rem; font-weight: 800; color: var(--text-primary); }}
    .donut-legend {{ flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 6px; }}
    .legend-item {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 0.74rem; }}
    .legend-left {{ display: flex; align-items: center; gap: 6px; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: #334155; font-weight: 600; }}
    .legend-dot {{ width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }}
    .legend-num {{ font-weight: 800; font-variant-numeric: tabular-nums; color: var(--text-primary); }}
    .dark-card {{
      background: linear-gradient(155deg, #171A21 0%, #0F1117 100%);
      border: 1px solid #262C38;
      border-radius: 16px;
      padding: 20px 22px;
      color: #F8FAFC;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      min-height: 360px;
    }}
    .dark-top {{ display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }}
    .dark-title {{ font-size: 1.02rem; font-weight: 800; color: #FFFFFF; }}
    .dark-sub {{ font-size: 0.76rem; color: #94A3B8; margin-top: 3px; }}
    .dark-badge {{
      background: rgba(217,249,56,0.16); color: var(--accent-lime);
      border: 1px solid rgba(217,249,56,0.35);
      border-radius: 999px; font-size: 0.71rem; font-weight: 800; padding: 4px 10px; white-space: nowrap;
    }}
    .bar-columns {{
      display: grid; align-items: end; gap: 12px; height: 205px; padding-top: 28px; margin-top: 12px;
    }}
    .bar-col {{ display: flex; flex-direction: column; align-items: center; justify-content: flex-end; height: 100%; position: relative; }}
    .bar-callout {{
      position: absolute; top: -24px; background: var(--accent-lime); color: #141619;
      font-size: 0.67rem; font-weight: 800; padding: 3px 8px; border-radius: 8px; white-space: nowrap;
    }}
    .bar-fill {{ width: 100%; max-width: 56px; border-radius: 10px 10px 4px 4px; background: #2D3342; }}
    .bar-fill.active {{ background: linear-gradient(180deg, #D9F938 0%, #96D40C 100%); box-shadow: 0 0 22px rgba(217,249,56,0.22); }}
    .bar-labels {{ display: grid; gap: 12px; margin-top: 10px; text-align: center; font-size: 0.71rem; font-weight: 700; }}
    .pill {{
      display: inline-flex; align-items: center; padding: 3px 9px; border-radius: 999px;
      font-size: 0.69rem; font-weight: 700; white-space: nowrap;
    }}
    .pill-emerald {{ background: #ECFDF5; color: #047857; border: 1px solid #A7F3D0; }}
    .pill-blue {{ background: #EFF6FF; color: #1D4ED8; border: 1px solid #BFDBFE; }}
    .pill-purple {{ background: #F5F3FF; color: #6D28D9; border: 1px solid #DDD6FE; }}
    .pill-amber {{ background: #FFFBEB; color: #B45309; border: 1px solid #FDE68A; }}
    .pill-rose {{ background: #FEE2E2; color: #B91C1C; border: 1px solid #FECACA; }}
    .pill-slate {{ background: #F1F5F9; color: #334155; border: 1px solid #E2E8F0; }}
    .pill-dark {{ background: #1E293B; color: #F8FAFC; }}
    .table-card {{
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 16px;
      overflow: hidden;
      margin-bottom: 16px;
      box-shadow: 0 4px 20px -4px rgba(15,23,42,0.04);
    }}
    .table-toolbar {{
      display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px;
      padding: 15px 20px; border-bottom: 1px solid #F1F5F9;
    }}
    .table-title {{ display: flex; align-items: center; gap: 10px; font-size: 0.94rem; font-weight: 800; }}
    .table-count {{ background: #F1F5F9; color: #334155; padding: 3px 9px; border-radius: 999px; font-size: 0.72rem; font-weight: 700; }}
    .table-scroll {{ overflow-x: auto; }}
    table.saas-table {{ width: 100%; border-collapse: collapse; font-size: 0.82rem; }}
    table.saas-table th {{
      text-align: left; font-size: 0.71rem; text-transform: uppercase; letter-spacing: 0.05em;
      color: var(--text-muted); padding: 11px 14px; background: #F8FAFC; border-bottom: 1px solid var(--border);
      white-space: nowrap;
    }}
    table.saas-table td {{
      padding: 10px 14px; border-bottom: 1px solid #F1F5F9; vertical-align: middle;
    }}
    table.saas-table tr:hover td {{ background: #F8FAFF; cursor: pointer; }}
    table.saas-table tr.featured td {{ background: #FAFCFF; }}
    .game-cell {{ display: flex; align-items: center; gap: 11px; min-width: 210px; }}
    .thumb {{
      position: relative; width: 62px; height: 30px; border-radius: 7px;
      background: linear-gradient(135deg,#1E293B,#0F172A); color: var(--accent-lime);
      font-weight: 800; font-size: 0.70rem; display: flex; align-items: center; justify-content: center;
      overflow: hidden; flex-shrink: 0; border: 1px solid var(--border);
    }}
    .thumb img {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }}
    .game-name {{ font-weight: 700; color: var(--text-primary); line-height: 1.25; }}
    .game-sub {{ font-size: 0.71rem; color: var(--text-muted); }}
    .num-bold {{ font-weight: 800; font-variant-numeric: tabular-nums; }}
    .num-rev {{ font-weight: 800; color: #059669; font-variant-numeric: tabular-nums; }}
    .feed-scroll {{ max-height: 360px; overflow-y: auto; display: flex; flex-direction: column; gap: 6px; }}
    .feed-row {{
      display: flex; align-items: center; justify-content: space-between; gap: 10px;
      padding: 9px 12px; border-bottom: 1px solid #F1F5F9; border-radius: 10px;
    }}
    .feed-row.first {{
      background: linear-gradient(90deg, #1868DB 0%, #2563EB 100%);
      color: #FFFFFF; border-bottom: none;
    }}
    .ms-grid {{
      display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; margin-bottom: 16px;
    }}
    .ms-card {{
      background: var(--bg-card); border: 1px solid var(--border); border-radius: 14px; overflow: hidden;
      display: flex; flex-direction: column;
    }}
    .ms-banner {{
      height: 88px; background: linear-gradient(135deg, #1E293B, #0F172A); background-size: cover; background-position: center;
      position: relative; display: flex; align-items: flex-end; padding: 10px 12px;
    }}
    .ms-banner::after {{
      content: ''; position: absolute; inset: 0;
      background: linear-gradient(180deg, rgba(15,23,42,0.12) 0%, rgba(15,23,42,0.82) 100%);
    }}
    .ms-banner-content {{
      position: relative; z-index: 1; width: 100%;
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
    }}
    .ms-gamename {{ color: #FFFFFF; font-weight: 800; font-size: 0.85rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
    .ms-body {{ padding: 12px 14px; display: flex; flex-direction: column; gap: 8px; flex: 1; justify-content: space-between; }}
    .ms-number {{ font-size: 1.35rem; font-weight: 800; font-variant-numeric: tabular-nums; }}
    .ms-post {{ font-size: 0.74rem; color: var(--text-secondary); line-height: 1.35; }}
    .ms-meta {{ display: flex; justify-content: space-between; font-size: 0.70rem; color: var(--text-muted); font-weight: 600; }}
    .controls-row {{
      display: grid; grid-template-columns: 2fr 1fr 1fr; gap: 12px; margin-bottom: 14px;
    }}
    .control-group {{ display: flex; flex-direction: column; gap: 5px; }}
    .control-label {{ font-size: 0.74rem; font-weight: 700; color: #334155; }}
    input[type="text"], input[type="number"], select {{
      font-family: inherit; font-size: 0.84rem; padding: 9px 12px;
      border-radius: 10px; border: 1px solid #CBD5E1; background: #FFFFFF; color: var(--text-primary);
      outline: none; width: 100%;
    }}
    input:focus, select:focus {{ border-color: var(--blue); box-shadow: 0 0 0 3px rgba(37,99,235,0.12); }}
    .hero-grid {{ display: grid; grid-template-columns: 1.15fr 1fr; gap: 16px; margin: 14px 0; }}
    .seg-bar {{ display: flex; height: 10px; border-radius: 999px; overflow: hidden; gap: 2px; margin-top: 14px; }}
    .tag-picker {{
      display: flex; flex-wrap: wrap; gap: 6px; padding: 10px; border: 1px solid #CBD5E1;
      border-radius: 12px; background: #FFFFFF; margin-bottom: 12px; max-height: 150px; overflow-y: auto;
    }}
    .tag-chip {{
      border: 1px solid #CBD5E1; background: #F8FAFC; color: #334155;
      border-radius: 999px; padding: 5px 11px; font-size: 0.75rem; font-weight: 700;
      cursor: pointer; transition: all 0.14s ease; font-family: inherit;
    }}
    .tag-chip.selected {{ background: var(--blue); color: #FFFFFF; border-color: var(--blue); }}
    .chart-box {{ width: 100%; min-height: 360px; }}
    .page {{ display: none; }}
    .page.active {{ display: block; }}
    .notice-banner {{
      background: #FFFBEB; border: 1px solid #FDE68A; color: #92400E;
      border-radius: 12px; padding: 10px 14px; font-size: 0.79rem; font-weight: 600; margin-bottom: 14px;
    }}
    @media (max-width: 1120px) {{
      .grid-4, .ms-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
      .grid-2, .grid-asymmetric, .hero-grid, .controls-row {{ grid-template-columns: 1fr; }}
    }}
    @media (max-width: 820px) {{
      .layout {{ flex-direction: column; }}
      .sidebar {{ width: 100%; height: auto; position: static; }}
      .main {{ padding: 14px; }}
      .grid-4, .ms-grid {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>
  <div class="layout">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-icon">⚡</div>
        <div>
          <div class="brand-title">SteamPulse</div>
          <div class="brand-sub">MARKET INTELLIGENCE OS</div>
        </div>
      </div>

      <div>
        <div class="nav-label">Navigation Menu</div>
        <div class="nav-list" id="nav-list">
          <button class="nav-btn active" data-page="overview">🏠 Executive Overview</button>
          <button class="nav-btn" data-page="milestones">🏆 Verified Milestones</button>
          <button class="nav-btn" data-page="catalog">📊 Catalog &amp; Inspector</button>
          <button class="nav-btn" data-page="radar">🧭 Subgenre &amp; Synergy Radar</button>
          <button class="nav-btn" data-page="simulator">🧪 Concept Simulator</button>
        </div>
      </div>

      <hr class="sidebar-hr" />

      <div style="display:flex; flex-direction:column; gap:8px;">
        <div class="nav-label">Open Data Export</div>
        <button class="sidebar-btn sidebar-btn-primary" id="btn-download-csv">⬇ Download CSV Report</button>
        <a class="sidebar-btn" href="./data/dashboard_data.json" download="steampulse_snapshot.json">⬇ Download JSON Snapshot</a>
      </div>

      <div class="sidebar-footer">
        <div>
          <div style="font-size:0.79rem; font-weight:700; color:#F8FAFC;">Hybrid ML Engine</div>
          <div style="font-size:0.69rem; color:#94A3B8;" id="sidebar-updated">Loading snapshot...</div>
        </div>
        <span style="width:9px; height:9px; border-radius:50%; background:#D9F938;"></span>
      </div>
    </aside>

    <main class="main">
      <header class="topbar">
        <div>
          <h1 class="topbar-title" id="page-title">Executive Overview</h1>
          <div class="topbar-sub">Hybrid Sales Estimation (Reviews + Live CCU + Official ISteamNews Celebratory Milestones)</div>
        </div>
        <div class="topbar-badges" id="topbar-badges"></div>
      </header>

      <div id="demo-banner" class="notice-banner" style="display:none;">
        Displaying a representative sample catalog snapshot. Run <code>steampulse collect</code> + <code>steampulse export-site</code> (or trigger the GitHub Actions Pages workflow) to refresh with live Steam Top Sellers telemetry.
      </div>

      <!-- PAGE 1: EXECUTIVE OVERVIEW -->
      <section class="page active" id="page-overview">
        <div class="grid-4" id="overview-kpis"></div>
        <div class="grid-4" id="overview-donuts"></div>
        <div class="grid-asymmetric">
          <div id="overview-cohort-card"></div>
          <div class="card" id="overview-milestone-feed"></div>
        </div>
        <div class="grid-2">
          <div class="card"><div id="chart-price-dist" class="chart-box"></div></div>
          <div class="card"><div id="chart-top-subgenres" class="chart-box"></div></div>
        </div>
        <div class="grid-asymmetric" id="overview-ccu-section">
          <div class="card" id="overview-ccu-velocity"></div>
          <div class="card"><div id="chart-ccu-history" class="chart-box"></div></div>
        </div>
        <div id="overview-leaders-table"></div>
      </section>

      <!-- PAGE 2: VERIFIED MILESTONES -->
      <section class="page" id="page-milestones">
        <div class="grid-4" id="milestones-cv-metrics"></div>
        <div class="ms-grid" id="milestones-spotlight"></div>
        <div class="card" style="margin-bottom:16px;"><div id="chart-calibration" class="chart-box" style="min-height:440px;"></div></div>
        <div class="card" id="milestones-full-feed"></div>
      </section>

      <!-- PAGE 3: CATALOG & INSPECTOR -->
      <section class="page" id="page-catalog">
        <div class="card" style="margin-bottom:14px;">
          <div class="controls-row">
            <div class="control-group">
              <label class="control-label" for="cat-search">🔍 Search Title, Studio or Tag</label>
              <input id="cat-search" type="text" placeholder="e.g. Elden Ring, FromSoftware, Souls-like..." />
            </div>
            <div class="control-group">
              <label class="control-label" for="cat-model">💵 Business Model</label>
              <select id="cat-model">
                <option value="all">All Models</option>
                <option value="paid">Paid Only</option>
                <option value="f2p">Free-to-Play</option>
              </select>
            </div>
            <div class="control-group">
              <label class="control-label" for="cat-sort">🔃 Sort By</label>
              <select id="cat-sort">
                <option value="net_revenue_usd">Net Revenue ($)</option>
                <option value="estimated_owners_p50">Est. Sales (P50)</option>
                <option value="current_ccu">Live CCU</option>
                <option value="top_seller_rank">Top Seller Rank</option>
                <option value="total_reviews">Total Reviews</option>
              </select>
            </div>
          </div>
        </div>
        <div id="catalog-table"></div>
        <div class="card">
          <div class="card-title"><span>🔎 Single-Game Telemetry &amp; Official Announcement Inspector</span></div>
          <div class="control-group" style="max-width:520px; margin-bottom:10px;">
            <label class="control-label" for="inspector-select">Select Title to Inspect Telemetry &amp; ISteamNews History</label>
            <select id="inspector-select"></select>
          </div>
          <div id="inspector-hero"></div>
          <div id="inspector-ccu" style="margin-bottom:14px;"></div>
          <div id="inspector-anns"></div>
        </div>
      </section>

      <!-- PAGE 4: SUBGENRE & SYNERGY RADAR -->
      <section class="page" id="page-radar">
        <div class="card" style="margin-bottom:16px;">
          <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:14px;">
            <label style="display:flex; align-items:center; gap:8px; font-size:0.84rem; font-weight:700; cursor:pointer;">
              <input type="checkbox" id="radar-subgenres-only" checked />
              🎯 Subgenres &amp; Mechanics Only (hide broad tags)
            </label>
            <div style="display:flex; align-items:center; gap:10px;">
              <label for="radar-min-games" style="font-size:0.82rem; font-weight:700;">Minimum Titles per Subgenre: <span id="radar-min-val">2</span></label>
              <input type="range" id="radar-min-games" min="2" max="10" value="2" />
            </div>
          </div>
        </div>
        <div class="card" style="margin-bottom:16px;"><div id="chart-quadrant" class="chart-box" style="min-height:460px;"></div></div>
        <div class="grid-2">
          <div class="card"><div id="chart-radar-rev" class="chart-box" style="min-height:420px;"></div></div>
          <div class="card"><div id="chart-radar-syn" class="chart-box" style="min-height:420px;"></div></div>
        </div>
        <div class="card" style="margin-bottom:16px;">
          <div class="card-title"><span>📈 Yearly Subgenre Trajectory (Release-Year Cohorts)</span></div>
          <div style="font-size:0.78rem; color:#64748B; margin-bottom:12px;">
            Inspect rising vs. declining subgenres across Steam release years via historical cohort demand and launch supply.
          </div>
          <div class="grid-2" id="radar-yearly-momentum"></div>
          <div class="controls-row" style="grid-template-columns: 2.2fr 1fr; margin-bottom:10px;">
            <div class="control-group">
              <span class="control-label">Subgenres to Compare Across Release Years</span>
              <div class="tag-picker" id="radar-yearly-tag-picker" style="margin-bottom:0; max-height:110px;"></div>
            </div>
            <div class="control-group">
              <label class="control-label" for="radar-yearly-metric">Yearly Cohort Metric</label>
              <select id="radar-yearly-metric">
                <option value="median_net_revenue_usd">Median Net Revenue ($)</option>
                <option value="median_owners">Median Owners (P50)</option>
                <option value="releases_count">Releases Count (Supply)</option>
                <option value="hit_rate_100k_pct">Hit Rate (&gt;100K %)</option>
              </select>
            </div>
          </div>
          <div id="chart-yearly-trends" class="chart-box" style="min-height:400px;"></div>
        </div>
        <div id="radar-yearly-table"></div>
      </section>

      <!-- PAGE 5: CONCEPT SIMULATOR -->
      <section class="page" id="page-simulator">
        <div class="card" style="margin-bottom:16px;">
          <div class="card-title"><span>⚙️ Hypothetical Game Concept Parameters</span></div>
          <div style="font-size:0.78rem; color:#64748B; margin-bottom:10px;">
            Click subgenre &amp; mechanic tags below, adjust launch price, review score, and update cadence to model P25–P90 cohort benchmarks.
          </div>
          <div class="tag-picker" id="sim-tag-picker"></div>
          <div class="controls-row" style="grid-template-columns: repeat(4, 1fr); margin-bottom:0;">
            <div class="control-group">
              <label class="control-label" for="sim-price">Launch Price ($ USD)</label>
              <input id="sim-price" type="number" min="4.99" max="69.99" step="1" value="29.99" />
            </div>
            <div class="control-group">
              <label class="control-label" for="sim-score">Target Review Score: <span id="sim-score-val">86%</span></label>
              <input id="sim-score" type="range" min="60" max="98" value="86" />
            </div>
            <div class="control-group">
              <label class="control-label" for="sim-updates">Major Updates / Year: <span id="sim-updates-val">6</span></label>
              <input id="sim-updates" type="range" min="0" max="16" value="6" />
            </div>
            <div class="control-group">
              <label class="control-label" for="sim-cohort">Comparison Cohort</label>
              <select id="sim-cohort">
                <option value="auto">Auto (Full Catalog)</option>
                <option value="top_sellers">Top-Seller Cohort Only</option>
                <option value="broad_sample">Broad Long-Tail Sample</option>
              </select>
            </div>
          </div>
        </div>
        <div id="sim-cohort-banner" style="margin-bottom:14px;"></div>
        <div class="grid-4" id="sim-kpis"></div>
        <div class="grid-asymmetric" style="grid-template-columns: 1.25fr 1fr;">
          <div class="card"><div id="chart-sim" class="chart-box"></div></div>
          <div class="card" id="sim-recs"></div>
        </div>
        <div id="sim-comparables"></div>
      </section>
    </main>
  </div>

  <script>
    window.__STEAMPULSE_DATA__ = {safe_embedded_json};
  </script>
  <script>
    (function() {{
      const DATA = window.__STEAMPULSE_DATA__;
      const GAMES = DATA.games || [];
      const TAGS = DATA.tags || [];
      const ANNS = DATA.announcements || [];
      const ECON = DATA.economic_constants || {{}};
      const QUAD_COLORS = {{
        "Blue Ocean (High Opportunity)": "#10B981",
        "Consolidated Blockbuster": "#2563EB",
        "Niche & Loyal": "#F59E0B",
        "Red Ocean (Crowded)": "#EF4444"
      }};

      const PAGE_TITLES = {{
        overview: "Executive Overview",
        milestones: "Verified Milestones",
        catalog: "Catalog & Inspector",
        radar: "Subgenre & Synergy Radar",
        simulator: "Concept Simulator"
      }};

      function esc(str) {{
        return String(str ?? "")
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;")
          .replace(/'/g, "&#39;");
      }}

      function fmtCompact(num, prefix = "") {{
        if (num === null || num === undefined || Number.isNaN(Number(num))) return "—";
        const v = Number(num);
        const abs = Math.abs(v);
        if (abs >= 1e9) return `${{prefix}}${{(v / 1e9).toFixed(2)}}B`;
        if (abs >= 1e6) return `${{prefix}}${{(v / 1e6).toFixed(2)}}M`;
        if (abs >= 1e3) return `${{prefix}}${{(v / 1e3).toFixed(1)}}K`;
        return `${{prefix}}${{Math.round(v).toLocaleString("en-US")}}`;
      }}

      function fmtInt(n) {{
        return Math.round(Number(n || 0)).toLocaleString("en-US");
      }}

      function thumbHtml(appId, name) {{
        const initials = (String(name || "SP").split(/\\s+/).slice(0, 2).map(w => w[0] || "").join("").toUpperCase()) || "SP";
        const url = `https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/${{appId}}/capsule_sm_120.jpg`;
        return `<div class="thumb"><span>${{esc(initials)}}</span><img src="${{url}}" alt="${{esc(name)}}" loading="lazy" onerror="this.style.display='none'" /></div>`;
      }}

      function sparklineSvg(vals, stroke, fill) {{
        if (!vals || vals.length < 2) return "";
        const min = Math.min(...vals), max = Math.max(...vals), span = (max - min) || 1;
        const w = 96, h = 36;
        const pts = vals.map((v, i) => `${{((i / (vals.length - 1)) * w).toFixed(1)}},${{(h - 4 - ((v - min) / span) * (h - 8)).toFixed(1)}}`);
        return `<svg width="${{w}}" height="${{h}}" viewBox="0 0 ${{w}} ${{h}}"><polygon points="0,${{h}} ${{pts.join(" ")}} ${{w}},${{h}}" fill="${{fill}}" /><polyline points="${{pts.join(" ")}}" fill="none" stroke="${{stroke}}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" /></svg>`;
      }}

      function donutCardHtml(title, centerLabel, centerVal, segments) {{
        const total = segments.reduce((a, s) => a + Math.max(s[1], 0), 0) || 1;
        const r = 40, circ = 2 * Math.PI * r;
        let offset = 0;
        let circles = `<circle cx="54" cy="54" r="${{r}}" fill="transparent" stroke="#F1F5F9" stroke-width="12" />`;
        for (const [, count, color] of segments) {{
          if (count <= 0) continue;
          const frac = count / total;
          const dash = Math.max(frac * circ - 2.5, 1.0);
          const gap = circ - dash;
          circles += `<circle cx="54" cy="54" r="${{r}}" fill="transparent" stroke="${{color}}" stroke-width="12" stroke-dasharray="${{dash.toFixed(2)}} ${{gap.toFixed(2)}}" stroke-dashoffset="${{(-offset).toFixed(2)}}" transform="rotate(-90 54 54)" />`;
          offset += frac * circ;
        }}
        const legend = segments.map(([lbl, cnt, color]) =>
          `<div class="legend-item"><div class="legend-left" title="${{esc(lbl)}}"><span class="legend-dot" style="background:${{color}};"></span>${{esc(lbl)}}</div><div class="legend-num">${{String(cnt).padStart(2, "0")}}</div></div>`
        ).join("");
        return `<div class="card"><div class="card-title"><span>${{esc(title)}}</span></div><div class="donut-wrap"><div class="donut-box"><svg width="108" height="108" viewBox="0 0 108 108">${{circles}}</svg><div class="donut-center"><span class="donut-center-lbl">${{esc(centerLabel)}}</span><span class="donut-center-num">${{esc(centerVal)}}</span></div></div><div class="donut-legend">${{legend}}</div></div></div>`;
      }}

      function shortBracket(raw) {{
        const low = String(raw || "").toLowerCase();
        if (low.includes("free") || low.includes("$0")) return "F2P ($0)";
        if (low.includes("<$15") || low.includes("indie")) return "Indie <$15";
        if (low.includes("15") && low.includes("29")) return "Mid $15–29";
        if (low.includes("30") && low.includes("49")) return "AA $30–49";
        if (low.includes("50+") || low.includes("aaa")) return "AAA $50+";
        return String(raw).slice(0, 12);
      }}

      function computeMarginalRevenues(owners, priceUsd, releaseYear) {{
        if (!priceUsd || priceUsd <= 0) return [0, 0];
        const refYear = DATA.reference_year || new Date().getUTCFullYear();
        const age = Math.max(0, refYear - (releaseYear || refYear));
        const realized = Math.max(0.58, (ECON.average_discount_realization || 0.78) - age * 0.025);
        const avgPrice = priceUsd * realized * (ECON.regional_pricing_factor || 0.72);
        const gross = owners * avgPrice;
        const afterVat = gross * (ECON.refund_and_vat_factor || 0.84);
        const t2 = ECON.steam_tier2_threshold_usd || 10e6;
        const t3 = ECON.steam_tier3_threshold_usd || 50e6;
        const tier1 = Math.min(afterVat, t2);
        const tier2 = Math.min(Math.max(afterVat - t2, 0), t3 - t2);
        const tier3 = Math.max(afterVat - t3, 0);
        const fee = tier1 * (ECON.steam_platform_cut || 0.30) + tier2 * (ECON.steam_tier2_cut || 0.25) + tier3 * (ECON.steam_tier3_cut || 0.20);
        return [Math.round(gross * 100) / 100, Math.round((afterVat - fee) * 100) / 100];
      }}

      function basePlotlyLayout(title, height = 370, bottomLegend = true) {{
        return {{
          template: "plotly_white",
          paper_bgcolor: "#FFFFFF",
          plot_bgcolor: "#FFFFFF",
          font: {{ family: "Plus Jakarta Sans, Inter, sans-serif", color: "#1E293B", size: 12 }},
          title: {{ text: title, font: {{ size: 14, color: "#0F172A" }}, x: 0, xanchor: "left" }},
          height,
          margin: {{ l: 18, r: 20, t: 50, b: bottomLegend ? 56 : 36 }},
          legend: bottomLegend ? {{ orientation: "h", y: -0.22, x: 0.5, xanchor: "center", font: {{ size: 11 }} }} : {{ orientation: "h", y: 1.04, x: 1, xanchor: "right" }},
          xaxis: {{ automargin: true, gridcolor: "#F1F5F9", linecolor: "#E2E8F0" }},
          yaxis: {{ automargin: true, gridcolor: "#F1F5F9", linecolor: "#E2E8F0" }}
        }};
      }}

      function renderGamesTableHtml(rows, title) {{
        const body = rows.map((r, idx) => {{
          const isFree = Boolean(r.is_free) || Number(r.price_usd || 0) <= 0;
          const priceStr = isFree ? "Free" : `$${{Number(r.price_usd).toFixed(2)}}`;
          const ms = r.confirmed_milestone_owners;
          const p50 = Number(r.estimated_owners_p50 || 0);
          let stage = `<span class="pill pill-amber">Residual ML</span>`;
          if (ms) stage = `<span class="pill pill-emerald">✓ Verified (${{fmtCompact(ms)}})</span>`;
          else if (isFree) stage = `<span class="pill pill-purple">F2P Telemetry</span>`;
          else if (p50 >= 2e6) stage = `<span class="pill pill-blue">Blockbuster ML</span>`;
          const tags = String(r.top_tags || r.genres || "").split(",").map(s => s.trim()).filter(Boolean).slice(0, 2)
            .map(t => `<span class="pill pill-slate">${{esc(t)}}</span>`).join(" ");
          const rankTxt = r.top_seller_rank ? ("#" + r.top_seller_rank) : (r.data_source === "broad_sample" ? "Sample" : "Bench");
          return `<tr class="${{idx < 3 ? "featured" : ""}}" data-appid="${{r.app_id}}">
            <td style="font-weight:700; color:#64748B; white-space:nowrap;">${{rankTxt}}</td>
            <td><div class="game-cell">${{thumbHtml(r.app_id, r.name)}}<div><div class="game-name">${{esc(r.name)}}</div><div class="game-sub">${{esc(String(r.developer || "Steam Studio").slice(0, 26))}} • ${{r.release_year || "—"}}</div></div></div></td>
            <td>${{stage}}</td>
            <td><strong>${{Number(r.review_score_pct || 0).toFixed(1)}}%</strong><div class="game-sub">${{fmtCompact(r.total_reviews)}} revs</div></td>
            <td><div style="display:flex; gap:5px; flex-wrap:nowrap;">${{tags}}</div></td>
            <td style="text-align:right; font-weight:700;">${{priceStr}}</td>
            <td style="text-align:right; color:#2563EB; font-weight:700;">${{fmtInt(r.current_ccu)}}</td>
            <td style="text-align:right;" class="num-bold">${{fmtInt(p50)}}</td>
            <td style="text-align:right;" class="num-rev">$${{fmtInt(r.net_revenue_usd)}}</td>
          </tr>`;
        }}).join("");

        return `<div class="table-card"><div class="table-toolbar"><div class="table-title"><span>${{esc(title)}}</span><span class="table-count">${{rows.length}} Games</span></div><div style="font-size:0.74rem; color:#64748B; font-weight:600;">Click any row to open in Game Inspector</div></div><div class="table-scroll"><table class="saas-table"><thead><tr><th>Rank</th><th>Game &amp; Studio</th><th>Calibration</th><th>Sentiment</th><th>Core Mechanics</th><th style="text-align:right;">Price</th><th style="text-align:right;">Live CCU</th><th style="text-align:right;">Est. Sales (P50)</th><th style="text-align:right;">Est. Net Revenue</th></tr></thead><tbody>${{body}}</tbody></table></div></div>`;
      }}

      function renderMilestoneFeedHtml(items, limit) {{
        const slice = items.slice(0, limit);
        if (!slice.length) return `<div class="card-title"><span>Verified Celebratory Feed</span></div><div style="color:#64748B; font-size:0.84rem;">No verified milestone announcements in snapshot.</div>`;
        const rows = slice.map((r, idx) => {{
          const kind = r.extracted_milestone_kind || "copies_sold";
          const badge = kind === "dlc_milestone" ? "DLC Expansion" : kind === "copies_sold" ? "Copies Sold" : "Players Reached";
          return `<div class="feed-row ${{idx === 0 ? "first" : ""}}">
            <div style="display:flex; align-items:center; gap:10px; min-width:0; flex:1;">
              ${{thumbHtml(r.app_id, r.name)}}
              <div style="min-width:0; flex:1;">
                <div style="font-weight:700; font-size:0.83rem; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${{esc(r.name)}}</div>
                <div style="font-size:0.72rem; opacity:0.8; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">"${{esc(r.title)}}"</div>
              </div>
            </div>
            <div style="display:flex; align-items:center; gap:8px; flex-shrink:0;">
              <span style="font-size:0.71rem; opacity:0.8; font-weight:600;">${{esc(r.published_at)}}</span>
              <span class="pill ${{idx === 0 ? "" : "pill-dark"}}" style="${{idx === 0 ? "background:rgba(255,255,255,0.22);color:#fff;" : ""}}">${{badge}}</span>
              <span style="font-weight:800; font-size:0.90rem; font-variant-numeric:tabular-nums; min-width:82px; text-align:right;">${{fmtInt(r.extracted_sales_milestone)}}</span>
            </div>
          </div>`;
        }}).join("");
        return `<div class="card-title"><span>Verified Celebratory Feed</span><span style="background:#D9F938; color:#141619; font-size:0.70rem; font-weight:800; padding:4px 10px; border-radius:8px;">Official ISteamNews</span></div><div class="feed-scroll">${{rows}}</div>`;
      }}

      // Enrich milestone announcements with game names
      const gameById = new Map(GAMES.map(g => [Number(g.app_id), g]));
      const milestoneAnns = ANNS
        .filter(a => a.extracted_sales_milestone !== null && gameById.has(Number(a.app_id)))
        .map(a => ({{ ...a, name: gameById.get(Number(a.app_id)).name }}))
        .sort((a, b) => (b.extracted_sales_milestone - a.extracted_sales_milestone) || String(b.published_at).localeCompare(String(a.published_at)));

      // Header & Demo banner
      const totalCcu = GAMES.reduce((s, g) => s + Number(g.current_ccu || 0), 0);
      const paidGames = GAMES.filter(g => !g.is_free && Number(g.price_usd || 0) > 0);
      const totalNetRev = paidGames.reduce((s, g) => s + Number(g.net_revenue_usd || 0), 0);
      const totalOwners = GAMES.reduce((s, g) => s + Number(g.estimated_owners_p50 || 0), 0);
      const verifiedGamesCount = GAMES.filter(g => g.confirmed_milestone_owners != null).length;

      document.getElementById("sidebar-updated").textContent = `Updated ${{DATA.generated_at_utc}}`;
      if (DATA.is_demo_snapshot) document.getElementById("demo-banner").style.display = "block";
      document.getElementById("topbar-badges").innerHTML = `
        <span class="chip ${{DATA.is_demo_snapshot ? "chip-demo" : "chip-live"}}">● ${{DATA.is_demo_snapshot ? "Demo Snapshot" : "Live Telemetry"}} • ${{esc(DATA.generated_at_utc)}}</span>
        <span class="chip">🎮 ${{GAMES.length}} Titles</span>
        <span class="chip">🏆 ${{milestoneAnns.length}} Milestones</span>
        <span class="chip">⚡ ${{fmtCompact(totalCcu)}} CCU</span>
      `;

      // Download CSV
      document.getElementById("btn-download-csv").addEventListener("click", () => {{
        if (!GAMES.length) return;
        const cols = ["app_id", "top_seller_rank", "name", "developer", "release_year", "price_usd", "is_free", "total_reviews", "review_score_pct", "current_ccu", "estimated_owners_p50", "confirmed_milestone_owners", "net_revenue_usd", "top_tags"];
        const lines = [cols.join(",")].concat(
          GAMES.map(g => cols.map(c => `"${{String(g[c] ?? "").replace(/"/g, '""')}}"`).join(","))
        );
        const blob = new Blob([lines.join("\\n")], {{ type: "text/csv;charset=utf-8;" }});
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = "steampulse_market_report.csv";
        a.click();
      }});

      // Render Page 1: Executive Overview
      function renderOverview() {{
        const sparkRev = paidGames.slice(0, 8).map(g => Number(g.net_revenue_usd || 0)).reverse();
        const sparkOwn = GAMES.slice(0, 8).map(g => Number(g.estimated_owners_p50 || 0)).reverse();
        const sparkCcu = GAMES.slice(0, 8).map(g => Number(g.current_ccu || 0)).reverse();
        const sparkMs = milestoneAnns.slice(0, 8).map(m => Number(m.extracted_sales_milestone || 0)).reverse();
        document.getElementById("overview-kpis").innerHTML = `
          <div class="card"><div class="kpi-label">Catalog Net Studio Revenue</div><div class="kpi-row"><div><div class="kpi-value" style="color:#059669;">${{fmtCompact(totalNetRev, "$")}}</div><div class="kpi-sub">${{paidGames.length}} paid • ${{GAMES.length - paidGames.length}} F2P</div></div>${{sparklineSvg(sparkRev, "#10B981", "rgba(16,185,129,0.12)")}}</div></div>
          <div class="card"><div class="kpi-label">Estimated Cumulative Owners</div><div class="kpi-row"><div><div class="kpi-value">${{fmtCompact(totalOwners)}}</div><div class="kpi-sub">Hybrid Boxleiter + ML P50</div></div>${{sparklineSvg(sparkOwn, "#2563EB", "rgba(37,99,235,0.12)")}}</div></div>
          <div class="card"><div class="kpi-label">Concurrent Players (Live CCU)</div><div class="kpi-row"><div><div class="kpi-value" style="color:#2563EB;">${{fmtCompact(totalCcu)}}</div><div class="kpi-sub">ISteamUserStats telemetry</div></div>${{sparklineSvg(sparkCcu, "#8B5CF6", "rgba(139,92,246,0.12)")}}</div></div>
          <div class="card"><div class="kpi-label">Verified Ground-Truth Anchors</div><div class="kpi-row"><div><div class="kpi-value">${{verifiedGamesCount}}</div><div class="kpi-sub">${{ANNS.length}} announcements scanned</div></div>${{sparklineSvg(sparkMs, "#F59E0B", "rgba(245,158,11,0.12)")}}</div></div>
        `;

        const sortedPaidOwn = paidGames.map(g => Number(g.estimated_owners_p50 || 0)).sort((a,b) => a-b);
        const medPaidOwn = sortedPaidOwn.length ? sortedPaidOwn[Math.floor(sortedPaidOwn.length / 2)] : 0;
        const sortedPaidPrice = paidGames.map(g => Number(g.price_usd || 0)).sort((a,b) => a-b);
        const medPaidPrice = sortedPaidPrice.length ? sortedPaidPrice[Math.floor(sortedPaidPrice.length / 2)] : 29.99;
        const meanScore = GAMES.length ? GAMES.reduce((s,g) => s + Number(g.review_score_pct || 0), 0) / GAMES.length : 0;

        const sentSegs = [
          ["90–100%", GAMES.filter(g => g.review_score_pct >= 90).length, "#10B981"],
          ["80–89%", GAMES.filter(g => g.review_score_pct >= 80 && g.review_score_pct < 90).length, "#3B82F6"],
          ["70–79%", GAMES.filter(g => g.review_score_pct >= 70 && g.review_score_pct < 80).length, "#F59E0B"],
          ["Under 70%", GAMES.filter(g => g.review_score_pct < 70).length, "#F43F5E"]
        ];
        const subTrends = DATA.subgenre_trends || [];
        const quadSegs = [
          ["Blue Ocean", subTrends.filter(t => t.market_quadrant === "Blue Ocean (High Opportunity)").length, "#10B981"],
          ["Blockbuster", subTrends.filter(t => t.market_quadrant === "Consolidated Blockbuster").length, "#2563EB"],
          ["Niche Loyal", subTrends.filter(t => t.market_quadrant === "Niche & Loyal").length, "#F59E0B"],
          ["Red Ocean", subTrends.filter(t => t.market_quadrant === "Red Ocean (Crowded)").length, "#EF4444"]
        ];
        const tierIndieMax = Number(ECON.price_tier_indie_max || 15);
        const tierMidMax = Number(ECON.price_tier_mid_max || 30);
        const tierAaMax = Number(ECON.price_tier_aa_max || 50);
        const priceSegs = [
          ["AAA ($50+)", paidGames.filter(g => g.price_usd >= tierAaMax).length, "#2563EB"],
          ["AA ($30–49)", paidGames.filter(g => g.price_usd >= tierMidMax && g.price_usd < tierAaMax).length, "#10B981"],
          ["Mid ($15–29)", paidGames.filter(g => g.price_usd >= tierIndieMax && g.price_usd < tierMidMax).length, "#0EA5E9"],
          ["Indie (<$15)", paidGames.filter(g => g.price_usd < tierIndieMax).length, "#F59E0B"],
          ["Free-to-Play", GAMES.length - paidGames.length, "#8B5CF6"]
        ];

        const summaryCard = `<div class="card"><div class="card-title"><span>Catalog Benchmarks</span></div><div class="summary-list">
          <div class="summary-item"><div class="summary-icon" style="background:#FFF7ED;border:1px solid #FED7AA;">📦</div><div><div class="summary-label">Median Paid Sales (P50)</div><div class="summary-val">${{fmtCompact(medPaidOwn)}} copies</div></div></div>
          <div class="summary-item"><div class="summary-icon" style="background:#FDF2F8;border:1px solid #FBCFE8;">🏷️</div><div><div class="summary-label">Median Launch Price (Paid)</div><div class="summary-val">$${{medPaidPrice.toFixed(2)}} USD</div></div></div>
          <div class="summary-item"><div class="summary-icon" style="background:#ECFDF5;border:1px solid #A7F3D0;">⭐</div><div><div class="summary-label">Catalog Mean Review Score</div><div class="summary-val">${{meanScore.toFixed(1)}}% Positive</div></div></div>
        </div></div>`;

        document.getElementById("overview-donuts").innerHTML = summaryCard
          + donutCardHtml("Review Score Tiers", "Total", String(GAMES.length), sentSegs)
          + donutCardHtml("Subgenre Quadrants", "Subgenres", String(subTrends.length), quadSegs)
          + donutCardHtml("Price Tier Split", "Catalog", String(GAMES.length), priceSegs);

        const brackets = (DATA.price_brackets || []).slice(0, 6);
        const maxRev = Math.max(...brackets.map(b => Number(b.median_net_revenue_usd || 0)), 1);
        const maxIdx = brackets.reduce((bi, b, i) => Number(b.median_net_revenue_usd || 0) > Number(brackets[bi]?.median_net_revenue_usd || 0) ? i : bi, 0);
        const cols = brackets.map((b, i) => {{
          const pct = Math.max(16, Math.round((Number(b.median_net_revenue_usd || 0) / maxRev) * 100));
          const act = i === maxIdx;
          return `<div class="bar-col">${{act ? `<div class="bar-callout">${{fmtCompact(b.median_net_revenue_usd, "$")}} Med. Net</div>` : ""}}<div class="bar-fill ${{act ? "active" : ""}}" style="height:${{pct}}%;"></div></div>`;
        }}).join("");
        const lbls = brackets.map((b, i) => `<div style="color:${{i === maxIdx ? "#D9F938" : "#94A3B8"}}">${{esc(shortBracket(b.price_bracket))}}</div>`).join("");
        document.getElementById("overview-cohort-card").innerHTML = `<div class="dark-card"><div class="dark-top"><div><div class="dark-title">Net Revenue Velocity by Price Tier</div><div class="dark-sub">Median studio net revenue across Steam launch price brackets</div></div><span class="dark-badge">↑ Top Cohort</span></div><div class="bar-columns" style="grid-template-columns:repeat(${{Math.max(brackets.length,1)}},1fr);">${{cols}}</div><div class="bar-labels" style="grid-template-columns:repeat(${{Math.max(brackets.length,1)}},1fr);">${{lbls}}</div></div>`;

        const dedupFeed = [];
        const seenMs = new Set();
        for (const r of milestoneAnns) {{
          const k = `${{r.app_id}}_${{r.extracted_sales_milestone}}`;
          if (!seenMs.has(k)) {{ seenMs.add(k); dedupFeed.push(r); }}
        }}
        document.getElementById("overview-milestone-feed").innerHTML = renderMilestoneFeedHtml(dedupFeed, 8);

        Plotly.newPlot("chart-price-dist", [{{
          type: "histogram",
          x: paidGames.map(g => Number(g.price_usd)),
          nbinsx: 16,
          marker: {{ color: "#2563EB", line: {{ color: "#FFFFFF", width: 1.2 }} }}
        }}], {{
          ...basePlotlyLayout("Base Launch Price Distribution (Paid Top Sellers)", 360, false),
          xaxis: {{ title: "Launch Price ($ USD)", tickprefix: "$", gridcolor: "#F1F5F9" }},
          yaxis: {{ title: "Title Count", gridcolor: "#F1F5F9" }}
        }}, {{ responsive: true, displayModeBar: false }});

        const topSub = [...subTrends].sort((a,b) => Number(b.median_net_revenue_usd) - Number(a.median_net_revenue_usd)).slice(0, 10).reverse();
        Plotly.newPlot("chart-top-subgenres", [{{
          type: "bar",
          orientation: "h",
          x: topSub.map(t => Number(t.median_net_revenue_usd)),
          y: topSub.map(t => t.tag),
          marker: {{ color: topSub.map(t => QUAD_COLORS[t.market_quadrant] || "#2563EB") }}
        }}], {{
          ...basePlotlyLayout("Top 10 Subgenres by Median Net Revenue ($ USD)", 360, false),
          xaxis: {{ tickprefix: "$", gridcolor: "#F1F5F9" }}
        }}, {{ responsive: true, displayModeBar: false }});

        const ccuVel = DATA.ccu_velocity || [];
        const ccuSnaps = DATA.ccu_snapshots || [];
        const maxSnaps = ccuVel.reduce((m, r) => Math.max(m, Number(r.snapshots_count || 1)), 1);
        const ccuSec = document.getElementById("overview-ccu-section");
        if (!ccuVel.length) {{
          ccuSec.style.display = "none";
        }} else {{
          ccuSec.style.display = "grid";
          const multiSync = maxSnaps >= 2;
          const badgeHtml = multiSync
            ? `<span style="background:#D9F938; color:#141619; font-size:0.70rem; font-weight:800; padding:4px 10px; border-radius:8px;">${{maxSnaps}} Syncs • 7d / 30d</span>`
            : `<span class="pill pill-slate">1 Sync Baseline</span>`;
          const notice = multiSync
            ? ""
            : `<div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:10px; padding:8px 11px; font-size:0.74rem; color:#475569; margin-bottom:10px;">Single CCU snapshot captured per title. Subsequent <code>steampulse collect</code> runs unlock 7-day &amp; 30-day velocity curves.</div>`;
          const velRows = ccuVel.slice(0, 7).map(r => {{
            const m7 = r.momentum_7d_pct;
            const m30 = r.momentum_30d_pct;
            const mPrev = r.momentum_prev_pct;
            const pctVal = m7 != null ? m7 : (m30 != null ? m30 : mPrev);
            const winLbl = m7 != null ? "7d" : (m30 != null ? "30d" : "prev");
            const pill = pctVal != null
              ? `<span class="pill ${{Number(pctVal) >= 0 ? "pill-emerald" : "pill-rose"}}">${{winLbl}} ${{Number(pctVal) >= 0 ? "+" : ""}}${{Number(pctVal).toFixed(1)}}%</span>`
              : `<span class="pill pill-slate">${{r.snapshots_count || 1}} snap</span>`;
            const sub = (m7 != null && m30 != null)
              ? `30d: ${{Number(m30) >= 0 ? "+" : ""}}${{Number(m30).toFixed(1)}}% • ${{Number(r.ccu_velocity_per_day || 0) >= 0 ? "+" : ""}}${{fmtInt(r.ccu_velocity_per_day || 0)}}/d`
              : `Peak Snapshot: ${{fmtInt(r.peak_snapshot_ccu || r.latest_ccu)}} CCU`;
            return `<div class="feed-row"><div style="display:flex; align-items:center; gap:9px; min-width:0; flex:1;">${{thumbHtml(r.app_id, r.name)}}<div style="min-width:0;"><div style="font-weight:700; font-size:0.82rem; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${{esc(r.name)}}</div><div style="font-size:0.70rem; color:#64748B;">${{esc(sub)}}</div></div></div><div style="display:flex; align-items:center; gap:8px; flex-shrink:0;"><span class="num-bold">${{fmtInt(r.latest_ccu)}}</span>${{pill}}</div></div>`;
          }}).join("");
          document.getElementById("overview-ccu-velocity").innerHTML = `<div class="card-title"><span>⚡ Live CCU Velocity</span>${{badgeHtml}}</div>${{notice}}<div class="feed-scroll">${{velRows}}</div>`;

          if (multiSync && ccuSnaps.length) {{
            const topIds = ccuVel.slice(0, 6).map(r => Number(r.app_id));
            const traces = topIds.map(aid => {{
              const pts = ccuSnaps.filter(s => Number(s.app_id) === aid);
              if (!pts.length) return null;
              return {{
                type: "scatter",
                mode: "lines+markers",
                name: String(pts[0].name).slice(0, 24),
                x: pts.map(p => p.captured_at),
                y: pts.map(p => Number(p.ccu)),
                line: {{ width: 2.3 }},
                marker: {{ size: 6 }}
              }};
            }}).filter(Boolean);
            Plotly.newPlot("chart-ccu-history", traces, {{
              ...basePlotlyLayout("Live CCU Historical Trajectory (ccu_snapshots)", 370, true),
              xaxis: {{ title: "Snapshot UTC", gridcolor: "#F1F5F9" }},
              yaxis: {{ title: "Concurrent Players", gridcolor: "#F1F5F9" }}
            }}, {{ responsive: true, displayModeBar: false }});
          }} else {{
            const baseBars = [...ccuVel].sort((a,b) => Number(b.latest_ccu || 0) - Number(a.latest_ccu || 0)).slice(0, 8).reverse();
            Plotly.newPlot("chart-ccu-history", [{{
              type: "bar",
              orientation: "h",
              x: baseBars.map(r => Number(r.latest_ccu || 0)),
              y: baseBars.map(r => String(r.name).slice(0, 24)),
              marker: {{ color: "#2563EB" }}
            }}], {{
              ...basePlotlyLayout("Latest CCU Snapshot Baseline (Run Syncs for 7d/30d Velocity)", 370, false),
              xaxis: {{ title: "Concurrent Players", gridcolor: "#F1F5F9" }}
            }}, {{ responsive: true, displayModeBar: false }});
          }}
        }}

        const leaders = [...GAMES].sort((a,b) => Number(b.net_revenue_usd || 0) - Number(a.net_revenue_usd || 0)).slice(0, 15);
        document.getElementById("overview-leaders-table").innerHTML = renderGamesTableHtml(leaders, "Top 15 Revenue Leaders — Executive Snapshot");
      }}

      // Render Page 2: Verified Milestones
      function renderMilestones() {{
        const calM = DATA.calibration_metrics || {{}};
        const isCv = calM.status === "calibrated_residual_cv";
        const nAnchors = Number(calM.n_anchors || verifiedGamesCount || 0);
        const reqAnchors = Number(calM.min_anchors_required || 10);
        const cvFolds = Number(calM.cv_folds || 0);
        const modeTxt = isCv ? `${{cvFolds}}-Fold CV Ridge` : "Dynamic Boxleiter";
        const modeSub = isCv
          ? `Verified Anchors Only (${{nAnchors}} titles)`
          : `Fallback (${{nAnchors}}/${{reqAnchors}} min anchors)`;
        const mapeRaw = calM.cv_mape_pct != null ? calM.cv_mape_pct : calM.baseline_mape_pct;
        const mapeTxt = mapeRaw != null ? `${{Number(mapeRaw).toFixed(1)}}%` : "—";
        const mapeSub = (calM.cv_mape_pct != null && calM.baseline_mape_pct != null)
          ? `Boxleiter Baseline: ${{Number(calM.baseline_mape_pct).toFixed(1)}}%`
          : "Out-of-Fold Anchor Error";
        const rmsleRaw = calM.cv_rmsle != null ? calM.cv_rmsle : calM.baseline_rmsle;
        const rmsleTxt = rmsleRaw != null ? Number(rmsleRaw).toFixed(3) : "—";
        const rmsleSub = (calM.cv_rmsle != null && calM.baseline_rmsle != null)
          ? `Baseline RMSLE: ${{Number(calM.baseline_rmsle).toFixed(3)}}`
          : "Log-Scale Error";
        const maeRaw = calM.cv_mae != null ? calM.cv_mae : calM.baseline_mae;
        const maeTxt = maeRaw != null ? fmtCompact(maeRaw) : "—";
        const excludedN = Number(calM.excluded_outliers || 0);
        const maeSub = excludedN > 0 ? `Excluded Outliers: ${{excludedN}}` : "Zero Target Leakage";
        document.getElementById("milestones-cv-metrics").innerHTML = `
          <div class="card" style="border-color:#2563EB; background:#F8FAFF;"><div class="kpi-label" style="color:#2563EB;">Calibration Engine</div><div class="kpi-value" style="font-size:1.35rem; color:#2563EB;">${{esc(modeTxt)}}</div><div class="kpi-sub">${{esc(modeSub)}}</div></div>
          <div class="card"><div class="kpi-label">${{isCv ? "CV Out-of-Fold MAPE" : "Anchor MAPE"}}</div><div class="kpi-value">${{mapeTxt}}</div><div class="kpi-sub">${{esc(mapeSub)}}</div></div>
          <div class="card"><div class="kpi-label">${{isCv ? "CV Out-of-Fold RMSLE" : "Anchor RMSLE"}}</div><div class="kpi-value">${{rmsleTxt}}</div><div class="kpi-sub">${{esc(rmsleSub)}}</div></div>
          <div class="card"><div class="kpi-label">${{isCv ? "CV Mean Abs. Error" : "Anchor MAE"}}</div><div class="kpi-value">${{maeTxt}}</div><div class="kpi-sub">${{esc(maeSub)}}</div></div>
        `;

        const seen = new Set();
        const spot = [];
        for (const r of milestoneAnns) {{
          if (!seen.has(r.app_id)) {{ seen.add(r.app_id); spot.push(r); }}
          if (spot.length >= 8) break;
        }}
        document.getElementById("milestones-spotlight").innerHTML = spot.map(item => {{
          const kind = item.extracted_milestone_kind || "copies_sold";
          const pillCls = kind === "dlc_milestone" ? "pill pill-purple" : kind === "copies_sold" ? "pill pill-emerald" : "pill pill-blue";
          const pillTxt = kind === "dlc_milestone" ? "DLC Expansion" : kind === "copies_sold" ? "Copies Sold" : "Players Reached";
          const banner = `https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/${{item.app_id}}/header.jpg`;
          return `<div class="ms-card"><div class="ms-banner" style="background-image:url('${{banner}}');"><div class="ms-banner-content"><span class="ms-gamename">${{esc(item.name)}}</span><span class="${{pillCls}}">${{pillTxt}}</span></div></div><div class="ms-body"><div><div class="ms-number">${{fmtInt(item.extracted_sales_milestone)}}</div><div class="ms-post">📢 "${{esc(item.title)}}"</div></div><div class="ms-meta"><span>AppID #${{item.app_id}}</span><span>📅 ${{esc(item.published_at)}}</span></div></div></div>`;
        }}).join("");

        const cal = GAMES.filter(g => g.confirmed_milestone_owners != null && Number(g.confirmed_milestone_owners) <= 45e6)
          .sort((a,b) => Number(a.confirmed_milestone_owners) - Number(b.confirmed_milestone_owners)).slice(-14);
        Plotly.newPlot("chart-calibration", [
          {{
            type: "bar", orientation: "h", name: "Official Announced Milestone",
            y: cal.map(g => String(g.name).slice(0, 28)),
            x: cal.map(g => Number(g.confirmed_milestone_owners)),
            marker: {{ color: "#2563EB" }}
          }},
          {{
            type: "bar", orientation: "h", name: "SteamPulse Hybrid Estimate (P50)",
            y: cal.map(g => String(g.name).slice(0, 28)),
            x: cal.map(g => Number(g.estimated_owners_p50)),
            marker: {{ color: "#10B981" }}
          }}
        ], {{
          ...basePlotlyLayout("Model Calibration vs. Official Developer Announcements (Log Scale)", 440, true),
          barmode: "group",
          xaxis: {{ type: "log", title: "Confirmed Copies / Players (Log Scale)", gridcolor: "#F1F5F9" }}
        }}, {{ responsive: true, displayModeBar: false }});

        document.getElementById("milestones-full-feed").innerHTML = renderMilestoneFeedHtml(milestoneAnns, 25);
      }}

      // Render Page 3: Catalog & Inspector
      function renderInspector(appId) {{
        const g = gameById.get(Number(appId)) || GAMES[0];
        if (!g) return;
        const gross = Number(g.gross_revenue_usd || 0);
        const net = Number(g.net_revenue_usd || 0);
        const deductions = Math.max(0, gross - net);
        const isFree = Boolean(g.is_free) || Number(g.price_usd || 0) <= 0;
        let segBar = "";
        if (gross > 0 && !isFree) {{
          const vat = Math.max(0, gross * (1 - Number(ECON.refund_and_vat_factor || 0.84)));
          const valve = Math.max(0, gross - net - vat);
          const np = Math.round((net / gross) * 1000) / 10;
          const vp = Math.round((valve / gross) * 1000) / 10;
          const tp = Math.max(0, Math.round((100 - np - vp) * 10) / 10);
          segBar = `<div class="seg-bar"><div style="width:${{np}}%;background:#818CF8;" title="Net Developer Revenue (${{np}}%)"></div><div style="width:${{vp}}%;background:#2DD4BF;" title="Valve Tiered Cut (${{vp}}%)"></div><div style="width:${{tp}}%;background:#D9F938;" title="VAT & Refunds (${{tp}}%)"></div></div>`;
        }}
        const banner = `https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/${{g.app_id}}/header.jpg`;
        const tags = String(g.top_tags || g.genres || "").split(",").map(s => s.trim()).filter(Boolean).slice(0, 5)
          .map(t => `<span class="pill pill-slate">${{esc(t)}}</span>`).join(" ");
        const msBadge = g.confirmed_milestone_owners
          ? `<span class="pill pill-emerald">✓ Verified: ${{fmtInt(g.confirmed_milestone_owners)}}</span>`
          : `<span class="pill pill-blue">Hybrid ML + Boxleiter</span>`;

        document.getElementById("inspector-hero").innerHTML = `<div class="hero-grid">
          <div class="card" style="display:flex; gap:16px; align-items:center;">
            <img src="${{banner}}" alt="${{esc(g.name)}}" onerror="this.style.display='none'" style="width:180px;height:86px;border-radius:12px;object-fit:cover;border:1px solid #E2E8F0;flex-shrink:0;" />
            <div style="min-width:0; flex:1;">
              <div style="display:flex; gap:6px; flex-wrap:wrap; margin-bottom:6px;"><span class="pill pill-dark">AppID #${{g.app_id}}</span>${{msBadge}}</div>
              <div style="font-size:1.15rem; font-weight:800;">${{esc(g.name)}}</div>
              <div style="font-size:0.78rem; color:#64748B; margin:4px 0 8px 0;">${{esc(g.developer || "Unknown")}} • Released ${{g.release_year || "N/A"}} • <strong>${{isFree ? "Free-to-Play" : "$" + Number(g.price_usd).toFixed(2) + " USD"}}</strong></div>
              <div style="display:flex; flex-wrap:wrap; gap:5px;">${{tags}}</div>
            </div>
          </div>
          <div class="card">
            <div class="card-title"><span>Revenue &amp; Telemetry Breakdown</span><span style="font-size:0.72rem; color:#64748B;">P10 / P50 / P90</span></div>
            <div style="display:grid; grid-template-columns:repeat(3,1fr); gap:10px;">
              <div><div style="font-size:1.08rem; font-weight:800;">${{fmtCompact(g.estimated_owners_p50)}}</div><div class="game-sub">Estimated Owners</div><div style="font-size:0.71rem; color:#10B981; font-weight:700; margin-top:2px;">${{fmtCompact(g.estimated_owners_p10)}} – ${{fmtCompact(g.estimated_owners_p90)}}</div></div>
              <div><div style="font-size:1.08rem; font-weight:800; color:#059669;">${{fmtCompact(net, "$")}}</div><div class="game-sub">Net Studio Revenue</div><div class="game-sub">Gross ${{fmtCompact(gross, "$")}} (-${{fmtCompact(deductions, "$")}})</div></div>
              <div><div style="font-size:1.08rem; font-weight:800; color:#2563EB;">${{fmtInt(g.current_ccu)}} CCU</div><div class="game-sub">${{fmtCompact(g.total_reviews)}} Reviews (${{Number(g.review_score_pct || 0).toFixed(1)}}%)</div></div>
            </div>
            ${{segBar}}
          </div>
        </div>`;

        const gameSnaps = (DATA.ccu_snapshots || []).filter(s => Number(s.app_id) === Number(g.app_id));
        const gameVel = (DATA.ccu_velocity || []).find(v => Number(v.app_id) === Number(g.app_id));
        const ccuHost = document.getElementById("inspector-ccu");
        if (gameSnaps.length >= 2) {{
          const velParts = [];
          if (gameVel && gameVel.momentum_7d_pct != null) velParts.push(`7d: ${{Number(gameVel.momentum_7d_pct) >= 0 ? "+" : ""}}${{Number(gameVel.momentum_7d_pct).toFixed(1)}}%`);
          if (gameVel && gameVel.momentum_30d_pct != null) velParts.push(`30d: ${{Number(gameVel.momentum_30d_pct) >= 0 ? "+" : ""}}${{Number(gameVel.momentum_30d_pct).toFixed(1)}}%`);
          if (gameVel && gameVel.ccu_velocity_per_day != null) velParts.push(`Velocity: ${{Number(gameVel.ccu_velocity_per_day) >= 0 ? "+" : ""}}${{fmtInt(gameVel.ccu_velocity_per_day)}} CCU/day`);
          const velSuffix = velParts.length ? ` (${{velParts.join(" • ")}})` : "";
          ccuHost.innerHTML = `<div class="card" style="padding:12px 14px;"><div id="inspector-ccu-plot" style="width:100%; min-height:260px;"></div></div>`;
          Plotly.newPlot("inspector-ccu-plot", [{{
            type: "scatter",
            mode: "lines+markers",
            fill: "tozeroy",
            fillcolor: "rgba(37,99,235,0.12)",
            line: {{ color: "#2563EB", width: 2.4 }},
            marker: {{ size: 6, color: "#2563EB" }},
            x: gameSnaps.map(s => s.captured_at),
            y: gameSnaps.map(s => Number(s.ccu))
          }}], {{
            ...basePlotlyLayout(`Live CCU Snapshot History — ${{g.name}}${{velSuffix}}`, 260, false),
            xaxis: {{ title: "Snapshot UTC", gridcolor: "#F1F5F9" }},
            yaxis: {{ title: "Concurrent Players", gridcolor: "#F1F5F9" }}
          }}, {{ responsive: true, displayModeBar: false }});
        }} else if (gameSnaps.length === 1) {{
          ccuHost.innerHTML = `<div style="font-size:0.78rem; color:#64748B;">Latest CCU Snapshot: <strong>${{fmtInt(gameSnaps[0].ccu)}}</strong> concurrent players (captured ${{esc(String(gameSnaps[0].captured_at).slice(0, 16))}} UTC).</div>`;
        }} else {{
          ccuHost.innerHTML = "";
        }}

        const gAnns = ANNS.filter(a => Number(a.app_id) === Number(g.app_id));
        document.getElementById("inspector-anns").innerHTML = gAnns.length
          ? `<div class="table-scroll"><table class="saas-table"><thead><tr><th>Published</th><th>Category</th><th>Official Announcement Headline</th><th style="text-align:right;">Milestone</th></tr></thead><tbody>${{gAnns.map(a => `<tr><td>${{esc(a.published_at)}}</td><td><span class="pill pill-slate">${{esc(a.announcement_type)}}</span></td><td>${{esc(a.title)}}</td><td style="text-align:right;" class="num-bold">${{a.extracted_sales_milestone ? fmtInt(a.extracted_sales_milestone) : "—"}}</td></tr>`).join("")}}</tbody></table></div>`
          : `<div style="font-size:0.80rem; color:#64748B;">No stored developer announcements for this title.</div>`;
      }}

      function renderCatalog() {{
        const q = document.getElementById("cat-search").value.trim().toLowerCase();
        const model = document.getElementById("cat-model").value;
        const sortBy = document.getElementById("cat-sort").value;

        let rows = GAMES.filter(g => {{
          const isFree = Boolean(g.is_free) || Number(g.price_usd || 0) <= 0;
          if (model === "paid" && isFree) return false;
          if (model === "f2p" && !isFree) return false;
          if (q) {{
            const hay = `${{g.name || ""}} ${{g.developer || ""}} ${{g.top_tags || ""}} ${{g.genres || ""}}`.toLowerCase();
            if (!hay.includes(q)) return false;
          }}
          return true;
        }});

        rows.sort((a, b) => {{
          if (sortBy === "top_seller_rank") return Number(a.top_seller_rank || 9999) - Number(b.top_seller_rank || 9999);
          return Number(b[sortBy] || 0) - Number(a[sortBy] || 0);
        }});

        document.getElementById("catalog-table").innerHTML = renderGamesTableHtml(rows, "Catalog Telemetry & Hybrid Revenue Leaderboard");
      }}

      // Render Page 4: Subgenre & Synergy Radar
      const broadTagSet = new Set(DATA.broad_descriptor_tags || []);
      let selectedYearlyTags = null;

      function renderYearlySection(subOnly) {{
        const allYearly = DATA.yearly_trends || [];
        const yearlyRows = subOnly ? allYearly.filter(r => !broadTagSet.has(String(r.tag))) : allYearly;
        const momRows = subOnly ? (DATA.yearly_momentum_subgenres || []) : (DATA.yearly_momentum_all || []);
        const availableYrTags = [...new Set(yearlyRows.map(r => String(r.tag)))].sort();

        if (selectedYearlyTags === null) {{
          const seedTags = (momRows.length ? momRows.map(m => String(m.tag)) : availableYrTags).slice(0, 5);
          selectedYearlyTags = new Set(seedTags);
        }}

        const pickerEl = document.getElementById("radar-yearly-tag-picker");
        pickerEl.innerHTML = availableYrTags.map(tag =>
          `<button type="button" class="tag-chip ${{selectedYearlyTags.has(tag) ? "selected" : ""}}" data-yr-tag="${{esc(tag)}}">${{esc(tag)}}</button>`
        ).join("");

        const rising = momRows.filter(r => r.trend_direction === "Rising").slice(0, 3);
        const declining = [...momRows].filter(r => r.trend_direction === "Declining")
          .sort((a,b) => Number(a.momentum_score || 0) - Number(b.momentum_score || 0)).slice(0, 3);
        const buildCol = (title, items, isRise) => {{
          const pCls = isRise ? "pill-emerald" : "pill-rose";
          const border = isRise ? "#10B981" : "#EF4444";
          const body = items.length
            ? items.map(r => {{
                const revD = Number(r.revenue_change_pct || 0);
                const supD = Number(r.supply_change_pct || 0);
                return `<div class="feed-row"><div><div style="font-weight:700; font-size:0.82rem;">${{esc(r.tag)}}</div><div style="font-size:0.70rem; color:#64748B;">${{r.first_year}}–${{r.latest_year}} • Recent Med. Net ${{fmtCompact(r.recent_median_net_rev_usd, "$")}} • Supply ${{supD >= 0 ? "+" : ""}}${{supD.toFixed(0)}}%</div></div><span class="pill ${{pCls}}">${{revD >= 0 ? "↑ +" : "↓ "}}${{revD.toFixed(1)}}% Rev</span></div>`;
              }}).join("")
            : `<div style="font-size:0.78rem; color:#64748B;">No subgenres currently meet this threshold.</div>`;
          return `<div class="card" style="border-top:3px solid ${{border}}; padding:14px 16px;"><div class="card-title" style="margin-bottom:8px;"><span>${{esc(title)}}</span><span class="pill ${{pCls}}">${{items.length}} Highlighted</span></div>${{body}}</div>`;
        }};
        document.getElementById("radar-yearly-momentum").innerHTML =
          buildCol("📈 Rising Subgenres (Release-Year Momentum)", rising, true)
          + buildCol("📉 Cooling / Declining Subgenres", declining, false);

        const metricSel = document.getElementById("radar-yearly-metric");
        const metricCol = metricSel.value || "median_net_revenue_usd";
        const metricLbl = metricSel.options[metricSel.selectedIndex]?.text || "Median Net Revenue ($)";
        const activeTags = [...selectedYearlyTags].filter(t => availableYrTags.includes(t));
        const yrTraces = activeTags.map(tag => {{
          const pts = yearlyRows.filter(r => String(r.tag) === tag).sort((a,b) => Number(a.release_year) - Number(b.release_year));
          return {{
            type: "scatter",
            mode: "lines+markers",
            name: tag,
            x: pts.map(p => Number(p.release_year)),
            y: pts.map(p => Number(p[metricCol] || 0)),
            line: {{ width: 2.4 }},
            marker: {{ size: 7 }}
          }};
        }});
        Plotly.newPlot("chart-yearly-trends", yrTraces, {{
          ...basePlotlyLayout(`Subgenre Performance by Release Year — ${{metricLbl}}`, 400, true),
          xaxis: {{ title: "Release Year", dtick: 1, gridcolor: "#F1F5F9" }},
          yaxis: {{
            title: metricLbl,
            tickprefix: metricCol === "median_net_revenue_usd" ? "$" : "",
            ticksuffix: metricCol === "hit_rate_100k_pct" ? "%" : "",
            gridcolor: "#F1F5F9"
          }}
        }}, {{ responsive: true, displayModeBar: false }});

        document.getElementById("radar-yearly-table").innerHTML = momRows.length
          ? `<div class="table-card"><div class="table-toolbar"><div class="table-title"><span>Yearly Subgenre Cohort Trajectories</span><span class="table-count">${{momRows.length}} Multi-Year Tags</span></div></div><div class="table-scroll"><table class="saas-table"><thead><tr><th>Subgenre / Tag</th><th>Trajectory</th><th>Span</th><th style="text-align:right;">Releases</th><th style="text-align:right;">Earlier Med. Net</th><th style="text-align:right;">Recent Med. Net</th><th style="text-align:right;">Rev Δ %</th><th style="text-align:right;">Supply Δ %</th></tr></thead><tbody>${{momRows.map(r => {{
            const dir = r.trend_direction;
            const pCls = dir === "Rising" ? "pill-emerald" : dir === "Declining" ? "pill-rose" : "pill-amber";
            const revD = Number(r.revenue_change_pct || 0);
            const supD = Number(r.supply_change_pct || 0);
            return `<tr><td><strong>${{esc(r.tag)}}</strong></td><td><span class="pill ${{pCls}}">${{esc(dir)}}</span></td><td>${{r.first_year}}–${{r.latest_year}}</td><td style="text-align:right;">${{r.total_releases}}</td><td style="text-align:right;">${{fmtCompact(r.earlier_median_net_rev_usd, "$")}}</td><td style="text-align:right;" class="num-rev">${{fmtCompact(r.recent_median_net_rev_usd, "$")}}</td><td style="text-align:right; font-weight:800; color:${{revD >= 0 ? "#059669" : "#B91C1C"}};">${{revD >= 0 ? "+" : ""}}${{revD.toFixed(1)}}%</td><td style="text-align:right; font-weight:700;">${{supD >= 0 ? "+" : ""}}${{supD.toFixed(1)}}%</td></tr>`;
          }}).join("")}}</tbody></table></div></div>`
          : "";
      }}

      function renderRadar() {{
        const subOnly = document.getElementById("radar-subgenres-only").checked;
        const minGames = Number(document.getElementById("radar-min-games").value);
        document.getElementById("radar-min-val").textContent = String(minGames);

        const source = subOnly ? (DATA.subgenre_trends || []) : (DATA.all_trends || []);
        const trends = source.filter(t => Number(t.game_count) >= minGames);

        const quadNames = ["Blue Ocean (High Opportunity)", "Consolidated Blockbuster", "Niche & Loyal", "Red Ocean (Crowded)"];
        const traces = quadNames.map(qn => {{
          const pts = trends.filter(t => t.market_quadrant === qn);
          return {{
            type: "scatter",
            mode: "markers+text",
            name: qn,
            x: pts.map(p => Number(p.game_count)),
            y: pts.map(p => Number(p.median_owners)),
            text: pts.map((p, i) => i < 3 ? p.tag : ""),
            textposition: "top center",
            hovertext: pts.map(p => `${{p.tag}}<br>Titles: ${{p.game_count}}<br>Med. Owners: ${{fmtInt(p.median_owners)}}<br>Med. Net Rev: ${{fmtCompact(p.median_net_revenue_usd, "$")}}<br>Blue Ocean Score: ${{p.blue_ocean_score}}`),
            hoverinfo: "text",
            marker: {{
              color: QUAD_COLORS[qn],
              size: pts.map(p => Math.max(12, Math.min(42, Math.sqrt(Number(p.median_net_revenue_usd || 100000)) / 90))),
              line: {{ color: "#FFFFFF", width: 1.5 }}
            }}
          }};
        }});
        Plotly.newPlot("chart-quadrant", traces, {{
          ...basePlotlyLayout("Subgenre Supply vs. Median Sales (Hover Any Bubble)", 450, true),
          xaxis: {{ title: "Top-Selling Titles (Supply)", gridcolor: "#F1F5F9" }},
          yaxis: {{ title: "Median Owners — P50 (Log)", type: "log", gridcolor: "#F1F5F9" }}
        }}, {{ responsive: true, displayModeBar: false }});

        const topRev = [...trends].sort((a,b) => Number(b.median_net_revenue_usd) - Number(a.median_net_revenue_usd)).slice(0, 12).reverse();
        Plotly.newPlot("chart-radar-rev", [{{
          type: "bar", orientation: "h",
          x: topRev.map(t => Number(t.median_net_revenue_usd)),
          y: topRev.map(t => t.tag),
          marker: {{ color: topRev.map(t => QUAD_COLORS[t.market_quadrant] || "#2563EB") }}
        }}], {{
          ...basePlotlyLayout("Top 12 Subgenres by Median Net Revenue", 410, false),
          xaxis: {{ tickprefix: "$", gridcolor: "#F1F5F9" }}
        }}, {{ responsive: true, displayModeBar: false }});

        const syns = (DATA.synergies || []).filter(s => Number(s.co_occurrence_count) >= Math.max(2, minGames - 1)).slice(0, 12).reverse();
        Plotly.newPlot("chart-radar-syn", [{{
          type: "bar", orientation: "h",
          x: syns.map(s => Number(s.synergy_lift)),
          y: syns.map(s => String(s.pair_label).slice(0, 26)),
          hovertext: syns.map(s => `${{s.pair_label}}<br>Lift: ${{s.synergy_lift}}x<br>Co-occurrence: ${{s.co_occurrence_count}}<br>Examples: ${{s.top_example_games}}`),
          hoverinfo: "text",
          marker: {{ color: "#2563EB" }}
        }}], {{
          ...basePlotlyLayout("Top 12 Mechanic Combinations by Synergy Lift", 410, false),
          xaxis: {{ ticksuffix: "x", gridcolor: "#F1F5F9" }}
        }}, {{ responsive: true, displayModeBar: false }});

        renderYearlySection(subOnly);
      }}

      // Render Page 5: Concept Simulator (runs live in browser)
      const allTagNames = [...new Set(TAGS.map(t => String(t.tag)))].sort();
      const preferredDefaults = ["Souls-like", "Action RPG", "Open World", "Roguelike", "Deckbuilding"].filter(t => allTagNames.includes(t));
      const selectedSimTags = new Set(preferredDefaults.slice(0, 3).length ? preferredDefaults.slice(0, 3) : allTagNames.slice(0, 2));

      const tagsByApp = new Map();
      for (const t of TAGS) {{
        const aid = Number(t.app_id);
        if (!tagsByApp.has(aid)) tagsByApp.set(aid, new Set());
        tagsByApp.get(aid).add(String(t.tag));
      }}

      function renderSimTagPicker() {{
        const picker = document.getElementById("sim-tag-picker");
        picker.innerHTML = allTagNames.map(tag =>
          `<button type="button" class="tag-chip ${{selectedSimTags.has(tag) ? "selected" : ""}}" data-tag="${{esc(tag)}}">${{esc(tag)}}</button>`
        ).join("");
      }}

      function renderSimulator() {{
        const price = Math.max(0, Number(document.getElementById("sim-price").value || 29.99));
        const score = Number(document.getElementById("sim-score").value || 86);
        const updates = Number(document.getElementById("sim-updates").value || 6);
        const cohortChoice = document.getElementById("sim-cohort").value || "auto";
        document.getElementById("sim-score-val").textContent = `${{score}}%`;
        document.getElementById("sim-updates-val").textContent = String(updates);

        if (!selectedSimTags.size || !GAMES.length) {{
          document.getElementById("sim-cohort-banner").innerHTML = "";
          document.getElementById("sim-kpis").innerHTML = `<div class="card" style="grid-column:1/-1;">Select at least one tag above to run the simulation.</div>`;
          return;
        }}

        const breakdown = {{
          top_sellers: GAMES.filter(g => g.data_source === "steam_top_sellers" || (!g.data_source && g.top_seller_rank != null)).length,
          benchmarks: GAMES.filter(g => g.data_source === "milestone_benchmark").length,
          broad_sample: GAMES.filter(g => g.data_source === "broad_sample").length,
          demo_snapshot: GAMES.filter(g => g.data_source === "demo_snapshot").length
        }};

        let activeGames = GAMES;
        let cohortFallback = false;
        if (cohortChoice === "broad_sample") {{
          const filtered = GAMES.filter(g => g.data_source === "broad_sample");
          if (filtered.length) activeGames = filtered;
          else cohortFallback = true;
        }} else if (cohortChoice === "top_sellers") {{
          const filtered = GAMES.filter(g => ["steam_top_sellers", "milestone_benchmark", "demo_snapshot", ""].includes(String(g.data_source || "")) || Boolean(g.in_latest_top_sellers));
          if (filtered.length) activeGames = filtered;
          else cohortFallback = true;
        }}

        const activeBroad = activeGames.filter(g => g.data_source === "broad_sample").length;
        const broadRatio = activeGames.length ? (activeBroad / activeGames.length) * 100 : 0;

        let comps = [];
        for (const g of activeGames) {{
          const gTags = tagsByApp.get(Number(g.app_id)) || new Set();
          let overlap = 0;
          for (const t of selectedSimTags) if (gTags.has(t)) overlap++;
          if (overlap > 0) comps.push({{ ...g, matching_tags_count: overlap, weight: Math.pow(overlap, 2.2) }});
        }}
        if (!comps.length) comps = activeGames.map(g => ({{ ...g, matching_tags_count: 0, weight: 1.0 }}));

        let cohortLabel = "Top-Seller Cohort Benchmark";
        let biasRisk = "high";
        let disclaimer = "";
        if (cohortChoice === "broad_sample" && activeBroad > 0) {{
          cohortLabel = "Broad Steam Sample (Long-Tail Included)";
          biasRisk = "low";
          disclaimer = `Modeled from ${{comps.length}} comparable titles inside the ${{activeGames.length}}-title broad Steam sample (excludes Top-100 hit selection bias).`;
        }} else if (activeBroad > 0) {{
          cohortLabel = "Stratified Catalog (Top Sellers + Broad Sample)";
          biasRisk = broadRatio >= 30 ? "low" : "moderate";
          const hint = broadRatio < 30
            ? "Sample more long-tail titles (steampulse collect --sample-broad 100) to further dampen hit bias."
            : "Percentiles reflect both breakout hits and broader long-tail Steam launches.";
          disclaimer = `Stratified cohort blending Top Sellers with ${{activeBroad}} broader long-tail Steam titles (${{broadRatio.toFixed(0)}}% broad sample). ${{hint}}`;
        }} else {{
          const fbNote = cohortFallback ? " Requested broad sample is not in this snapshot; showing Top-Seller Cohort." : "";
          disclaimer = `Survivorship Bias Notice: Projections reflect ${{comps.length}} matching titles in Steam's Top-Seller & Benchmark Cohort (${{activeGames.length}} commercial winners), NOT the all-Steam launch median. Run steampulse collect --sample-broad 50 to include long-tail releases.${{fbNote}}`;
        }}

        const riskPill = biasRisk === "low"
          ? `<span class="pill pill-emerald">Low Bias Risk</span>`
          : biasRisk === "moderate"
            ? `<span class="pill pill-blue">Moderate Bias Risk</span>`
            : `<span class="pill pill-amber">⚠ Top-Seller Cohort Bias</span>`;
        const borderAccent = biasRisk === "low" ? "#10B981" : biasRisk === "moderate" ? "#2563EB" : "#F59E0B";
        const parts = [`${{breakdown.top_sellers}} Top Sellers`, `${{breakdown.benchmarks}} Benchmarks`, `${{breakdown.broad_sample}} Broad Sample`];
        if (breakdown.demo_snapshot > 0) parts.push(`${{breakdown.demo_snapshot}} Demo`);
        document.getElementById("sim-cohort-banner").innerHTML = `
          <div class="card" style="padding:14px 18px; border-left:4px solid ${{borderAccent}};">
            <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px; margin-bottom:6px;">
              <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
                <span style="font-size:0.88rem; font-weight:800; color:#0F172A;">${{esc(cohortLabel)}}</span>
                ${{riskPill}}
              </div>
              <div style="font-size:0.75rem; font-weight:700; color:#475569;">
                Sample: ${{comps.length}} matched / ${{GAMES.length}} catalog (${{esc(parts.join(" • "))}})
              </div>
            </div>
            <div style="font-size:0.77rem; color:#475569; line-height:1.45;">${{esc(disclaimer)}}</div>
          </div>
        `;

        const totalW = comps.reduce((s, c) => s + c.weight, 0) || 1;
        const sorted = [...comps].sort((a,b) => Number(a.estimated_owners_p50 || 10000) - Number(b.estimated_owners_p50 || 10000));
        let cum = 0;
        const pts = sorted.map(c => {{ cum += c.weight / totalW; return [cum, Number(c.estimated_owners_p50 || 10000)]; }});

        function wQuantile(q) {{
          if (q <= pts[0][0]) return pts[0][1];
          for (let i = 1; i < pts.length; i++) {{
            if (q <= pts[i][0]) {{
              const frac = (q - pts[i-1][0]) / ((pts[i][0] - pts[i-1][0]) || 1);
              return pts[i-1][1] + frac * (pts[i][1] - pts[i-1][1]);
            }}
          }}
          return pts[pts.length - 1][1];
        }}

        const qMult = 1 + Math.max(-0.35, Math.min(0.45, (score - 82) * 0.022));
        const uMult = 1 + Math.max(-0.10, Math.min(0.28, (updates - 4) * 0.03));
        const pMult = 1 + Math.max(-0.18, Math.min(0.18, (19.99 - price) * 0.008));
        const mod = qMult * uMult * pMult;

        const o25 = Math.round(wQuantile(0.25) * mod);
        const o50 = Math.round(wQuantile(0.50) * mod);
        const o75 = Math.round(wQuantile(0.75) * mod);
        const o90 = Math.round(wQuantile(0.90) * mod);
        const refYr = DATA.reference_year || new Date().getUTCFullYear();
        const [, n25] = computeMarginalRevenues(o25, price, refYr);
        const [, n50] = computeMarginalRevenues(o50, price, refYr);
        const [, n75] = computeMarginalRevenues(o75, price, refYr);
        const [, n90] = computeMarginalRevenues(o90, price, refYr);

        document.getElementById("sim-kpis").innerHTML = `
          <div class="card"><div class="kpi-label">P25 Conservative</div><div class="kpi-value">${{fmtCompact(o25)}}</div><div class="kpi-sub">${{fmtCompact(n25, "$")}} Net USD</div></div>
          <div class="card" style="border-color:#2563EB; background:#F8FAFF;"><div class="kpi-label" style="color:#2563EB;">P50 Expected Median</div><div class="kpi-value" style="color:#2563EB;">${{fmtCompact(o50)}}</div><div class="kpi-sub" style="color:#059669; font-weight:700;">${{fmtCompact(n50, "$")}} Net USD</div></div>
          <div class="card"><div class="kpi-label">P75 Strong Hit</div><div class="kpi-value">${{fmtCompact(o75)}}</div><div class="kpi-sub">${{fmtCompact(n75, "$")}} Net USD</div></div>
          <div class="card"><div class="kpi-label">P90 Breakout Hit</div><div class="kpi-value" style="color:#8B5CF6;">${{fmtCompact(o90)}}</div><div class="kpi-sub">${{fmtCompact(n90, "$")}} Net USD</div></div>
        `;

        Plotly.newPlot("chart-sim", [{{
          type: "bar",
          x: ["P25<br>Conservative", "P50<br>Expected", "P75<br>Strong Hit", "P90<br>Breakout"],
          y: [n25, n50, n75, n90],
          text: [fmtCompact(n25, "$"), fmtCompact(n50, "$"), fmtCompact(n75, "$"), fmtCompact(n90, "$")],
          textposition: "outside",
          marker: {{ color: ["#94A3B8", "#2563EB", "#10B981", "#8B5CF6"] }}
        }}], {{
          ...basePlotlyLayout(`Projected Net Revenue — ${{cohortLabel}} (${{comps.length}} Titles)`, 360, false),
          yaxis: {{ tickprefix: "$", gridcolor: "#F1F5F9" }}
        }}, {{ responsive: true, displayModeBar: false }});

        const recs = [];
        const seenRec = new Set();
        for (const s of (DATA.synergies || [])) {{
          let cand = null, pair = null;
          if (selectedSimTags.has(s.tag_a) && !selectedSimTags.has(s.tag_b)) {{ cand = s.tag_b; pair = s.tag_a; }}
          else if (selectedSimTags.has(s.tag_b) && !selectedSimTags.has(s.tag_a)) {{ cand = s.tag_a; pair = s.tag_b; }}
          if (cand && !seenRec.has(cand)) {{
            seenRec.add(cand);
            recs.push({{ tag: cand, paired_with: pair, lift: s.synergy_lift, med: s.pair_median_owners }});
          }}
          if (recs.length >= 5) break;
        }}
        document.getElementById("sim-recs").innerHTML = `<div class="card-title"><span>💡 Complementary Mechanics</span></div>` + (
          recs.length
            ? `<div class="table-scroll"><table class="saas-table"><thead><tr><th>Suggested Tag</th><th>Pairs With</th><th style="text-align:right;">Lift</th><th style="text-align:right;">Med. Sales</th></tr></thead><tbody>${{recs.map(r => `<tr><td><strong>${{esc(r.tag)}}</strong></td><td>${{esc(r.paired_with)}}</td><td style="text-align:right; color:#059669; font-weight:800;">${{Number(r.lift).toFixed(2)}}x</td><td style="text-align:right;" class="num-bold">${{fmtCompact(r.med)}}</td></tr>`).join("")}}</tbody></table></div>`
            : `<div style="font-size:0.82rem; color:#64748B;">Select additional genre/mechanic tags to discover high-lift combinations.</div>`
        );

        const topComps = [...comps].sort((a,b) => (b.matching_tags_count - a.matching_tags_count) || (Number(b.estimated_owners_p50 || 0) - Number(a.estimated_owners_p50 || 0))).slice(0, 8);
        document.getElementById("sim-comparables").innerHTML = renderGamesTableHtml(topComps, "Closest Comparable Steam Releases");
      }}

      // Navigation & event wiring
      const renderedPages = new Set(["overview"]);
      function switchPage(pageId) {{
        document.querySelectorAll(".page").forEach(el => el.classList.toggle("active", el.id === `page-${{pageId}}`));
        document.querySelectorAll(".nav-btn").forEach(btn => btn.classList.toggle("active", btn.dataset.page === pageId));
        document.getElementById("page-title").textContent = PAGE_TITLES[pageId] || "SteamPulse";
        if (!renderedPages.has(pageId)) {{
          renderedPages.add(pageId);
          if (pageId === "milestones") renderMilestones();
          if (pageId === "catalog") {{
            renderCatalog();
            const sel = document.getElementById("inspector-select");
            if (sel && sel.value) renderInspector(sel.value);
          }}
          if (pageId === "radar") renderRadar();
          if (pageId === "simulator") {{ renderSimTagPicker(); renderSimulator(); }}
        }} else {{
          window.dispatchEvent(new Event("resize"));
        }}
      }}

      document.getElementById("nav-list").addEventListener("click", e => {{
        const btn = e.target.closest(".nav-btn");
        if (btn) switchPage(btn.dataset.page);
      }});

      // Populate Inspector dropdown
      const sortedForInspector = [...GAMES].sort((a,b) => Number(b.estimated_owners_p50 || 0) - Number(a.estimated_owners_p50 || 0));
      const selEl = document.getElementById("inspector-select");
      selEl.innerHTML = sortedForInspector.map(g =>
        `<option value="${{g.app_id}}">${{esc(g.name)}} (${{g.release_year || "N/A"}}) — ${{fmtCompact(g.estimated_owners_p50)}} est. owners</option>`
      ).join("");
      selEl.addEventListener("change", () => renderInspector(selEl.value));
      if (sortedForInspector.length) renderInspector(sortedForInspector[0].app_id);

      // Clicking any game row jumps to Catalog & Inspector for that game
      document.addEventListener("click", e => {{
        const tr = e.target.closest("tr[data-appid]");
        if (!tr) return;
        const aid = tr.dataset.appid;
        selEl.value = aid;
        switchPage("catalog");
        renderInspector(aid);
        document.getElementById("inspector-hero").scrollIntoView({{ behavior: "smooth", block: "nearest" }});
      }});

      ["cat-search", "cat-model", "cat-sort"].forEach(id =>
        document.getElementById(id).addEventListener("input", renderCatalog)
      );
      ["radar-subgenres-only", "radar-min-games"].forEach(id =>
        document.getElementById(id).addEventListener("input", renderRadar)
      );
      document.getElementById("radar-yearly-metric").addEventListener("change", () => {{
        renderYearlySection(document.getElementById("radar-subgenres-only").checked);
      }});
      document.getElementById("radar-yearly-tag-picker").addEventListener("click", e => {{
        const chip = e.target.closest("[data-yr-tag]");
        if (!chip) return;
        const tag = chip.dataset.yrTag;
        if (selectedYearlyTags === null) selectedYearlyTags = new Set();
        if (selectedYearlyTags.has(tag)) selectedYearlyTags.delete(tag);
        else selectedYearlyTags.add(tag);
        renderYearlySection(document.getElementById("radar-subgenres-only").checked);
      }});
      document.getElementById("sim-tag-picker").addEventListener("click", e => {{
        const chip = e.target.closest(".tag-chip");
        if (!chip) return;
        const tag = chip.dataset.tag;
        if (selectedSimTags.has(tag)) selectedSimTags.delete(tag);
        else selectedSimTags.add(tag);
        chip.classList.toggle("selected");
        renderSimulator();
      }});
      ["sim-price", "sim-score", "sim-updates", "sim-cohort"].forEach(id =>
        document.getElementById(id).addEventListener("input", renderSimulator)
      );

      renderOverview();
    }})();
  </script>
</body>
</html>
"""


def export_static_site(
    db_path: Path | str = DEFAULT_DB_PATH,
    output_dir: Path | str = Path("_site"),
    *,
    allow_demo_fallback: bool = True,
) -> Path:
    """Export the full interactive SteamPulse static web dashboard for GitHub Pages."""
    out_dir = Path(output_dir)
    data_dir = out_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    db = SteamPulseDB(db_path=db_path)
    payload = build_dashboard_payload(db, allow_demo_fallback=allow_demo_fallback)
    payload_json = json.dumps(payload, default=_json_safe, ensure_ascii=False)

    (data_dir / "dashboard_data.json").write_text(payload_json, encoding="utf-8")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    index_path = out_dir / "index.html"
    index_path.write_text(_render_static_html(payload_json), encoding="utf-8")
    return index_path
