"""Unit and integration tests for historical CCU snapshots, velocity queries, and yearly subgenre trajectories."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import polars as pl
import pytest

from steampulse.analytics.trend_analyzer import MarketTrendAnalyzer
from steampulse.dashboard.components import (
    render_ccu_velocity_card,
    render_yearly_momentum_strip,
)
from steampulse.storage.db import SteamPulseDB


def test_ccu_snapshots_and_7d_30d_velocity_queries(tmp_path: Path) -> None:
    db = SteamPulseDB(db_path=tmp_path / "ccu_velocity.duckdb")
    db.upsert_games(
        [
            {
                "app_id": 101,
                "name": "Rising Co-op Hit",
                "top_seller_rank": 1,
                "release_year": 2025,
                "price_usd": 29.99,
                "total_reviews": 15_000,
                "positive_reviews": 14_000,
                "negative_reviews": 1_000,
                "current_ccu": 2_000,
                "data_source": "steam_top_sellers",
            },
            {
                "app_id": 102,
                "name": "Cooling Singleplayer",
                "top_seller_rank": 2,
                "release_year": 2024,
                "price_usd": 39.99,
                "total_reviews": 20_000,
                "positive_reviews": 18_000,
                "negative_reviews": 2_000,
                "current_ccu": 800,
                "data_source": "steam_top_sellers",
            },
            {
                "app_id": 103,
                "name": "Fresh Launch Single Snap",
                "top_seller_rank": 3,
                "release_year": 2026,
                "price_usd": 19.99,
                "total_reviews": 500,
                "positive_reviews": 450,
                "negative_reviews": 50,
                "current_ccu": 400,
                "data_source": "steam_top_sellers",
            },
            {
                "app_id": 104,
                "name": "Zero Baseline Edge",
                "top_seller_rank": 4,
                "release_year": 2025,
                "price_usd": 9.99,
                "total_reviews": 300,
                "positive_reviews": 250,
                "negative_reviews": 50,
                "current_ccu": 120,
                "data_source": "broad_sample",
            },
        ]
    )

    vel_initial = db.fetch_ccu_velocity_df()
    assert vel_initial.height == 4
    by_id_init = {int(r["app_id"]): r for r in vel_initial.to_dicts()}
    assert by_id_init[101]["snapshots_count"] == 1
    assert by_id_init[101]["momentum_7d_pct"] is None
    assert by_id_init[101]["momentum_30d_pct"] is None

    # Fetch the timestamp of the latest snapshot created by upsert_games
    snap_df = db.fetch_ccu_snapshots_df(app_id=101)
    latest_ts = snap_df["captured_at"][0]

    # Insert deterministic historical snapshots (-30d, -7d, -1d) strictly before latest_ts
    db.insert_ccu_snapshots(
        [
            # Rising Co-op Hit: 1000 (-30d) -> 1600 (-7d) -> 1800 (-1d) -> 2000 (now)
            (101, latest_ts - timedelta(days=30), 1_000),
            (101, latest_ts - timedelta(days=7), 1_600),
            (101, latest_ts - timedelta(days=1), 1_800),
            # Cooling Singleplayer: 1600 (-30d) -> 1000 (-7d) -> 900 (-1d) -> 800 (now)
            (102, latest_ts - timedelta(days=30), 1_600),
            (102, latest_ts - timedelta(days=7), 1_000),
            (102, latest_ts - timedelta(days=1), 900),
            # Zero Baseline Edge: 0 (-7d) -> 120 (now) must not divide by zero
            (104, latest_ts - timedelta(days=7), 0),
        ]
    )

    all_snaps = db.fetch_ccu_snapshots_df()
    assert all_snaps.height == 11
    recent_10d = db.fetch_ccu_snapshots_df(days=10)
    assert recent_10d.height < all_snaps.height

    vel_df = db.fetch_ccu_velocity_df()
    by_id = {int(r["app_id"]): r for r in vel_df.to_dicts()}

    rising = by_id[101]
    assert rising["snapshots_count"] == 4
    assert rising["latest_ccu"] == 2_000
    assert rising["previous_ccu"] == 1_800
    assert rising["baseline_7d_ccu"] == 1_600
    assert rising["delta_7d"] == 400
    assert rising["momentum_7d_pct"] == pytest.approx(25.0)
    assert rising["baseline_30d_ccu"] == 1_000
    assert rising["delta_30d"] == 1_000
    assert rising["momentum_30d_pct"] == pytest.approx(100.0)
    assert rising["ccu_velocity_per_day"] == pytest.approx(400.0 / 7.0, abs=0.2)

    cooling = by_id[102]
    assert cooling["snapshots_count"] == 4
    assert cooling["delta_7d"] == -200
    assert cooling["momentum_7d_pct"] == pytest.approx(-20.0)
    assert cooling["momentum_30d_pct"] == pytest.approx(-50.0)
    assert cooling["peak_snapshot_ccu"] == 1_600
    assert cooling["ccu_velocity_per_day"] < 0

    single = by_id[103]
    assert single["snapshots_count"] == 1
    assert single["momentum_7d_pct"] is None

    zero_edge = by_id[104]
    assert zero_edge["snapshots_count"] == 2
    assert zero_edge["delta_7d"] == 120
    assert zero_edge["momentum_7d_pct"] is None

    multi_only = db.fetch_ccu_velocity_df(min_snapshots=2)
    assert 103 not in set(multi_only["app_id"].to_list())

    # Reference time before the latest snapshot yields a historical point-in-time view
    past_vel = db.fetch_ccu_velocity_df(
        reference_time=datetime.now(UTC).replace(tzinfo=None) - timedelta(days=5)
    )
    past_by_id = {int(r["app_id"]): r for r in past_vel.to_dicts()}
    assert past_by_id[101]["latest_ccu"] == 1_600


def test_yearly_trends_and_rising_declining_momentum() -> None:
    enriched = pl.DataFrame(
        [
            # Rising subgenre: Roguelike (2022 -> 2025 growing revenue and supply)
            {
                "app_id": 1,
                "release_year": 2022,
                "estimated_owners_p50": 200_000,
                "net_revenue_usd": 1_500_000.0,
                "current_ccu": 1_000,
            },
            {
                "app_id": 2,
                "release_year": 2024,
                "estimated_owners_p50": 900_000,
                "net_revenue_usd": 7_500_000.0,
                "current_ccu": 5_000,
            },
            {
                "app_id": 3,
                "release_year": 2025,
                "estimated_owners_p50": 1_200_000,
                "net_revenue_usd": 10_000_000.0,
                "current_ccu": 8_000,
            },
            # Declining subgenre: Arena Shooter (2022 big -> 2025 much smaller)
            {
                "app_id": 4,
                "release_year": 2022,
                "estimated_owners_p50": 1_500_000,
                "net_revenue_usd": 12_000_000.0,
                "current_ccu": 4_000,
            },
            {
                "app_id": 5,
                "release_year": 2025,
                "estimated_owners_p50": 120_000,
                "net_revenue_usd": 900_000.0,
                "current_ccu": 200,
            },
            # Free-to-play tag ($0 revenue) rising via owners count
            {
                "app_id": 6,
                "release_year": 2022,
                "estimated_owners_p50": 500_000,
                "net_revenue_usd": 0.0,
                "current_ccu": 2_000,
            },
            {
                "app_id": 7,
                "release_year": 2025,
                "estimated_owners_p50": 2_500_000,
                "net_revenue_usd": 0.0,
                "current_ccu": 15_000,
            },
        ]
    )
    tags = pl.DataFrame(
        [
            {"app_id": 1, "tag": "Roguelike", "votes": 100, "tag_share": 0.5},
            {"app_id": 1, "tag": "Action", "votes": 100, "tag_share": 0.5},
            {"app_id": 2, "tag": "Roguelike", "votes": 100, "tag_share": 0.5},
            {"app_id": 3, "tag": "Roguelike", "votes": 100, "tag_share": 0.5},
            {"app_id": 4, "tag": "Arena Shooter", "votes": 100, "tag_share": 1.0},
            {"app_id": 5, "tag": "Arena Shooter", "votes": 100, "tag_share": 1.0},
            {"app_id": 6, "tag": "Extraction Shooter", "votes": 100, "tag_share": 1.0},
            {"app_id": 7, "tag": "Extraction Shooter", "votes": 100, "tag_share": 1.0},
        ]
    )

    analyzer = MarketTrendAnalyzer()
    sub_yearly = analyzer.analyze_yearly_trends(enriched, tags, subgenres_only=True)
    assert "Action" not in set(sub_yearly["tag"].to_list())
    assert {"Roguelike", "Arena Shooter", "Extraction Shooter"} == set(sub_yearly["tag"].to_list())

    mom_df = analyzer.summarize_yearly_momentum(sub_yearly, min_years=2)
    by_tag = {str(r["tag"]): r for r in mom_df.to_dicts()}

    assert by_tag["Roguelike"]["trend_direction"] == "Rising"
    assert by_tag["Roguelike"]["revenue_change_pct"] > 100.0

    assert by_tag["Arena Shooter"]["trend_direction"] == "Declining"
    assert by_tag["Arena Shooter"]["revenue_change_pct"] < -50.0

    assert by_tag["Extraction Shooter"]["trend_direction"] == "Rising"
    assert by_tag["Extraction Shooter"]["owners_change_pct"] == pytest.approx(400.0)


def test_render_ccu_velocity_and_yearly_momentum_components() -> None:
    vel_rows = [
        {
            "app_id": 1245620,
            "name": "ELDEN RING <Test>",
            "latest_ccu": 48_500,
            "snapshots_count": 4,
            "peak_snapshot_ccu": 50_000,
            "momentum_7d_pct": 12.4,
            "momentum_30d_pct": 28.0,
            "ccu_velocity_per_day": 650.0,
        },
        {
            "app_id": 1623730,
            "name": "Palworld",
            "latest_ccu": 41_200,
            "snapshots_count": 4,
            "peak_snapshot_ccu": 45_000,
            "momentum_7d_pct": -5.2,
            "momentum_30d_pct": -11.0,
            "ccu_velocity_per_day": -320.0,
        },
    ]
    mom_rows = [
        {
            "tag": "Roguelike",
            "trend_direction": "Rising",
            "first_year": 2021,
            "latest_year": 2025,
            "recent_median_net_rev_usd": 8_500_000.0,
            "revenue_change_pct": 64.5,
            "supply_change_pct": 50.0,
            "momentum_score": 59.4,
        },
        {
            "tag": "Arena Shooter",
            "trend_direction": "Declining",
            "first_year": 2020,
            "latest_year": 2025,
            "recent_median_net_rev_usd": 900_000.0,
            "revenue_change_pct": -45.0,
            "supply_change_pct": -20.0,
            "momentum_score": -36.2,
        },
    ]

    rendered: list[str] = []
    with patch(
        "steampulse.dashboard.components.st.markdown",
        side_effect=lambda h, **_: rendered.append(h),
    ):
        render_ccu_velocity_card(vel_rows, max_snapshots=4)
        render_ccu_velocity_card(vel_rows[:1], max_snapshots=1)
        render_yearly_momentum_strip(mom_rows)

    assert "7d +12.4%" in rendered[0]
    assert "ELDEN RING &lt;Test&gt;" in rendered[0]
    assert "sp-pill-rose" in rendered[0]
    assert "1 Sync Baseline" in rendered[1]
    assert "Rising Subgenres" in rendered[2]
    assert "Roguelike" in rendered[2]
    assert "Arena Shooter" in rendered[2]
