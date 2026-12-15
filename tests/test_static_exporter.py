"""Tests for the static GitHub Pages dashboard exporter and export-site CLI command."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from steampulse.analytics.sales_estimator import HybridSalesEstimator
from steampulse.cli import app
from steampulse.dashboard.static_exporter import export_static_site
from steampulse.storage.db import SteamPulseDB


def test_export_static_site_demo_fallback(tmp_path: Path) -> None:
    db_file = tmp_path / "empty.duckdb"
    out_dir = tmp_path / "site"

    with pytest.raises(ValueError, match="Database is empty"):
        export_static_site(db_path=db_file, output_dir=out_dir, allow_demo_fallback=False)

    index_path = export_static_site(db_path=db_file, output_dir=out_dir, allow_demo_fallback=True)
    assert index_path == out_dir / "index.html"
    assert index_path.exists()
    assert (out_dir / ".nojekyll").exists()

    json_path = out_dir / "data" / "dashboard_data.json"
    assert json_path.exists()

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["is_demo_snapshot"] is True
    assert len(payload["games"]) >= 10
    assert len(payload["announcements"]) >= 5
    assert "economic_constants" in payload
    assert payload["calibration_metrics"]["status"] == "calibrated_residual_cv"
    assert payload["calibration_metrics"]["cv_mape_pct"] is not None
    assert payload["calibration_metrics"]["cv_rmsle"] is not None
    assert "cohort_summary" in payload
    assert len(payload["ccu_snapshots"]) >= 20
    assert len(payload["ccu_velocity"]) >= 10
    assert payload["ccu_velocity"][0]["momentum_7d_pct"] is not None
    assert payload["ccu_velocity"][0]["momentum_30d_pct"] is not None
    assert len(payload["yearly_trends"]) >= 5
    assert "yearly_momentum_subgenres" in payload
    assert "yearly_momentum_all" in payload

    html_content = index_path.read_text(encoding="utf-8")
    assert "window.__STEAMPULSE_DATA__" in html_content
    assert "milestones-cv-metrics" in html_content
    assert "sim-cohort" in html_content
    assert "sim-cohort-banner" in html_content
    for el_id in (
        "overview-ccu-velocity",
        "chart-ccu-history",
        "inspector-ccu",
        "radar-yearly-momentum",
        "chart-yearly-trends",
    ):
        assert el_id in html_content
    for page_id in ("page-overview", "page-milestones", "page-catalog", "page-radar", "page-simulator"):
        assert page_id in html_content


def test_export_static_site_from_populated_db(tmp_path: Path) -> None:
    db_file = tmp_path / "live.duckdb"
    db = SteamPulseDB(db_path=db_file)
    games = [
        {
            "app_id": i,
            "name": f"Live Title {i}",
            "top_seller_rank": i,
            "release_year": 2025,
            "price_usd": 24.99,
            "positive_reviews": 9000 * i,
            "negative_reviews": 1000 * i,
            "total_reviews": 10000 * i,
            "current_ccu": 2000 * i,
            "median_playtime_forever": 900,
            "data_source": "steam_top_sellers",
        }
        for i in range(1, 5)
    ]
    tags = [
        {"app_id": i, "tag": tag, "votes": 200, "tag_share": 0.5}
        for i in range(1, 5)
        for tag in ("Roguelike", "Deckbuilding")
    ]
    db.sync_catalog_snapshot(games, tags, [], scope="top_sellers:4")
    estimates = HybridSalesEstimator().estimate_catalog(db.fetch_games_df(), db.fetch_announcements_df())
    db.upsert_sales_estimates(estimates)

    out_dir = tmp_path / "live_site"
    export_static_site(db_path=db_file, output_dir=out_dir, allow_demo_fallback=False)

    payload = json.loads((out_dir / "data" / "dashboard_data.json").read_text(encoding="utf-8"))
    assert payload["is_demo_snapshot"] is False
    assert len(payload["games"]) == 4
    assert payload["games"][0]["name"] == "Live Title 1"


def test_cli_export_site_command(tmp_path: Path) -> None:
    runner = CliRunner()
    out_dir = tmp_path / "cli_site"
    db_file = tmp_path / "cli.duckdb"
    result = runner.invoke(app, ["export-site", "--out", str(out_dir), "--db", str(db_file)])
    assert result.exit_code == 0, result.output
    assert (out_dir / "index.html").exists()
    assert (out_dir / "data" / "dashboard_data.json").exists()
