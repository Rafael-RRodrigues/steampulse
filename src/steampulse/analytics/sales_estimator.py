"""Hybrid Sales & Revenue Estimation Engine (Dynamic Boxleiter + Official Milestone Calibration + ML)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import polars as pl
from sklearn.ensemble import RandomForestRegressor

from steampulse.analytics.milestone_extractor import summarize_dev_activity
from steampulse.config import (
    AVERAGE_DISCOUNT_REALIZATION,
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


class HybridSalesEstimator:
    """
    Estimates copies sold / owners (P10, P50, P90) and Gross/Net Revenue (USD) by combining:
    1. Verified global user review volume (appreviewhistogram + SteamSpy) calibrated by release year;
    2. Active concurrent players (live CCU and peak CCU) + Median Playtime retention;
    3. Official celebratory sales/player milestones extracted via NLP from developer announcements;
    4. Supervised log-scale RandomForestRegressor calibrated on confirmed milestone ground-truths.
    """

    def __init__(self) -> None:
        self._ml_model: RandomForestRegressor | None = None
        self._is_fitted: bool = False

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
        """Extract log-scaled numerical feature vector for supervised calibration."""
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
            curr_ccu / reviews,
        ]

    def fit_calibration_model(
        self,
        games_with_signals: list[dict[str, Any]],
        reference_year: int | None = None,
    ) -> bool:
        """
        Train a RandomForestRegressor anchored on games with confirmed sales milestones
        extracted from official developer announcements combined with Boxleiter priors.
        """
        if len(games_with_signals) < 6:
            self._is_fitted = False
            return False

        X_rows: list[list[float]] = []
        y_vals: list[float] = []
        sample_weights: list[float] = []

        for g in games_with_signals:
            x = self._extract_feature_vector(g, reference_year=reference_year)
            confirmed = g.get("confirmed_milestone_owners")
            heuristic_p50 = float(g.get("heuristic_owners_p50") or 1000.0)

            if confirmed is not None and int(confirmed) >= 50_000:
                target = float(confirmed) * 0.80 + heuristic_p50 * 0.20
                weight = 4.0
            else:
                target = heuristic_p50
                weight = 1.0

            X_rows.append(x)
            y_vals.append(math.log1p(max(target, 100.0)))
            sample_weights.append(weight)

        model = RandomForestRegressor(
            n_estimators=100,
            max_depth=6,
            min_samples_leaf=2,
            random_state=42,
        )
        model.fit(np.array(X_rows), np.array(y_vals), sample_weight=np.array(sample_weights))
        self._ml_model = model
        self._is_fitted = True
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
            heuristic_p50 = float(g["heuristic_owners_p50"])
            confirmed = g.get("confirmed_milestone_owners")
            milestone_headline = g.get("latest_milestone_title")

            if self._is_fitted and self._ml_model is not None:
                x = np.array([self._extract_feature_vector(g, reference_year=ref_year)])
                pred_log = float(self._ml_model.predict(x)[0])
                ml_p50 = math.expm1(pred_log)
                blended_p50 = heuristic_p50 * 0.65 + ml_p50 * 0.35
                method = "hybrid_boxleiter_ml"
            else:
                blended_p50 = heuristic_p50
                method = "dynamic_boxleiter"

            if confirmed is not None and int(confirmed) >= 50_000:
                conf_val = float(confirmed)
                # Anchor toward the official celebratory milestone when consistent with telemetry
                if 0.15 * heuristic_p50 <= conf_val <= 12.0 * heuristic_p50:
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
