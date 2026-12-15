"""Hybrid Sales & Revenue Estimation Engine (Dynamic Boxleiter + Cross-Validated Residual Calibration)."""

from __future__ import annotations

import logging
import math
from typing import Any, TypedDict

import numpy as np
import polars as pl
from sklearn.linear_model import Ridge
from sklearn.model_selection import KFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from steampulse.analytics.milestone_extractor import summarize_dev_activity
from steampulse.config import (
    AVERAGE_DISCOUNT_REALIZATION,
    BENCHMARK_MILESTONE_BY_APP_ID,
    BOXLEITER_YEAR_MULTIPLIERS,
    REFUND_AND_VAT_FACTOR,
    REGIONAL_PRICING_FACTOR,
    STEAM_PLATFORM_CUT,
    STEAM_TIER2_CUT,
    STEAM_TIER2_THRESHOLD_USD,
    STEAM_TIER3_CUT,
    STEAM_TIER3_THRESHOLD_USD,
    current_year,
)

logger = logging.getLogger(__name__)

MIN_CALIBRATION_ANCHORS = 10
MIN_MILESTONE_OWNERS = 50_000
MAX_RESIDUAL_LOG = math.log(2.5)  # Bound residual multiplier within [0.40x, 2.50x]
COHERENCE_MIN_RATIO = 0.15
COHERENCE_MAX_RATIO = 12.0
RIDGE_ALPHA = 10.0


class CalibrationMetrics(TypedDict, total=False):
    """Cross-validation diagnostic metrics for HybridSalesEstimator."""

    status: str
    model_name: str
    n_anchors: int
    min_anchors_required: int
    cv_folds: int
    cv_mae: float | None
    cv_mape_pct: float | None
    cv_rmsle: float | None
    baseline_mae: float | None
    baseline_mape_pct: float | None
    baseline_rmsle: float | None
    excluded_outliers: int


def _compute_regression_metrics(
    y_true: np.ndarray, y_pred: np.ndarray
) -> tuple[float, float, float]:
    """Compute MAE, MAPE (%), and RMSLE on positive owner counts."""
    y_true_f = np.maximum(y_true.astype(float), 1.0)
    y_pred_f = np.maximum(y_pred.astype(float), 1.0)
    abs_err = np.abs(y_pred_f - y_true_f)
    mae = float(np.mean(abs_err))
    mape_pct = float(np.mean(abs_err / y_true_f) * 100.0)
    rmsle = float(np.sqrt(np.mean((np.log1p(y_pred_f) - np.log1p(y_true_f)) ** 2)))
    return round(mae, 1), round(mape_pct, 2), round(rmsle, 4)


