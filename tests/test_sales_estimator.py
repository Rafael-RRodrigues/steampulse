"""Unit and statistical validation tests for HybridSalesEstimator residual CV calibration."""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from unittest.mock import patch

import polars as pl
import pytest

from steampulse.analytics.sales_estimator import (
    MIN_CALIBRATION_ANCHORS,
    HybridSalesEstimator,
)
from steampulse.config import (
    BENCHMARK_MILESTONE_APP_IDS,
    BENCHMARK_MILESTONES,
)
from steampulse.dashboard.components import render_calibration_metrics_row
from steampulse.storage.db import SteamPulseDB


def _make_game_row(
    app_id: int,
    *,
    reviews: int = 20_000,
    price: float = 24.99,
    year: int = 2024,
    ccu: int = 1_500,
    playtime: int = 900,
    score: float = 88.0,
) -> dict[str, object]:
    pos = round(reviews * (score / 100.0))
    return {
        "app_id": app_id,
        "name": f"Title {app_id}",
        "top_seller_rank": app_id,
        "developer": "Studio",
        "publisher": "Publisher",
        "release_date": f"May 10, {year}",
        "release_year": year,
        "price_usd": price,
        "discount_pct": 0,
        "is_free": price <= 0.0,
        "is_dlc": False,
        "positive_reviews": pos,
        "negative_reviews": max(0, reviews - pos),
        "total_reviews": reviews,
        "review_score_pct": score,
        "current_ccu": ccu,
        "peak_ccu": ccu * 2,
        "average_playtime_forever": playtime * 2,
        "median_playtime_forever": playtime,
        "platforms": "Windows",
        "genres": "Action, RPG",
    }


def test_benchmark_dataset_schema_and_multi_tier_coverage() -> None:
    assert len(BENCHMARK_MILESTONES) >= 30
    app_ids = [int(item["app_id"]) for item in BENCHMARK_MILESTONES]
    assert len(app_ids) == len(set(app_ids))
    assert app_ids == BENCHMARK_MILESTONE_APP_IDS

    tiers = {str(item["price_tier"]) for item in BENCHMARK_MILESTONES}
    assert {"indie", "mid", "aa", "aaa", "f2p"}.issubset(tiers)

    for item in BENCHMARK_MILESTONES:
        assert int(item["confirmed_owners"]) >= 50_000
        assert item["milestone_kind"] in ("copies_sold", "players_reached")
        parsed_date = date.fromisoformat(str(item["milestone_date"]))
        assert parsed_date.year >= 2020
        assert str(item["source"]).strip()


def test_fallback_to_dynamic_boxleiter_below_anchor_threshold() -> None:
    estimator = HybridSalesEstimator()
    games = [_make_game_row(100 + i, reviews=10_000 + i * 1_000) for i in range(15)]
    anns = [
        {
            "gid": f"g_{i}",
            "app_id": 100 + i,
            "title": "Celebrating 500,000 copies sold!",
            "contents": "We officially surpassed 500,000 copies sold worldwide.",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 500_000,
            "extracted_milestone_kind": "copies_sold",
        }
        for i in range(MIN_CALIBRATION_ANCHORS - 1)
    ]

    estimates = estimator.estimate_catalog(
        pl.DataFrame(games), pl.DataFrame(anns), reference_year=2026, use_curated_anchors=False
    )
    metrics = estimator.calibration_metrics
    assert estimator._is_fitted is False
    assert metrics["status"] == "fallback_dynamic_boxleiter"
    assert metrics["n_anchors"] == MIN_CALIBRATION_ANCHORS - 1
    assert metrics["cv_folds"] == 0
    assert metrics["cv_mae"] is None
    assert metrics["cv_mape_pct"] is None
    assert metrics["cv_rmsle"] is None
    assert metrics["baseline_mape_pct"] is not None
    assert metrics["baseline_rmsle"] is not None

    by_id = {e["app_id"]: e for e in estimates}
    assert by_id[112]["estimation_method"] == "dynamic_boxleiter"
    assert by_id[100]["estimation_method"] == "milestone_calibrated_ml"


