"""Comprehensive Streamlit AppTest smoke and interactive tests across all dashboard pages."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from steampulse.analytics.sales_estimator import HybridSalesEstimator
from steampulse.dashboard import app as dashboard_app
from steampulse.dashboard import views
from steampulse.dashboard.state import clear_dashboard_caches, get_db
from steampulse.dashboard.static_exporter import _seed_demo_catalog
from steampulse.dashboard.views import PAGE_SPECS
from steampulse.storage.db import SteamPulseDB

APP_FILE = str(Path(dashboard_app.__file__).resolve())
VIEWS_DIR = Path(views.__file__).resolve().parent


@pytest.fixture(autouse=True)
def _reset_streamlit_caches() -> Iterator[None]:
    get_db.clear()
    clear_dashboard_caches()
    yield
    get_db.clear()
    clear_dashboard_caches()


def _activate_db(monkeypatch: pytest.MonkeyPatch, db_path: Path) -> None:
    """Point STEAMPULSE_DB_PATH at db_path and reset all Streamlit resource/data caches."""
    monkeypatch.setenv("STEAMPULSE_DB_PATH", str(db_path))
    get_db.clear()
    clear_dashboard_caches()


def _seed_minimal_catalog(
    db: SteamPulseDB,
    *,
    include_broad: bool = False,
    with_null_milestone_post: bool = False,
) -> None:
    """Seed a lightweight catalog with a single CCU snapshot per game and custom non-default tags."""
    games: list[dict[str, Any]] = [
        {
            "app_id": 91001,
            "name": "Tactics Forge",
            "top_seller_rank": 1,
            "developer": "Hex Studio",
            "publisher": "Hex Studio",
            "release_date": "Mar 2024",
            "release_year": 2024,
            "price_usd": 19.99,
            "is_free": False,
            "positive_reviews": 4500,
            "negative_reviews": 500,
            "total_reviews": 5000,
            "review_score_pct": 90.0,
            "current_ccu": 1200,
            "peak_ccu": 2400,
            "median_playtime_forever": 540,
            "genres": "Strategy, Turn-Based",
            "data_source": "steam_top_sellers",
        },
        {
            "app_id": 91002,
            "name": "Puzzle Lantern",
            "top_seller_rank": 2,
            "developer": "Lantern Works",
            "publisher": "Lantern Works",
            "release_date": "Jun 2025",
            "release_year": 2025,
            "price_usd": 14.99,
            "is_free": False,
            "positive_reviews": 2200,
            "negative_reviews": 300,
            "total_reviews": 2500,
            "review_score_pct": 88.0,
            "current_ccu": 650,
            "peak_ccu": 1100,
            "median_playtime_forever": 300,
            "genres": "Puzzle, Strategy",
            "data_source": "steam_top_sellers",
        },
        {
            "app_id": 91003,
            "name": "Arena Freefall",
            "top_seller_rank": 3,
            "developer": "Arena Labs",
            "publisher": "Arena Labs",
            "release_date": "Jan 2026",
            "release_year": 2026,
            "price_usd": 0.0,
            "is_free": True,
            "positive_reviews": 8000,
            "negative_reviews": 2000,
            "total_reviews": 10000,
            "review_score_pct": 80.0,
            "current_ccu": 4100,
            "peak_ccu": 7500,
            "median_playtime_forever": 720,
            "genres": "Free to Play, Strategy",
            "data_source": "steam_top_sellers",
        },
    ]
    if include_broad:
        games.append(
            {
                "app_id": 91004,
                "name": "Quiet Clockwork",
                "top_seller_rank": None,
                "developer": "Small Indie",
                "publisher": "Small Indie",
                "release_date": "Feb 2025",
                "release_year": 2025,
                "price_usd": 9.99,
                "is_free": False,
                "positive_reviews": 180,
                "negative_reviews": 20,
                "total_reviews": 200,
                "review_score_pct": 90.0,
                "current_ccu": 45,
                "peak_ccu": 90,
                "median_playtime_forever": 180,
                "genres": "Puzzle",
                "data_source": "broad_sample",
            }
        )

    tags = [
        {"app_id": 91001, "tag": "Turn-Based", "votes": 300, "tag_share": 0.6},
        {"app_id": 91002, "tag": "Puzzle", "votes": 250, "tag_share": 0.7},
        {"app_id": 91003, "tag": "Deckbuilder", "votes": 400, "tag_share": 0.5},
    ]
    if include_broad:
        tags.append({"app_id": 91004, "tag": "Puzzle", "votes": 120, "tag_share": 0.8})

    anns: list[dict[str, Any]] = []
    if with_null_milestone_post:
        anns.append(
            {
                "gid": "91001-patch-1",
                "app_id": 91001,
                "title": "Balance Patch 1.1",
                "contents": "General bug fixes and tuning.",
                "published_at": datetime(2025, 5, 1),
                "feedlabel": "Community Announcements",
                "announcement_type": "patch",
                "extracted_sales_milestone": None,
                "extracted_milestone_kind": None,
            }
        )

    db.sync_catalog_snapshot(games, tags, anns, scope="minimal_test", clear_previous_ranks=True)
    estimator = HybridSalesEstimator()
    estimates = estimator.estimate_catalog(
        db.fetch_games_df(), db.fetch_announcements_df(), use_curated_anchors=False
    )
    db.upsert_sales_estimates(estimates)
    db.upsert_calibration_metrics(dict(estimator.calibration_metrics))


def test_apptest_standalone_view_modules_smoke(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "standalone_demo.duckdb"
    _seed_demo_catalog(SteamPulseDB(db_path=db_path))
    _activate_db(monkeypatch, db_path)

    for spec in PAGE_SPECS:
        view_file = str((VIEWS_DIR.parent / spec.script_path).resolve())
        at = AppTest.from_file(view_file).run(timeout=30)
        assert not at.exception, f"Standalone view {spec.script_path} raised: {at.exception}"
        assert len(at.get("plotly_chart")) >= 1 or len(at.markdown) >= 1


def test_apptest_overview_single_sync_vs_multisync_ccu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Single-sync baseline (max_snaps == 1 -> build_ccu_baseline_chart branch)
    single_db = tmp_path / "single_sync.duckdb"
    _seed_minimal_catalog(SteamPulseDB(db_path=single_db))
    _activate_db(monkeypatch, single_db)

    at_single = AppTest.from_file(str(VIEWS_DIR / "overview.py")).run(timeout=30)
    assert not at_single.exception
    assert len(at_single.get("plotly_chart")) >= 2
    assert any("1 Sync Baseline" in m.value for m in at_single.markdown)
    assert any("Top 15 Revenue Leaders" in m.value for m in at_single.markdown)

    # Multi-sync populated DB (max_snaps >= 2 -> build_ccu_history_chart branch)
    multi_db = tmp_path / "multi_sync.duckdb"
    _seed_demo_catalog(SteamPulseDB(db_path=multi_db))
    _activate_db(monkeypatch, multi_db)

    at_multi = AppTest.from_file(str(VIEWS_DIR / "overview.py")).run(timeout=30)
    assert not at_multi.exception
    assert len(at_multi.get("plotly_chart")) >= 3
    assert any("Syncs • 7d / 30d" in m.value for m in at_multi.markdown)


def test_apptest_milestones_active_cv_and_fallback_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pop_db = tmp_path / "milestones_cv.duckdb"
    _seed_demo_catalog(SteamPulseDB(db_path=pop_db))
    _activate_db(monkeypatch, pop_db)

    at_cv = AppTest.from_file(str(VIEWS_DIR / "milestones.py")).run(timeout=30)
    assert not at_cv.exception
    assert any("CV Out-of-Fold MAPE" in m.value for m in at_cv.markdown)
    assert any("CV Out-of-Fold RMSLE" in m.value for m in at_cv.markdown)
    assert len(at_cv.get("plotly_chart")) == 1

    # Fallback mode with zero verified sales milestones
    fallback_db = tmp_path / "milestones_fallback.duckdb"
    _seed_minimal_catalog(SteamPulseDB(db_path=fallback_db), with_null_milestone_post=True)
    _activate_db(monkeypatch, fallback_db)

    at_fb = AppTest.from_file(str(VIEWS_DIR / "milestones.py")).run(timeout=30)
    assert not at_fb.exception
    assert any("Dynamic Boxleiter" in m.value for m in at_fb.markdown)
    assert len(at_fb.get("plotly_chart")) == 0


def test_apptest_catalog_filters_modes_and_single_game_inspector(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "catalog_demo.duckdb"
    _seed_demo_catalog(SteamPulseDB(db_path=db_path))
    _activate_db(monkeypatch, db_path)

    at = AppTest.from_file(str(VIEWS_DIR / "catalog.py")).run(timeout=30)
    assert not at.exception
    assert any(m.label == "Owners / Review Mult." and m.value.endswith("x") for m in at.metric)
    assert len(at.get("plotly_chart")) == 1

    # Select ELDEN RING in Single-Game Inspector to verify announcements dataframe + CCU chart
    inspector_select = next(
        sb for sb in at.selectbox if "Select Title to Inspect" in sb.label
    )
    elden_opt = next(opt for opt in inspector_select.options if "ELDEN RING" in opt)
    at = inspector_select.set_value(elden_opt).run(timeout=30)
    assert not at.exception
    assert len(at.dataframe) >= 1  # Inspector official announcements grid
    assert any(m.label == "Owners / Review Mult." and m.value.endswith("x") for m in at.metric)

    # Search filter matching Elden Ring + Shadow of the Erdtree
    search_box = next(ti for ti in at.text_input if "Search Title" in ti.label)
    at = search_box.set_value("Elden").run(timeout=30)
    assert not at.exception
    assert next(m for m in at.metric if m.label == "Matching Titles").value == "2"

    # Non-matching query in both SaaS Table and Raw Grid modes
    search_box = next(ti for ti in at.text_input if "Search Title" in ti.label)
    at = search_box.set_value("zzz_nonexistent_steam_title").run(timeout=30)
    assert not at.exception
    assert next(m for m in at.metric if m.label == "Matching Titles").value == "0"
    view_select = next(sb for sb in at.selectbox if sb.label.endswith("View Mode"))
    at = view_select.set_value("Raw Grid").run(timeout=30)
    assert not at.exception
    assert len(at.dataframe) >= 1

    # Clear search, test Paid Only & Free-to-Play filters, and sort by Live CCU
    search_box = next(ti for ti in at.text_input if "Search Title" in ti.label)
    at = search_box.set_value("").run(timeout=30)
    model_select = next(sb for sb in at.selectbox if "Business Model" in sb.label)
    at = model_select.set_value("Paid Only").run(timeout=30)
    assert not at.exception
    assert int(next(m for m in at.metric if m.label == "Matching Titles").value) >= 10

    model_select = next(sb for sb in at.selectbox if "Business Model" in sb.label)
    at = model_select.set_value("Free-to-Play").run(timeout=30)
    assert not at.exception
    assert next(m for m in at.metric if m.label == "Median Paid Price").value == "Free"

    sort_select = next(sb for sb in at.selectbox if "Sort By" in sb.label)
    at = sort_select.set_value("Live CCU").run(timeout=30)
    assert not at.exception


def test_apptest_radar_interactions_and_empty_threshold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pop_db = tmp_path / "radar_demo.duckdb"
    _seed_demo_catalog(SteamPulseDB(db_path=pop_db))
    _activate_db(monkeypatch, pop_db)

    at = AppTest.from_file(str(VIEWS_DIR / "radar.py")).run(timeout=30)
    assert not at.exception
    assert len(at.get("plotly_chart")) >= 3
    assert len(at.dataframe) >= 1

    # Change Yearly Cohort Metric & Subgenres multiselect
    yr_metric = next(sb for sb in at.selectbox if sb.label == "Yearly Cohort Metric")
    at = yr_metric.set_value("Hit Rate (>100K %)").run(timeout=30)
    assert not at.exception

    yr_tags = next(ms for ms in at.multiselect if "Release Years" in ms.label)
    if len(yr_tags.options) >= 2:
        at = yr_tags.set_value(yr_tags.options[:2]).run(timeout=30)
        assert not at.exception

    # Toggle off subgenres-only filter and adjust minimum titles slider
    at = at.toggle[0].set_value(False).run(timeout=30)
    assert not at.exception
    min_slider = next(sl for sl in at.slider if "Minimum Titles" in sl.label)
    at = min_slider.set_value(5).run(timeout=30)
    assert not at.exception

    # Sparse catalog with high minimum threshold triggers empty-subgenre info state
    sparse_db = tmp_path / "radar_sparse.duckdb"
    _seed_minimal_catalog(SteamPulseDB(db_path=sparse_db))
    _activate_db(monkeypatch, sparse_db)

    at_sparse = AppTest.from_file(str(VIEWS_DIR / "radar.py")).run(timeout=30)
    assert not at_sparse.exception
    sparse_slider = next(sl for sl in at_sparse.slider if "Minimum Titles" in sl.label)
    at_sparse = sparse_slider.set_value(10).run(timeout=30)
    assert not at_sparse.exception
    assert any("Not enough subgenres match" in i.value for i in at_sparse.info)


def test_apptest_simulator_parameters_cohorts_and_empty_tags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pop_db = tmp_path / "sim_demo.duckdb"
    _seed_demo_catalog(SteamPulseDB(db_path=pop_db))
    _activate_db(monkeypatch, pop_db)

    at = AppTest.from_file(str(VIEWS_DIR / "simulator.py")).run(timeout=30)
    assert not at.exception
    assert len(at.get("plotly_chart")) == 1
    assert len(at.dataframe) >= 1
    assert any("Closest Comparable Steam Releases" in m.value for m in at.markdown)

    # Adjust launch price, target score, and update cadence
    price_input = next(ni for ni in at.number_input if "Launch Price" in ni.label)
    at = price_input.set_value(19.99).run(timeout=30)
    score_slider = next(sl for sl in at.slider if "Target Review Score" in sl.label)
    at = score_slider.set_value(92).run(timeout=30)
    upd_slider = next(sl for sl in at.slider if "Major Updates" in sl.label)
    at = upd_slider.set_value(10).run(timeout=30)
    assert not at.exception

    # Clear tags -> renders friendly info state
    tags_ms = next(ms for ms in at.multiselect if "Core Subgenre" in ms.label)
    at = tags_ms.set_value([]).run(timeout=30)
    assert not at.exception
    assert any("Select at least one subgenre or mechanic tag" in i.value for i in at.info)

    # Sparse catalog with non-default tags & broad sample tests fallback tags and low-synergy info
    broad_db = tmp_path / "sim_broad.duckdb"
    _seed_minimal_catalog(SteamPulseDB(db_path=broad_db), include_broad=True)
    _activate_db(monkeypatch, broad_db)

    at_broad = AppTest.from_file(str(VIEWS_DIR / "simulator.py")).run(timeout=30)
    assert not at_broad.exception
    assert any("Add broader genre tags to discover mechanic synergies" in i.value for i in at_broad.info)
    cohort_sb = next(sb for sb in at_broad.selectbox if sb.label == "Comparison Cohort")
    at_broad = cohort_sb.set_value("Broad Long-Tail Sample").run(timeout=30)
    assert not at_broad.exception
    assert any("Broad Steam Sample" in m.value for m in at_broad.markdown)


def test_apptest_sidebar_sync_and_custom_appid_actions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "sidebar_actions.duckdb"
    _activate_db(monkeypatch, db_path)

    class _FakePipeline:
        def __init__(self, db: SteamPulseDB) -> None:
            self.db = db

        async def collect_top_sellers(
            self,
            limit: int = 100,
            sample_broad: int = 0,
            progress_callback: Any = None,
        ) -> dict[str, int]:
            if progress_callback is not None:
                progress_callback(1, 1, "Demo Sync Title")
            _seed_demo_catalog(self.db)
            return {
                "games_collected": 12,
                "announcements_analyzed": 10,
                "limit_requested": limit,
                "sample_broad_requested": sample_broad,
            }

        async def collect_single_app(self, app_id: int) -> dict[str, Any] | None:
            if app_id == 999999:
                return None
            return {"app_id": app_id, "name": "ELDEN RING"}

    with patch("steampulse.collectors.pipeline.CollectionPipeline", _FakePipeline):
        at = AppTest.from_file(APP_FILE).run(timeout=30)
        assert not at.exception
        assert any("Database is empty" in w.value for w in at.warning)

        # 1. Trigger live sync from sidebar button -> seeds DB, clears cache, reruns populated
        sync_btn = next(b for b in at.sidebar.button if "Sync Steam Telemetry" in b.label)
        at = sync_btn.click().run(timeout=30)
        assert not at.exception
        assert not at.warning
        assert any("Executive Overview" in m.value for m in at.markdown)
        assert len(at.sidebar.get("download_button")) == 1

        # 2. Fetch missing AppID -> shows error message without crashing
        appid_input = next(ni for ni in at.sidebar.number_input if "AppID" in ni.label)
        at = appid_input.set_value(999999).run(timeout=30)
        fetch_btn = next(b for b in at.sidebar.button if "Fetch & Calibrate AppID" in b.label)
        at = fetch_btn.click().run(timeout=30)
        assert not at.exception
        assert any("AppID not found." in e.value for e in at.sidebar.error)

        # 3. Fetch valid AppID -> triggers cache invalidation and clean rerun
        appid_input = next(ni for ni in at.sidebar.number_input if "AppID" in ni.label)
        at = appid_input.set_value(1245620).run(timeout=30)
        fetch_btn = next(b for b in at.sidebar.button if "Fetch & Calibrate AppID" in b.label)
        at = fetch_btn.click().run(timeout=30)
        assert not at.exception
        assert any("Executive Overview" in m.value for m in at.markdown)