class HybridSalesEstimator:
    """
    Estimates copies sold / owners (P10, P50, P90) and Gross/Net Revenue (USD) by combining:
    1. Verified global user review volume (appreviewhistogram + SteamSpy) calibrated by release year;
    2. Active concurrent players (live CCU and peak CCU) + Median Playtime retention;
    3. Official celebratory sales/player milestones extracted via NLP or curated benchmarks;
    4. K-fold cross-validated regularized Ridge log-residual calibration trained exclusively
       on verified ground-truth milestone anchors (falling back to Dynamic Boxleiter when < 10 anchors).
    """

    def __init__(self) -> None:
        self._ml_model: Pipeline | None = None
        self._is_fitted: bool = False
        self.calibration_metrics: CalibrationMetrics = {
            "status": "fallback_dynamic_boxleiter",
            "model_name": "Dynamic Boxleiter",
            "n_anchors": 0,
            "min_anchors_required": MIN_CALIBRATION_ANCHORS,
            "cv_folds": 0,
            "cv_mae": None,
            "cv_mape_pct": None,
            "cv_rmsle": None,
            "baseline_mae": None,
            "baseline_mape_pct": None,
            "baseline_rmsle": None,
            "excluded_outliers": 0,
        }

    @staticmethod
    def base_year_multiplier(release_year: int) -> float:
        """Return the baseline Boxleiter sales-per-review multiplier for a release year."""
        min_year = min(BOXLEITER_YEAR_MULTIPLIERS)
        max_year = max(BOXLEITER_YEAR_MULTIPLIERS)
        if release_year <= min_year:
            return BOXLEITER_YEAR_MULTIPLIERS[min_year]
        if release_year >= max_year:
            return BOXLEITER_YEAR_MULTIPLIERS[max_year]
        return BOXLEITER_YEAR_MULTIPLIERS.get(release_year, 30.0)

    def compute_dynamic_multiplier(
        self,
        release_year: int,
        total_reviews: int,
        current_ccu: int,
        peak_ccu: int,
        median_playtime_mins: int,
        price_usd: float,
        review_score_pct: float,
        dev_activity_score: float,
        is_free: bool = False,
        is_dlc: bool = False,
    ) -> float:
        """
        Compute the effective Owners-per-Review multiplier adjusted by engagement signals:
        - CCU / Reviews ratio (active player momentum & recent unreviewed purchases)
        - Median playtime (high-retention replayable games vs. short narrative titles)
        - Price bracket & DLC status (expansions have ~1.8x fewer reviews per buyer than base games)
        - Developer update activity (long-tail conversion across seasonal sales)
        """
        base = self.base_year_multiplier(release_year)
        if is_dlc:
            base *= 1.85  # Expansions/DLCs receive ~55% fewer reviews per purchase than standalone games

        reviews_safe = max(total_reviews, 1)

        effective_ccu = max(current_ccu, int(peak_ccu * 0.45))
        ccu_to_reviews = effective_ccu / reviews_safe
        ccu_factor = 1.0 + np.clip(math.log1p(ccu_to_reviews * 35.0) * 0.11 - 0.06, -0.10, 0.25)

        playtime_hours = max(median_playtime_mins, 30) / 60.0
        playtime_factor = 1.0 + np.clip(math.log10(playtime_hours / 6.0) * 0.08, -0.08, 0.15)

        if is_free or price_usd <= 0.0:
            price_factor = 1.35
        elif price_usd < 6.0:
            price_factor = 1.14
        elif price_usd < 15.0:
            price_factor = 1.04
        elif price_usd <= 35.0:
            price_factor = 1.00
        else:
            price_factor = 0.94

        if review_score_pct < 55.0 or review_score_pct > 96.0:
            sentiment_factor = 0.91
        else:
            sentiment_factor = 1.00

        dev_factor = 1.0 + np.clip((dev_activity_score - 40.0) / 500.0, -0.04, 0.10)

        multiplier = base * ccu_factor * playtime_factor * price_factor * sentiment_factor * dev_factor
        return float(round(np.clip(multiplier, 18.0, 75.0), 2))

    @staticmethod
    def _extract_feature_vector(
        row: dict[str, Any], reference_year: int | None = None
    ) -> list[float]:
        """Extract log-scaled numerical feature vector for supervised residual calibration."""
        ref_year = reference_year or current_year()
        reviews = max(int(row.get("total_reviews") or 0), 1)
        curr_ccu = max(int(row.get("current_ccu") or 0), 0)
        peak_ccu = max(int(row.get("peak_ccu") or curr_ccu), 0)
        med_play = max(int(row.get("median_playtime_forever") or 0), 10)
        price = float(row.get("price_usd") or 0.0)
        score = float(row.get("review_score_pct") or 80.0)
        year = int(row.get("release_year") or ref_year)
        dev_score = float(row.get("dev_activity_score") or 30.0)

        return [
            math.log1p(reviews),
            math.log1p(curr_ccu),
            math.log1p(peak_ccu),
            math.log1p(med_play),
            price,
            score,
            float(year),
            dev_score,
            min(curr_ccu / reviews, 5.0),
        ]

    def _resolve_heuristic_p50(
        self, row: dict[str, Any], reference_year: int
    ) -> float:
        """Read precomputed heuristic_owners_p50 or derive it from game telemetry."""
        precomputed = row.get("heuristic_owners_p50")
        if precomputed is not None and float(precomputed) > 0.0:
            return float(precomputed)
        mult = self.compute_dynamic_multiplier(
            release_year=int(row.get("release_year") or reference_year),
            total_reviews=int(row.get("total_reviews") or 0),
            current_ccu=int(row.get("current_ccu") or 0),
            peak_ccu=int(row.get("peak_ccu") or row.get("current_ccu") or 0),
            median_playtime_mins=int(row.get("median_playtime_forever") or 0),
            price_usd=float(row.get("price_usd") or 0.0),
            review_score_pct=float(row.get("review_score_pct") or 80.0),
            dev_activity_score=float(row.get("dev_activity_score") or 30.0),
            is_free=bool(row.get("is_free", False)),
            is_dlc=bool(row.get("is_dlc", False)),
        )
        reviews = max(int(row.get("total_reviews") or 0), 1)
        ccu_floor = round(int(row.get("current_ccu") or 0) * 3.5)
        return float(max(round(reviews * mult), ccu_floor, 1))

    @staticmethod
    def _build_residual_pipeline() -> Pipeline:
        """Build a standardized, L2-regularized log-residual calibration pipeline."""
        return Pipeline(
            [
                ("scaler", StandardScaler()),
                ("regressor", Ridge(alpha=RIDGE_ALPHA)),
            ]
        )

    def fit_calibration_model(
        self,
        games_with_signals: list[dict[str, Any]],
        reference_year: int | None = None,
    ) -> bool:
        """
        Train a regularized log-residual calibration model exclusively on verified
        ground-truth milestone anchors (log(confirmed_milestone / heuristic_p50)),
        evaluated via K-fold cross-validation without leakage.
        Falls back gracefully to pure Dynamic Boxleiter when < 10 anchors are available.
        """
        ref_year = reference_year or current_year()
        X_rows: list[list[float]] = []
        y_res_vals: list[float] = []
        y_true_vals: list[float] = []
        heur_vals: list[float] = []
        rev_vals: list[float] = []
        excluded_outliers = 0

        for g in games_with_signals:
            confirmed = g.get("confirmed_milestone_owners")
            if confirmed is None or int(confirmed) < MIN_MILESTONE_OWNERS:
                continue
            reviews = int(g.get("total_reviews") or 0)
            if reviews < 10:
                continue

            conf_val = float(confirmed)
            heuristic_p50 = max(self._resolve_heuristic_p50(g, ref_year), 1.0)
            ratio = conf_val / heuristic_p50
            if not (COHERENCE_MIN_RATIO <= ratio <= COHERENCE_MAX_RATIO):
                excluded_outliers += 1
                logger.debug(
                    "Excluded incoherent calibration anchor app_id=%s ratio=%.2f",
                    g.get("app_id"),
                    ratio,
                )
                continue

            X_rows.append(self._extract_feature_vector(g, reference_year=ref_year))
            y_res_vals.append(math.log(ratio))
            y_true_vals.append(conf_val)
            heur_vals.append(heuristic_p50)
            rev_vals.append(float(reviews))

        n_anchors = len(X_rows)
        base_mae: float | None = None
        base_mape: float | None = None
        base_rmsle: float | None = None
        if n_anchors > 0:
            y_true_arr = np.array(y_true_vals, dtype=float)
            heur_arr = np.array(heur_vals, dtype=float)
            base_mae, base_mape, base_rmsle = _compute_regression_metrics(
                y_true_arr, heur_arr
            )
        else:
            y_true_arr = np.empty(0, dtype=float)
            heur_arr = np.empty(0, dtype=float)

        if n_anchors < MIN_CALIBRATION_ANCHORS:
            self._ml_model = None
            self._is_fitted = False
            self.calibration_metrics = {
                "status": "fallback_dynamic_boxleiter",
                "model_name": "Dynamic Boxleiter",
                "n_anchors": n_anchors,
                "min_anchors_required": MIN_CALIBRATION_ANCHORS,
                "cv_folds": 0,
                "cv_mae": None,
                "cv_mape_pct": None,
                "cv_rmsle": None,
                "baseline_mae": base_mae,
                "baseline_mape_pct": base_mape,
                "baseline_rmsle": base_rmsle,
                "excluded_outliers": excluded_outliers,
            }
            logger.info(
                "Using Dynamic Boxleiter fallback (verified_anchors=%d < required=%d, excluded_outliers=%d)",
                n_anchors,
                MIN_CALIBRATION_ANCHORS,
                excluded_outliers,
            )
            return False

        X_arr = np.array(X_rows, dtype=float)
        y_res_arr = np.array(y_res_vals, dtype=float)
        rev_arr = np.array(rev_vals, dtype=float)

        n_splits = min(5, n_anchors)
        kf = KFold(n_splits=n_splits, shuffle=True, random_state=42)
        oof_preds = np.zeros(n_anchors, dtype=float)

        for train_idx, val_idx in kf.split(X_arr):
            fold_model = self._build_residual_pipeline()
            fold_model.fit(X_arr[train_idx], y_res_arr[train_idx])
            pred_log_res = np.clip(
                fold_model.predict(X_arr[val_idx]),
                -MAX_RESIDUAL_LOG,
                MAX_RESIDUAL_LOG,
            )
            oof_preds[val_idx] = np.maximum(
                np.round(heur_arr[val_idx] * np.exp(pred_log_res)),
                rev_arr[val_idx],
            )

        cv_mae, cv_mape, cv_rmsle = _compute_regression_metrics(y_true_arr, oof_preds)

        final_model = self._build_residual_pipeline()
        final_model.fit(X_arr, y_res_arr)
        self._ml_model = final_model
        self._is_fitted = True
        self.calibration_metrics = {
            "status": "calibrated_residual_cv",
            "model_name": f"Ridge(alpha={RIDGE_ALPHA:.0f}) Log-Residual",
            "n_anchors": n_anchors,
            "min_anchors_required": MIN_CALIBRATION_ANCHORS,
            "cv_folds": n_splits,
            "cv_mae": cv_mae,
            "cv_mape_pct": cv_mape,
            "cv_rmsle": cv_rmsle,
            "baseline_mae": base_mae,
            "baseline_mape_pct": base_mape,
            "baseline_rmsle": base_rmsle,
            "excluded_outliers": excluded_outliers,
        }
        logger.info(
            "Residual calibration trained n_anchors=%d folds=%d cv_mae=%.1f cv_mape=%.2f%% "
            "cv_rmsle=%.4f baseline_mape=%.2f%% baseline_rmsle=%.4f excluded_outliers=%d",
            n_anchors,
            n_splits,
            cv_mae,
            cv_mape,
            cv_rmsle,
            base_mape or 0.0,
            base_rmsle or 0.0,
            excluded_outliers,
        )
        return True

    @staticmethod
    def compute_revenues(
        estimated_owners: int,
        price_usd: float,
        discount_pct: int = 0,
        is_free: bool = False,
        release_year: int | None = None,
        reference_year: int | None = None,
    ) -> tuple[float, float]:
        """
        Compute Gross Revenue and Net Developer Revenue in USD, accounting for:
        - List price and historical discount realization
        - Regional purchasing-power-parity factor (PPP)
        - VAT/sales taxes and refund rate
        - Progressive marginal Steam platform cut (30% <=$10M, 25% $10M-$50M, 20% >$50M)
        """
        if is_free or price_usd <= 0.0:
            return 0.0, 0.0

        ref_year = reference_year or current_year()
        eff_release_year = release_year if release_year is not None else ref_year
        age_years = max(0, ref_year - eff_release_year)
        age_discount_factor = max(0.58, AVERAGE_DISCOUNT_REALIZATION - (age_years * 0.025))
        if discount_pct > 0:
            current_disc_factor = 1.0 - (discount_pct / 100.0) * 0.35
            realized_fraction = min(age_discount_factor, current_disc_factor)
        else:
            realized_fraction = age_discount_factor

        avg_realized_price = price_usd * realized_fraction * REGIONAL_PRICING_FACTOR
        gross_revenue = float(estimated_owners) * avg_realized_price

        after_vat_and_refunds = gross_revenue * REFUND_AND_VAT_FACTOR
        tier1_amount = min(after_vat_and_refunds, STEAM_TIER2_THRESHOLD_USD)
        tier2_amount = min(
            max(after_vat_and_refunds - STEAM_TIER2_THRESHOLD_USD, 0.0),
            STEAM_TIER3_THRESHOLD_USD - STEAM_TIER2_THRESHOLD_USD,
        )
        tier3_amount = max(after_vat_and_refunds - STEAM_TIER3_THRESHOLD_USD, 0.0)

        platform_fee = (
            tier1_amount * STEAM_PLATFORM_CUT
            + tier2_amount * STEAM_TIER2_CUT
            + tier3_amount * STEAM_TIER3_CUT
        )
        net_revenue = after_vat_and_refunds - platform_fee
        return round(gross_revenue, 2), round(net_revenue, 2)

    def estimate_catalog(
        self,
        games_df: pl.DataFrame,
        announcements_df: pl.DataFrame | None = None,
        reference_year: int | None = None,
        use_curated_anchors: bool = True,
    ) -> list[dict[str, Any]]:
        """Run the full sales and revenue estimation pipeline across the game catalog."""
        if games_df.is_empty():
            return []

        ref_year = reference_year or current_year()
        ann_by_app: dict[int, list[dict[str, Any]]] = {}
        if announcements_df is not None and not announcements_df.is_empty():
            for row in announcements_df.to_dicts():
                aid = int(row["app_id"])
                ann_by_app.setdefault(aid, []).append(row)

        prepared_games: list[dict[str, Any]] = []
        for g in games_df.to_dicts():
            aid = int(g["app_id"])
            if g.get("is_dlc") is not None:
                is_dlc = bool(g["is_dlc"])
            else:
                name_lower = str(g.get("name") or "").lower()
                is_dlc = "erdtree" in name_lower or "expansion" in name_lower or "dlc" in name_lower
            dev_summary = summarize_dev_activity(ann_by_app.get(aid, []))
            if dev_summary["confirmed_milestone_owners"] is None and use_curated_anchors:
                curated = BENCHMARK_MILESTONE_BY_APP_ID.get(aid)
                if curated is not None and int(g.get("total_reviews") or 0) >= 100:
                    dev_summary["confirmed_milestone_owners"] = int(curated["confirmed_owners"])
                    kind_lbl = str(curated.get("milestone_kind") or "copies_sold").replace("_", " ")
                    dev_summary["latest_milestone_title"] = (
                        f"Curated Benchmark ({curated['milestone_date']}): "
                        f"{int(curated['confirmed_owners']):,} {kind_lbl}"
                    )

            mult = self.compute_dynamic_multiplier(
                release_year=int(g.get("release_year") or ref_year),
                total_reviews=int(g.get("total_reviews") or 0),
                current_ccu=int(g.get("current_ccu") or 0),
                peak_ccu=int(g.get("peak_ccu") or g.get("current_ccu") or 0),
                median_playtime_mins=int(g.get("median_playtime_forever") or 0),
                price_usd=float(g.get("price_usd") or 0.0),
                review_score_pct=float(g.get("review_score_pct") or 80.0),
                dev_activity_score=float(dev_summary["dev_activity_score"]),
                is_free=bool(g.get("is_free", False)),
                is_dlc=is_dlc,
            )
            reviews = max(int(g.get("total_reviews") or 0), 1)
            ccu_floor = round(int(g.get("current_ccu") or 0) * 3.5)
            heuristic_p50 = max(round(reviews * mult), ccu_floor)

            merged = dict(g)
            merged.update(dev_summary)
            merged["heuristic_multiplier"] = mult
            merged["heuristic_owners_p50"] = heuristic_p50
            prepared_games.append(merged)

        self.fit_calibration_model(prepared_games, reference_year=ref_year)

        results: list[dict[str, Any]] = []
        for g in prepared_games:
            reviews = max(int(g.get("total_reviews") or 0), 1)
            base_heuristic_p50 = float(g["heuristic_owners_p50"])
            confirmed = g.get("confirmed_milestone_owners")
            milestone_headline = g.get("latest_milestone_title")

            if self._is_fitted and self._ml_model is not None:
                x = np.array([self._extract_feature_vector(g, reference_year=ref_year)])
                pred_log_res = float(
                    np.clip(self._ml_model.predict(x)[0], -MAX_RESIDUAL_LOG, MAX_RESIDUAL_LOG)
                )
                blended_p50 = base_heuristic_p50 * math.exp(pred_log_res)
                method = "hybrid_residual_ml"
            else:
                blended_p50 = base_heuristic_p50
                method = "dynamic_boxleiter"

            if confirmed is not None and int(confirmed) >= MIN_MILESTONE_OWNERS:
                conf_val = float(confirmed)
                # Anchor toward the official celebratory milestone when consistent with telemetry
                if (
                    COHERENCE_MIN_RATIO * base_heuristic_p50
                    <= conf_val
                    <= COHERENCE_MAX_RATIO * base_heuristic_p50
                ):
                    blended_p50 = conf_val * 0.85 + blended_p50 * 0.15
                    method = "milestone_calibrated_ml"

            owners_p50 = max(round(blended_p50), reviews)
            spread = 0.15 if method == "milestone_calibrated_ml" else 0.28
            owners_p10 = round(owners_p50 * (1.0 - spread))
            owners_p90 = round(owners_p50 * (1.0 + spread * 1.15))
            eff_mult = round(owners_p50 / reviews, 2)

            gross_rev, net_rev = self.compute_revenues(
                estimated_owners=owners_p50,
                price_usd=float(g.get("price_usd") or 0.0),
                discount_pct=int(g.get("discount_pct") or 0),
                is_free=bool(g.get("is_free", False)),
                release_year=int(g.get("release_year") or ref_year),
                reference_year=ref_year,
            )

            results.append(
                {
                    "app_id": int(g["app_id"]),
                    "estimated_owners_p10": owners_p10,
                    "estimated_owners_p50": owners_p50,
                    "estimated_owners_p90": owners_p90,
                    "effective_multiplier": eff_mult,
                    "gross_revenue_usd": gross_rev,
                    "net_revenue_usd": net_rev,
                    "confirmed_milestone_owners": confirmed,
                    "milestone_headline": milestone_headline,
                    "dev_update_count": int(g["dev_update_count"]),
                    "dev_activity_score": float(g["dev_activity_score"]),
                    "estimation_method": method,
                }
            )

        return results