def test_residual_calibration_zero_target_circularity_and_leakage(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    base_est = HybridSalesEstimator()

    anchor_games: list[dict[str, object]] = []
    anchor_anns: list[dict[str, object]] = []
    for i in range(12):
        reviews = 8_000 + i * 3_500
        price = 14.99 + (i % 4) * 10.0
        ccu = 500 + i * 350
        playtime = 600 + i * 180
        g = _make_game_row(
            2000 + i,
            reviews=reviews,
            price=price,
            year=2022 + (i % 4),
            ccu=ccu,
            playtime=playtime,
            score=84.0 + (i % 6),
        )
        mult = base_est.compute_dynamic_multiplier(
            release_year=int(g["release_year"]),  # type: ignore[arg-type]
            total_reviews=reviews,
            current_ccu=ccu,
            peak_ccu=ccu * 2,
            median_playtime_mins=playtime,
            price_usd=price,
            review_score_pct=float(g["review_score_pct"]),  # type: ignore[arg-type]
            dev_activity_score=23.3,
        )
        heur = max(round(reviews * mult), round(ccu * 3.5))
        # Systematic under-estimation by baseline Boxleiter (1.5x–1.9x real copies)
        true_factor = 1.55 + 0.03 * i
        confirmed = round(heur * true_factor)
        anchor_games.append(g)
        anchor_anns.append(
            {
                "gid": f"ms_{i}",
                "app_id": 2000 + i,
                "title": f"Celebrating {confirmed:,} copies sold!",
                "contents": f"Thank you for {confirmed:,} copies sold!",
                "announcement_type": "milestone",
                "extracted_sales_milestone": confirmed,
                "extracted_milestone_kind": "copies_sold",
            }
        )

    unverified_games = [
        _make_game_row(3000 + j, reviews=5_000 + j * 2_000, price=19.99 + j)
        for j in range(20)
    ]

    est_anchors_only = HybridSalesEstimator()
    res_only = est_anchors_only.estimate_catalog(
        pl.DataFrame(anchor_games),
        pl.DataFrame(anchor_anns),
        reference_year=2026,
        use_curated_anchors=False,
    )

    est_mixed = HybridSalesEstimator()
    res_mixed = est_mixed.estimate_catalog(
        pl.DataFrame(anchor_games + unverified_games),
        pl.DataFrame(anchor_anns),
        reference_year=2026,
        use_curated_anchors=False,
    )

    # Zero leakage: unverified games must NOT alter calibration metrics or anchor estimates
    assert est_mixed.calibration_metrics == est_anchors_only.calibration_metrics
    mixed_by_id = {e["app_id"]: e for e in res_mixed}
    for row in res_only:
        assert mixed_by_id[row["app_id"]]["estimated_owners_p50"] == row["estimated_owners_p50"]

    cal = est_mixed.calibration_metrics
    assert est_mixed._is_fitted is True
    assert cal["status"] == "calibrated_residual_cv"
    assert cal["n_anchors"] == 12
    assert cal["cv_folds"] == 5
    assert cal["cv_mae"] is not None and cal["cv_mae"] > 0
    assert cal["cv_mape_pct"] is not None and cal["baseline_mape_pct"] is not None
    assert cal["cv_rmsle"] is not None and cal["baseline_rmsle"] is not None
    assert cal["cv_mape_pct"] < cal["baseline_mape_pct"]
    assert cal["cv_rmsle"] < cal["baseline_rmsle"]
    assert mixed_by_id[3005]["estimation_method"] == "hybrid_residual_ml"
    assert "cv_rmsle=" in caplog.text

    # Unverified residual predictions must strictly exceed uncalibrated heuristic (positive bias learned)
    # while remaining bounded within [0.40x, 2.50x]
    u_game = unverified_games[5]
    u_mult = base_est.compute_dynamic_multiplier(
        release_year=int(u_game["release_year"]),  # type: ignore[arg-type]
        total_reviews=int(u_game["total_reviews"]),  # type: ignore[arg-type]
        current_ccu=int(u_game["current_ccu"]),  # type: ignore[arg-type]
        peak_ccu=int(u_game["peak_ccu"]),  # type: ignore[arg-type]
        median_playtime_mins=int(u_game["median_playtime_forever"]),  # type: ignore[arg-type]
        price_usd=float(u_game["price_usd"]),  # type: ignore[arg-type]
        review_score_pct=float(u_game["review_score_pct"]),  # type: ignore[arg-type]
        dev_activity_score=15.0,
    )
    u_heur = max(round(int(u_game["total_reviews"]) * u_mult), round(int(u_game["current_ccu"]) * 3.5))  # type: ignore[arg-type]
    pred_p50 = mixed_by_id[3005]["estimated_owners_p50"]
    assert 1.15 * u_heur <= pred_p50 <= 2.51 * u_heur


def test_incoherent_milestone_outliers_are_excluded_safely() -> None:
    games = [_make_game_row(400 + i, reviews=15_000) for i in range(13)]
    anns = [
        {
            "gid": f"c_{i}",
            "app_id": 400 + i,
            "title": "Celebrating 500,000 copies sold!",
            "contents": "500,000 copies sold!",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 500_000,
            "extracted_milestone_kind": "copies_sold",
        }
        for i in range(11)
    ]
    # Add two extreme cross-platform/giveaway outliers (outside [0.15x, 12.0x])
    anns.append(
        {
            "gid": "outlier_low",
            "app_id": 411,
            "title": "60,000 copies sold",
            "contents": "Sold 60,000 copies!",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 60_000,
            "extracted_milestone_kind": "copies_sold",
        }
    )
    anns.append(
        {
            "gid": "outlier_high",
            "app_id": 412,
            "title": "50 million players worldwide!",
            "contents": "50 million players across mobile and console!",
            "announcement_type": "milestone",
            "extracted_sales_milestone": 50_000_000,
            "extracted_milestone_kind": "players_reached",
        }
    )

    estimator = HybridSalesEstimator()
    estimator.estimate_catalog(
        pl.DataFrame(games), pl.DataFrame(anns), reference_year=2026, use_curated_anchors=False
    )
    assert estimator.calibration_metrics["n_anchors"] == 11
    assert estimator.calibration_metrics["excluded_outliers"] == 2
    assert estimator._is_fitted is True


def test_curated_anchor_fallback_and_db_persistence(tmp_path: Path) -> None:
    db = SteamPulseDB(db_path=tmp_path / "cal_metrics.duckdb")
    balatro = _make_game_row(2379780, reviews=138_200, price=14.99, year=2024, ccu=19_400)

    est_no_curated = HybridSalesEstimator().estimate_catalog(
        pl.DataFrame([balatro]), pl.DataFrame(), reference_year=2026, use_curated_anchors=False
    )
    assert est_no_curated[0]["confirmed_milestone_owners"] is None

    est_obj = HybridSalesEstimator()
    est_with_curated = est_obj.estimate_catalog(
        pl.DataFrame([balatro]), pl.DataFrame(), reference_year=2026, use_curated_anchors=True
    )
    assert est_with_curated[0]["confirmed_milestone_owners"] == 5_000_000
    assert "Curated Benchmark" in str(est_with_curated[0]["milestone_headline"])

    sample_metrics = {
        "status": "calibrated_residual_cv",
        "model_name": "Ridge(alpha=10) Log-Residual",
        "n_anchors": 14,
        "min_anchors_required": 10,
        "cv_folds": 5,
        "cv_mae": 420_000.0,
        "cv_mape_pct": 18.5,
        "cv_rmsle": 0.214,
        "baseline_mae": 690_000.0,
        "baseline_mape_pct": 29.2,
        "baseline_rmsle": 0.341,
        "excluded_outliers": 1,
    }
    db.upsert_calibration_metrics(sample_metrics)
    loaded = db.fetch_latest_calibration_metrics()
    assert loaded is not None
    assert loaded["status"] == "calibrated_residual_cv"
    assert loaded["n_anchors"] == 14
    assert loaded["cv_mape_pct"] == pytest.approx(18.5)
    assert loaded["cv_rmsle"] == pytest.approx(0.214)

    db.reset_catalog()
    assert db.fetch_latest_calibration_metrics() is None


def test_render_calibration_metrics_row_component() -> None:
    rendered: list[str] = []
    with patch(
        "steampulse.dashboard.components.st.markdown",
        side_effect=lambda h, **_: rendered.append(h),
    ):
        render_calibration_metrics_row(
            {
                "status": "calibrated_residual_cv",
                "n_anchors": 14,
                "min_anchors_required": 10,
                "cv_folds": 5,
                "cv_mae": 410_000.0,
                "cv_mape_pct": 17.4,
                "cv_rmsle": 0.198,
                "baseline_mape_pct": 26.8,
                "baseline_rmsle": 0.312,
                "excluded_outliers": 0,
            }
        )
        render_calibration_metrics_row(None)

    assert "5-Fold CV Ridge" in rendered[0]
    assert "17.4%" in rendered[0]
    assert "0.198" in rendered[0]
    assert "Dynamic Boxleiter" in rendered[1]
