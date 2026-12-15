"""Regression and unit tests for Sprint 1 (Phase 0) correctness and data safety improvements."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from unittest.mock import patch

import polars as pl

from steampulse.analytics.sales_estimator import HybridSalesEstimator
from steampulse.analytics.trend_analyzer import MarketTrendAnalyzer
from steampulse.config import (
    AVERAGE_DISCOUNT_REALIZATION,
    REFUND_AND_VAT_FACTOR,
    REGIONAL_PRICING_FACTOR,
    current_year,
)
from steampulse.storage.db import SteamPulseDB


def test_current_year_injectable() -> None:
    assert current_year(date(2028, 6, 15)) == 2028
    assert current_year() >= 2026


def test_marginal_valve_revenue_tiers_are_continuous() -> None:
    # Free-to-play always returns zero paid store revenue
    assert HybridSalesEstimator.compute_revenues(1_000_000, 0.0, is_free=True) == (0.0, 0.0)

    # Calculate owners needed to land just below and just above the $10M and $50M post-VAT thresholds
    realized_unit_after_vat = (
        50.0 * AVERAGE_DISCOUNT_REALIZATION * REGIONAL_PRICING_FACTOR * REFUND_AND_VAT_FACTOR
    )
    owners_at_10m = round(10_000_000.0 / realized_unit_after_vat)
    owners_at_50m = round(50_000_000.0 / realized_unit_after_vat)

    _, net_below_10m = HybridSalesEstimator.compute_revenues(
        owners_at_10m - 10, 50.0, release_year=2026, reference_year=2026
    )
    _, net_above_10m = HybridSalesEstimator.compute_revenues(
        owners_at_10m + 10, 50.0, release_year=2026, reference_year=2026
    )
    # Must be continuous across $10M (no sudden ~$400K flat-tier cliff jump)
    assert 0 < (net_above_10m - net_below_10m) < 1_000.0

    _, net_below_50m = HybridSalesEstimator.compute_revenues(
        owners_at_50m - 10, 50.0, release_year=2026, reference_year=2026
    )
    _, net_above_50m = HybridSalesEstimator.compute_revenues(
        owners_at_50m + 10, 50.0, release_year=2026, reference_year=2026
    )
    # Must be continuous across $50M (no sudden ~$2M flat-tier cliff jump)
    assert 0 < (net_above_50m - net_below_50m) < 1_000.0

    # Verify effective net share rises monotonically across tiers
    gross_small, net_small = HybridSalesEstimator.compute_revenues(
        10_000, 50.0, release_year=2026, reference_year=2026
    )
    gross_huge, net_huge = HybridSalesEstimator.compute_revenues(
        5_000_000, 50.0, release_year=2026, reference_year=2026
    )
    assert (net_huge / gross_huge) > (net_small / gross_small)


def test_dynamic_reference_year_affects_age_discount() -> None:
    gross_launch, _ = HybridSalesEstimator.compute_revenues(
        100_000, 30.0, release_year=2026, reference_year=2026
    )
    gross_older, _ = HybridSalesEstimator.compute_revenues(
        100_000, 30.0, release_year=2026, reference_year=2029
    )
    assert gross_older < gross_launch


def test_persisted_is_dlc_flag_used_instead_of_title_heuristics(tmp_path: Path) -> None:
    db = SteamPulseDB(db_path=tmp_path / "dlc_test.duckdb")
    db.upsert_games(
        [
            {
                "app_id": 1001,
                "name": "Expansion Tycoon",  # Base game whose title contains "Expansion"
                "release_year": 2025,
                "price_usd": 29.99,
                "is_dlc": False,
                "positive_reviews": 9000,
                "negative_reviews": 1000,
                "total_reviews": 10000,
                "current_ccu": 1000,
                "median_playtime_forever": 600,
            },
            {
                "app_id": 1002,
                "name": "Shadows of Winter",  # Actual DLC without "dlc"/"expansion" in title
                "release_year": 2025,
                "price_usd": 29.99,
                "is_dlc": True,
                "positive_reviews": 9000,
                "negative_reviews": 1000,
                "total_reviews": 10000,
                "current_ccu": 1000,
                "median_playtime_forever": 600,
            },
        ]
    )

    games_df = db.fetch_games_df()
    estimator = HybridSalesEstimator()
    estimates = {e["app_id"]: e for e in estimator.estimate_catalog(games_df, reference_year=2026)}

    assert estimates[1002]["effective_multiplier"] > estimates[1001]["effective_multiplier"]
    assert estimates[1002]["estimated_owners_p50"] > estimates[1001]["estimated_owners_p50"]


def test_atomic_catalog_sync_preserves_custom_apps_and_logs_runs(tmp_path: Path) -> None:
    db = SteamPulseDB(db_path=tmp_path / "sync_test.duckdb")

    # 1. Track a custom on-demand AppID
    db.sync_catalog_snapshot(
        games=[
            {
                "app_id": 99999,
                "name": "Custom Indie Gem",
                "top_seller_rank": None,
                "release_year": 2026,
                "price_usd": 14.99,
                "total_reviews": 2000,
                "positive_reviews": 1900,
                "negative_reviews": 100,
                "current_ccu": 400,
                "data_source": "on_demand_lookup",
            }
        ],
        tag_records=[{"app_id": 99999, "tag": "Roguelike", "votes": 100, "tag_share": 1.0}],
        announcements=[],
        scope="on_demand:99999",
        clear_previous_ranks=False,
    )

    # 2. Run a Top Sellers sync — custom app must survive and old top-seller ranks get cleared
    db.sync_catalog_snapshot(
        games=[
            {
                "app_id": 10,
                "name": "Top Seller #1",
                "top_seller_rank": 1,
                "release_year": 2026,
                "price_usd": 59.99,
                "total_reviews": 50_000,
                "positive_reviews": 45_000,
                "negative_reviews": 5_000,
                "current_ccu": 25_000,
                "data_source": "steam_top_sellers",
            }
        ],
        tag_records=[{"app_id": 10, "tag": "Action RPG", "votes": 500, "tag_share": 1.0}],
        announcements=[],
        scope="top_sellers:1",
        clear_previous_ranks=True,
    )

    # 3. Run a second Top Sellers sync where AppID 10 drops off and AppID 20 takes #1
    db.sync_catalog_snapshot(
        games=[
            {
                "app_id": 20,
                "name": "New Top Seller #1",
                "top_seller_rank": 1,
                "release_year": 2026,
                "price_usd": 39.99,
                "total_reviews": 30_000,
                "positive_reviews": 28_000,
                "negative_reviews": 2_000,
                "current_ccu": 18_000,
                "data_source": "steam_top_sellers",
            }
        ],
        tag_records=[{"app_id": 20, "tag": "Strategy", "votes": 400, "tag_share": 1.0}],
        announcements=[],
        scope="top_sellers:1",
        clear_previous_ranks=True,
    )

    games_df = db.fetch_games_df()
    by_id = {int(r["app_id"]): r for r in games_df.to_dicts()}

    assert 99999 in by_id, "Custom on-demand AppID must not be wiped by Top Sellers sync"
    assert by_id[10]["top_seller_rank"] is None
    assert by_id[10]["in_latest_top_sellers"] is False
    assert by_id[20]["top_seller_rank"] == 1
    assert by_id[20]["in_latest_top_sellers"] is True

    runs_df = db.fetch_collection_runs_df()
    assert runs_df.height == 3
    assert set(runs_df["status"].to_list()) == {"completed"}


def test_simulator_returns_top_comparable_games_and_hero_bar_is_dynamic() -> None:
    from steampulse.dashboard.components import render_single_game_hero_card

    enriched = pl.DataFrame(
        [
            {
                "app_id": i,
                "name": f"Game {i}",
                "estimated_owners_p50": 100_000 * i,
                "net_revenue_usd": 1_000_000.0 * i,
                "price_usd": 19.99,
                "review_score_pct": 88.0,
                "current_ccu": 500 * i,
                "release_year": 2025,
                "median_playtime_forever": 600,
                "dev_activity_score": 50.0,
            }
            for i in range(1, 5)
        ]
    )
    tags = pl.DataFrame(
        [
            {"app_id": i, "tag": "Deckbuilding", "votes": 100, "tag_share": 0.5}
            for i in range(1, 5)
        ]
    )
    sim = MarketTrendAnalyzer().simulate_new_game(
        enriched, tags, selected_tags=["Deckbuilding"], price_usd=19.99, reference_year=2026
    )
    assert "top_comparable_games" in sim
    assert len(sim["top_comparable_games"]) == 4

    # Verify hero card renders dynamic percentages for paid game and omits bar for F2P
    rendered: list[str] = []
    with patch("steampulse.dashboard.components.st.markdown", side_effect=lambda h, **_: rendered.append(h)):
        render_single_game_hero_card(
            {
                "app_id": 1245620,
                "name": "Paid Hit",
                "is_free": False,
                "price_usd": 59.99,
                "gross_revenue_usd": 100_000_000.0,
                "net_revenue_usd": 65_000_000.0,
                "estimated_owners_p10": 1_000_000,
                "estimated_owners_p50": 1_500_000,
                "estimated_owners_p90": 2_000_000,
                "current_ccu": 10_000,
                "total_reviews": 50_000,
                "review_score_pct": 92.0,
            }
        )
        render_single_game_hero_card(
            {
                "app_id": 730,
                "name": "Free Hit",
                "is_free": True,
                "price_usd": 0.0,
                "gross_revenue_usd": 0.0,
                "net_revenue_usd": 0.0,
                "estimated_owners_p10": 1_000_000,
                "estimated_owners_p50": 2_000_000,
                "estimated_owners_p90": 3_000_000,
                "current_ccu": 500_000,
                "total_reviews": 1_000_000,
                "review_score_pct": 88.0,
            }
        )

    assert "sp-seg-bar" in rendered[0]
    assert "width:65.0%" in rendered[0]
    assert "sp-seg-bar" not in rendered[1]


def test_sync_catalog_clears_stale_tags_and_persists_atomic_estimates(tmp_path: Path) -> None:
    db = SteamPulseDB(db_path=tmp_path / "atomic_tags_estimates.duckdb")

    db.sync_catalog_snapshot(
        games=[
            {
                "app_id": 500,
                "name": "Tag Shift Game",
                "release_year": 2026,
                "price_usd": 19.99,
                "total_reviews": 1_000,
                "positive_reviews": 900,
                "negative_reviews": 100,
                "current_ccu": 200,
            }
        ],
        tag_records=[{"app_id": 500, "tag": "Old Tag", "votes": 100, "tag_share": 1.0}],
        announcements=[],
        scope="test:seed",
    )
    assert db.fetch_tags_df().height == 1

    # Re-sync the same app with an empty tag list + atomic sales estimate
    stats = db.sync_catalog_snapshot(
        games=[
            {
                "app_id": 500,
                "name": "Tag Shift Game",
                "release_year": 2026,
                "price_usd": 19.99,
                "total_reviews": 1_200,
                "positive_reviews": 1_080,
                "negative_reviews": 120,
                "current_ccu": 250,
            }
        ],
        tag_records=[],
        announcements=[],
        estimates=[
            {
                "app_id": 500,
                "boxleiter_owners": 40_000,
                "ccu_implied_owners": 35_000,
                "ml_predicted_owners": 38_000,
                "estimated_owners_p10": 25_000,
                "estimated_owners_p50": 38_000,
                "estimated_owners_p90": 55_000,
                "gross_revenue_usd": 500_000.0,
                "net_revenue_usd": 294_000.0,
                "confidence_score": 0.72,
                "effective_multiplier": 31.6,
                "estimation_method": "hybrid_test",
                "confirmed_milestone_owners": None,
                "milestone_headline": None,
            }
        ],
        scope="test:clear_tags_and_estimate",
    )

    assert stats["estimates_stored"] == 1
    assert db.fetch_tags_df().is_empty(), "Stale tags must be cleared when synced app has no tags"
    enriched = db.fetch_enriched_games_df()
    assert enriched.height == 1
    assert int(enriched["estimated_owners_p50"][0]) == 38_000

