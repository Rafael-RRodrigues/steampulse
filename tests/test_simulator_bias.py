"""Tests for Top-Seller survivorship-bias controls and cohort scoping in simulate_new_game()."""

from __future__ import annotations

from unittest.mock import patch

import polars as pl

from steampulse.analytics.trend_analyzer import MarketTrendAnalyzer
from steampulse.dashboard.components import render_simulator_cohort_banner


def _build_mixed_catalog() -> tuple[pl.DataFrame, pl.DataFrame]:
    """Create a synthetic catalog mixing Top-Seller hits and long-tail broad_sample titles."""
    top_sellers = [
        {
            "app_id": 100 + i,
            "name": f"Top Hit {i}",
            "estimated_owners_p50": 1_000_000 * (i + 1),
            "net_revenue_usd": 10_000_000.0 * (i + 1),
            "price_usd": 29.99,
            "review_score_pct": 90.0,
            "current_ccu": 15_000,
            "release_year": 2025,
            "median_playtime_forever": 1_200,
            "dev_activity_score": 70.0,
            "data_source": "steam_top_sellers",
            "in_latest_top_sellers": True,
        }
        for i in range(4)
    ]
    broad_long_tail = [
        {
            "app_id": 500 + i,
            "name": f"Indie Long Tail {i}",
            "estimated_owners_p50": 15_000 + i * 5_000,
            "net_revenue_usd": 120_000.0 + i * 35_000.0,
            "price_usd": 14.99,
            "review_score_pct": 81.0,
            "current_ccu": 45,
            "release_year": 2025,
            "median_playtime_forever": 320,
            "dev_activity_score": 35.0,
            "data_source": "broad_sample",
            "in_latest_top_sellers": False,
        }
        for i in range(6)
    ]
    games_df = pl.DataFrame([*top_sellers, *broad_long_tail])
    tags_df = pl.DataFrame(
        [
            {"app_id": int(r["app_id"]), "tag": tag, "votes": 100, "tag_share": 0.5}
            for r in [*top_sellers, *broad_long_tail]
            for tag in ("Roguelike", "Deckbuilding")
        ]
    )
    return games_df, tags_df


def test_simulator_labels_top_seller_cohort_and_high_bias_without_broad_sample() -> None:
    games_df, tags_df = _build_mixed_catalog()
    top_only_df = games_df.filter(pl.col("data_source") == "steam_top_sellers")
    top_tags_df = tags_df.filter(pl.col("app_id") < 500)

    res = MarketTrendAnalyzer().simulate_new_game(
        top_only_df,
        top_tags_df,
        selected_tags=["Roguelike", "Deckbuilding"],
        price_usd=19.99,
        reference_year=2026,
    )
    assert res["cohort_scope"] == "top_seller_cohort"
    assert res["cohort_label"] == "Top-Seller Cohort Benchmark"
    assert res["survivorship_bias_risk"] == "high"
    assert res["has_broad_sample"] is False
    assert res["catalog_total_count"] == 4
    assert "Survivorship Bias Notice" in res["cohort_disclaimer"]
    assert "--sample-broad" in res["cohort_disclaimer"]


def test_simulator_stratified_and_broad_sample_cohorts_dampen_hit_bias() -> None:
    games_df, tags_df = _build_mixed_catalog()
    analyzer = MarketTrendAnalyzer()

    res_top = analyzer.simulate_new_game(
        games_df,
        tags_df,
        selected_tags=["Roguelike", "Deckbuilding"],
        price_usd=19.99,
        reference_year=2026,
        cohort_scope="top_sellers",
    )
    res_auto = analyzer.simulate_new_game(
        games_df,
        tags_df,
        selected_tags=["Roguelike", "Deckbuilding"],
        price_usd=19.99,
        reference_year=2026,
        cohort_scope="auto",
    )
    res_broad = analyzer.simulate_new_game(
        games_df,
        tags_df,
        selected_tags=["Roguelike", "Deckbuilding"],
        price_usd=19.99,
        reference_year=2026,
        cohort_scope="broad_sample",
    )

    assert res_top["cohort_scope"] == "top_seller_cohort"
    assert res_top["survivorship_bias_risk"] == "high"

    assert res_auto["cohort_scope"] == "stratified_catalog"
    assert res_auto["has_broad_sample"] is True
    assert res_auto["broad_sample_ratio_pct"] == 60.0
    assert res_auto["survivorship_bias_risk"] == "low"
    assert res_auto["cohort_breakdown"]["broad_sample"] == 6
    assert res_auto["cohort_breakdown"]["top_sellers"] == 4

    assert res_broad["cohort_scope"] == "broad_sample"
    assert res_broad["survivorship_bias_risk"] == "low"
    assert res_broad["comparable_count"] == 6

    # Broad sample and stratified catalog must dampen inflated Top-Seller P50 projections
    assert res_broad["owners_p50"] < res_auto["owners_p50"] < res_top["owners_p50"]

    # Requesting broad_sample when none exists falls back cleanly
    top_only_df = games_df.filter(pl.col("data_source") == "steam_top_sellers")
    res_missing_broad = analyzer.simulate_new_game(
        top_only_df,
        tags_df.filter(pl.col("app_id") < 500),
        selected_tags=["Roguelike"],
        reference_year=2026,
        cohort_scope="broad_sample",
    )
    assert res_missing_broad["cohort_fallback_used"] is True
    assert res_missing_broad["cohort_scope"] == "top_seller_cohort"


def test_render_simulator_cohort_banner_outputs_risk_pills() -> None:
    games_df, tags_df = _build_mixed_catalog()
    analyzer = MarketTrendAnalyzer()
    res_high = analyzer.simulate_new_game(
        games_df.filter(pl.col("data_source") == "steam_top_sellers"),
        tags_df.filter(pl.col("app_id") < 500),
        selected_tags=["Roguelike"],
        reference_year=2026,
    )
    res_low = analyzer.simulate_new_game(
        games_df,
        tags_df,
        selected_tags=["Roguelike"],
        reference_year=2026,
        cohort_scope="broad_sample",
    )

    rendered: list[str] = []
    with patch("steampulse.dashboard.components.st.markdown", side_effect=lambda h, **_: rendered.append(h)):
        render_simulator_cohort_banner(res_high)
        render_simulator_cohort_banner(res_low)

    assert "Top-Seller Cohort Benchmark" in rendered[0]
    assert "Top-Seller Cohort Bias" in rendered[0]
    assert "Broad Steam Sample" in rendered[1]
    assert "Low Bias Risk" in rendered[1]
