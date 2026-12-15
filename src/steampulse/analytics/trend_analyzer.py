"""Market Trend Analysis, Saturation Quadrants (Blue Ocean Score), and Tag Synergy Engine."""

from __future__ import annotations

from itertools import combinations
from typing import Any, TypedDict

import numpy as np
import polars as pl

from steampulse.analytics.sales_estimator import HybridSalesEstimator
from steampulse.config import (
    PRICE_TIER_AA_MAX,
    PRICE_TIER_INDIE_MAX,
    PRICE_TIER_MID_MAX,
    current_year,
)


class SimulationResult(TypedDict, total=False):
    """Typed return contract for MarketTrendAnalyzer.simulate_new_game()."""

    selected_tags: list[str]
    price_usd: float
    target_review_score: float
    planned_updates_per_year: int
    comparable_count: int
    catalog_total_count: int
    cohort_scope: str
    cohort_label: str
    survivorship_bias_risk: str
    cohort_disclaimer: str
    cohort_breakdown: dict[str, int]
    broad_sample_ratio_pct: float
    has_broad_sample: bool
    comparable_fallback_used: bool
    cohort_fallback_used: bool
    owners_p25: int
    owners_p50: int
    owners_p75: int
    owners_p90: int
    gross_revenue_p50_usd: float
    net_revenue_p25_usd: float
    net_revenue_p50_usd: float
    net_revenue_p75_usd: float
    net_revenue_p90_usd: float
    recommended_complementary_tags: list[dict[str, Any]]
    top_comparable_games: list[dict[str, Any]]


# Broad structural, camera, rating, or mood descriptors that are not standalone game genres/mechanics
BROAD_DESCRIPTOR_TAGS: set[str] = {
    "Singleplayer",
    "Multiplayer",
    "Action",
    "Adventure",
    "Casual",
    "Indie",
    "Simulation",
    "Strategy",
    "RPG",
    "3D",
    "2D",
    "First-Person",
    "Third Person",
    "Top-Down",
    "Isometric",
    "Atmospheric",
    "Great Soundtrack",
    "Story Rich",
    "Violent",
    "Gore",
    "Nudity",
    "Sexual Content",
    "Mature",
    "Funny",
    "Comedy",
    "Dark",
    "Colorful",
    "Cute",
    "Anime",
    "Pixel Graphics",
    "Realistic",
    "Stylized",
    "Cinematic",
    "Character Customization",
    "Female Protagonist",
    "Controller",
    "Early Access",
    "Free to Play",
    "Massively Multiplayer",
    "Online Co-Op",
    "Co-op",
    "Local Co-Op",
    "PvP",
    "PvE",
    "Team-Based",
    "Competitive",
    "Difficult",
    "Relaxing",
    "Family Friendly",
    "Choices Matter",
    "Multiple Endings",
    "Open World",
    "Exploration",
    "Sci-fi",
    "Fantasy",
    "Dark Fantasy",
    "Medieval",
    "Post-apocalyptic",
    "Cyberpunk",
    "Military",
    "War",
    "Historical",
    "Zombies",
    "Horror",
    "Psychological Horror",
}

# Purely redundant or non-mechanic tags to exclude when computing mechanic synergy pairs
_SYNERGY_NOISE_TAGS: set[str] = {
    "Singleplayer",
    "Multiplayer",
    "Action",
    "Adventure",
    "3D",
    "2D",
    "First-Person",
    "Third Person",
    "Atmospheric",
    "Great Soundtrack",
    "Violent",
    "Gore",
    "Nudity",
    "Sexual Content",
    "Mature",
    "Character Customization",
    "Female Protagonist",
    "Controller",
    "Early Access",
    "Free to Play",
    "Massively Multiplayer",
}

# Redundant synonyms that shouldn't be paired with each other (e.g., "FPS + Shooter")
_REDUNDANT_PAIRS: set[tuple[str, str]] = {
    ("FPS", "Shooter"),
    ("Shooter", "Third-Person Shooter"),
    ("FPS", "Third-Person Shooter"),
    ("Action RPG", "RPG"),
    ("JRPG", "RPG"),
    ("Co-op", "Online Co-Op"),
    ("Co-op", "Multiplayer"),
    ("Multiplayer", "Online Co-Op"),
    ("Horror", "Survival Horror"),
    ("Roguelike", "Roguelite"),
}


class MarketTrendAnalyzer:
    """
    Evaluates genre/tag market trends on Steam, classifies subgenres into strategic
    saturation quadrants, computes mechanic synergy lift, and simulates new game performance.
    """

    def analyze_tag_trends(
        self,
        enriched_games_df: pl.DataFrame,
        tags_df: pl.DataFrame,
        min_games: int = 3,
        subgenres_only: bool = False,
        reference_year: int | None = None,
    ) -> pl.DataFrame:
        """
        Compute supply, demand, revenue, retention, and Blue Ocean Score metrics per tag.
        If `subgenres_only=True`, filters out generic structural/mood descriptors to focus
        on specific game subgenres and mechanics.
        """
        if enriched_games_df.is_empty() or tags_df.is_empty():
            return pl.DataFrame()

        recent_cutoff_year = (reference_year or current_year()) - 1

        filtered_tags = tags_df
        if subgenres_only:
            filtered_tags = tags_df.filter(~pl.col("tag").is_in(list(BROAD_DESCRIPTOR_TAGS)))

        joined = filtered_tags.join(enriched_games_df, on="app_id", how="inner")
        if joined.is_empty():
            return pl.DataFrame()

        agg = (
            joined.group_by("tag")
            .agg(
                pl.len().alias("game_count"),
                pl.col("release_year")
                .filter(pl.col("release_year") >= recent_cutoff_year)
                .len()
                .alias("recent_releases_count"),
                pl.col("estimated_owners_p50")
                .median()
                .round(0)
                .cast(pl.Int64)
                .alias("median_owners"),
                pl.col("estimated_owners_p50")
                .quantile(0.75)
                .round(0)
                .cast(pl.Int64)
                .alias("p75_owners"),
                pl.col("estimated_owners_p50")
                .mean()
                .round(0)
                .cast(pl.Int64)
                .alias("mean_owners"),
                pl.col("net_revenue_usd").median().round(2).alias("median_net_revenue_usd"),
                pl.col("net_revenue_usd").sum().round(2).alias("total_net_revenue_usd"),
                pl.col("price_usd").median().round(2).alias("median_price_usd"),
                pl.col("review_score_pct").median().round(1).alias("median_review_score"),
                (pl.col("median_playtime_forever").median() / 60.0)
                .round(1)
                .alias("median_playtime_hours"),
                pl.col("current_ccu").mean().round(0).cast(pl.Int64).alias("avg_current_ccu"),
                ((pl.col("estimated_owners_p50") >= 100_000).mean() * 100.0)
                .round(1)
                .alias("hit_rate_100k_pct"),
                pl.col("dev_activity_score").median().round(1).alias("median_dev_activity"),
            )
            .filter(pl.col("game_count") >= min_games)
        )

        if agg.is_empty():
            return agg

        rows = agg.to_dicts()
        med_owners_arr = np.array([max(float(r["median_owners"] or 1), 1.0) for r in rows])
        log_owners = np.log10(med_owners_arr)
        min_lo, max_lo = float(log_owners.min()), float(log_owners.max())
        span_lo = max(max_lo - min_lo, 0.5)

        counts_arr = np.array([float(r["game_count"]) for r in rows])
        median_count = float(np.median(counts_arr))
        median_demand = float(np.median(med_owners_arr))

        enriched_rows: list[dict[str, Any]] = []
        for idx, r in enumerate(rows):
            g_count = int(r["game_count"])
            rec_count = int(r["recent_releases_count"])
            recent_share_pct = round((rec_count / max(g_count, 1)) * 100.0, 1)

            demand_norm = (float(log_owners[idx]) - min_lo) / span_lo
            hit_norm = float(r["hit_rate_100k_pct"]) / 100.0
            crowding_ratio = g_count / max(median_count, 1.0)
            saturation_penalty = (
                max(0.0, (crowding_ratio - 1.15) * 0.12)
                if r["median_owners"] < median_demand
                else 0.0
            )

            raw_score = (
                demand_norm * 45.0
                + hit_norm * 35.0
                + min(recent_share_pct / 45.0, 1.0) * 20.0
                - saturation_penalty * 25.0
            )
            blue_ocean_score = float(round(np.clip(raw_score, 8.0, 98.0), 1))

            high_demand = float(r["median_owners"]) >= median_demand
            high_supply = g_count > median_count

            if high_demand and not high_supply:
                quadrant = "Blue Ocean (High Opportunity)"
            elif high_demand and high_supply:
                if blue_ocean_score >= 68.0 and recent_share_pct >= 28.0:
                    quadrant = "Blue Ocean (High Opportunity)"
                else:
                    quadrant = "Consolidated Blockbuster"
            elif not high_demand and not high_supply:
                quadrant = "Niche & Loyal"
            else:
                quadrant = "Red Ocean (Crowded)"

            r["recent_supply_share_pct"] = recent_share_pct
            r["blue_ocean_score"] = blue_ocean_score
            r["market_quadrant"] = quadrant
            enriched_rows.append(r)

        return pl.DataFrame(enriched_rows).sort(
            by=["blue_ocean_score", "median_owners"], descending=[True, True]
        )

    def analyze_yearly_trends(
        self,
        enriched_games_df: pl.DataFrame,
        tags_df: pl.DataFrame,
        selected_tags: list[str] | None = None,
        subgenres_only: bool = False,
        min_games_per_year: int = 1,
    ) -> pl.DataFrame:
        """Generate yearly time-series metrics per tag."""
        if enriched_games_df.is_empty() or tags_df.is_empty():
            return pl.DataFrame()

        active_tags = tags_df
        if subgenres_only:
            active_tags = active_tags.filter(~pl.col("tag").is_in(list(BROAD_DESCRIPTOR_TAGS)))

        joined = active_tags.join(enriched_games_df, on="app_id", how="inner").filter(
            pl.col("release_year").is_not_null() & (pl.col("release_year") > 1995)
        )
        if selected_tags:
            joined = joined.filter(pl.col("tag").is_in(selected_tags))

        if joined.is_empty():
            return pl.DataFrame()

        agg = (
            joined.group_by(["tag", "release_year"])
            .agg(
                pl.len().alias("releases_count"),
                pl.col("estimated_owners_p50")
                .median()
                .round(0)
                .cast(pl.Int64)
                .alias("median_owners"),
                pl.col("net_revenue_usd").median().round(2).alias("median_net_revenue_usd"),
                pl.col("net_revenue_usd").sum().round(2).alias("total_net_revenue_usd"),
                pl.col("current_ccu").mean().round(0).cast(pl.Int64).alias("avg_ccu"),
                ((pl.col("estimated_owners_p50") >= 100_000).mean() * 100.0)
                .round(1)
                .alias("hit_rate_100k_pct"),
            )
            .sort(["tag", "release_year"])
        )
        if min_games_per_year > 1:
            agg = agg.filter(pl.col("releases_count") >= min_games_per_year)
        return agg

    def summarize_yearly_momentum(
        self,
        yearly_trends_df: pl.DataFrame,
        min_years: int = 2,
    ) -> pl.DataFrame:
        """
        Classify tags/subgenres into Rising, Steady, or Declining trajectories by
        comparing earlier release cohorts against recent release cohorts.
        """
        if yearly_trends_df.is_empty():
            return pl.DataFrame()

        by_tag: dict[str, list[dict[str, Any]]] = {}
        for row in yearly_trends_df.sort(["tag", "release_year"]).to_dicts():
            by_tag.setdefault(str(row["tag"]), []).append(row)

        summary_rows: list[dict[str, Any]] = []
        for tag, rows in by_tag.items():
            if len(rows) < min_years:
                continue

            mid = max(1, len(rows) // 2)
            earlier = rows[:mid]
            recent = rows[mid:]

            earlier_rel = sum(int(r.get("releases_count") or 0) for r in earlier)
            recent_rel = sum(int(r.get("releases_count") or 0) for r in recent)
            earlier_avg_rel = earlier_rel / max(len(earlier), 1)
            recent_avg_rel = recent_rel / max(len(recent), 1)
            supply_change_pct = round(
                ((recent_avg_rel - earlier_avg_rel) / max(earlier_avg_rel, 0.5)) * 100.0,
                1,
            )

            earlier_rev = round(
                float(np.median([float(r.get("median_net_revenue_usd") or 0.0) for r in earlier])),
                2,
            )
            recent_rev = round(
                float(np.median([float(r.get("median_net_revenue_usd") or 0.0) for r in recent])),
                2,
            )
            if earlier_rev > 0.0:
                rev_change_pct = round(((recent_rev - earlier_rev) / earlier_rev) * 100.0, 1)
            elif recent_rev > 0.0:
                rev_change_pct = 100.0
            else:
                rev_change_pct = 0.0

            earlier_own = round(
                float(np.median([int(r.get("median_owners") or 0) for r in earlier]))
            )
            recent_own = round(
                float(np.median([int(r.get("median_owners") or 0) for r in recent]))
            )
            if earlier_own > 0:
                owners_change_pct = round(((recent_own - earlier_own) / earlier_own) * 100.0, 1)
            elif recent_own > 0:
                owners_change_pct = 100.0
            else:
                owners_change_pct = 0.0

            primary_demand_delta = (
                rev_change_pct if (earlier_rev > 0.0 or recent_rev > 0.0) else owners_change_pct
            )
            if (
                (primary_demand_delta >= 15.0 and owners_change_pct >= 0.0)
                or (supply_change_pct >= 25.0 and primary_demand_delta >= -10.0)
                or primary_demand_delta >= 25.0
            ):
                direction = "Rising"
            elif (primary_demand_delta <= -15.0 and owners_change_pct < 0.0) or primary_demand_delta <= -25.0:
                direction = "Declining"
            else:
                direction = "Steady"

            momentum_score = round(primary_demand_delta * 0.65 + supply_change_pct * 0.35, 1)
            summary_rows.append(
                {
                    "tag": tag,
                    "years_active": len(rows),
                    "first_year": int(rows[0]["release_year"]),
                    "latest_year": int(rows[-1]["release_year"]),
                    "total_releases": earlier_rel + recent_rel,
                    "earlier_releases": earlier_rel,
                    "recent_releases": recent_rel,
                    "earlier_median_net_rev_usd": earlier_rev,
                    "recent_median_net_rev_usd": recent_rev,
                    "revenue_change_pct": rev_change_pct,
                    "earlier_median_owners": earlier_own,
                    "recent_median_owners": recent_own,
                    "owners_change_pct": owners_change_pct,
                    "supply_change_pct": supply_change_pct,
                    "trend_direction": direction,
                    "momentum_score": momentum_score,
                }
            )

        if not summary_rows:
            return pl.DataFrame()

        return pl.DataFrame(summary_rows).sort(
            by=["momentum_score", "recent_median_net_rev_usd"],
            descending=[True, True],
        )

    def analyze_price_brackets(self, enriched_games_df: pl.DataFrame) -> pl.DataFrame:
        """
        Evaluate sales volume, net revenue, playtime retention, and review sentiment
        across strategic pricing tiers (Free-to-Play, Budget <$15, Mid-Tier $15-$29, AA $30-$49, AAA $50+).
        """
        if enriched_games_df.is_empty():
            return pl.DataFrame()

        with_bracket = enriched_games_df.with_columns(
            pl.when(pl.col("is_free") | (pl.col("price_usd") <= 0.0))
            .then(pl.lit("1. Free-to-Play ($0)"))
            .when(pl.col("price_usd") < PRICE_TIER_INDIE_MAX)
            .then(pl.lit("2. Indie / Budget (<$15)"))
            .when(pl.col("price_usd") < PRICE_TIER_MID_MAX)
            .then(pl.lit("3. Mid-Tier ($15–$29.99)"))
            .when(pl.col("price_usd") < PRICE_TIER_AA_MAX)
            .then(pl.lit("4. AA Tier ($30–$49.99)"))
            .otherwise(pl.lit("5. AAA Full Price ($50+)"))
            .alias("price_bracket")
        )

        return (
            with_bracket.group_by("price_bracket")
            .agg(
                pl.len().alias("game_count"),
                pl.col("estimated_owners_p50")
                .median()
                .round(0)
                .cast(pl.Int64)
                .alias("median_owners"),
                pl.col("net_revenue_usd").median().round(2).alias("median_net_revenue_usd"),
                pl.col("net_revenue_usd").sum().round(2).alias("total_net_revenue_usd"),
                pl.col("review_score_pct").median().round(1).alias("median_review_score"),
                (pl.col("median_playtime_forever").median() / 60.0)
                .round(1)
                .alias("median_playtime_hours"),
                pl.col("current_ccu").mean().round(0).cast(pl.Int64).alias("avg_current_ccu"),
            )
            .sort("price_bracket")
        )

    def analyze_tag_synergies(
        self,
        enriched_games_df: pl.DataFrame,
        tags_df: pl.DataFrame,
        min_pair_count: int = 3,
    ) -> pl.DataFrame:
        """
        Compute the Tag Synergy Matrix across meaningful mechanic/genre tag pairs,
        measuring the statistical Lift in median sales relative to single-tag baselines.
        """
        if enriched_games_df.is_empty() or tags_df.is_empty():
            return pl.DataFrame()

        clean_tags_df = tags_df.filter(~pl.col("tag").is_in(list(_SYNERGY_NOISE_TAGS)))
        tag_trends = self.analyze_tag_trends(enriched_games_df, clean_tags_df, min_games=2)
        if tag_trends.is_empty():
            return pl.DataFrame()

        single_medians: dict[str, int] = {
            str(r["tag"]): int(r["median_owners"]) for r in tag_trends.to_dicts()
        }

        game_map: dict[int, dict[str, Any]] = {
            int(r["app_id"]): r for r in enriched_games_df.to_dicts()
        }

        sorted_tags = clean_tags_df.sort(["app_id", "votes"], descending=[False, True])
        tags_by_app: dict[int, list[str]] = {}
        for row in sorted_tags.to_dicts():
            aid = int(row["app_id"])
            t = str(row["tag"])
            if t in single_medians:
                lst = tags_by_app.setdefault(aid, [])
                if len(lst) < 7 and t not in lst:
                    lst.append(t)

        pair_games: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for aid, t_list in tags_by_app.items():
            if aid not in game_map or len(t_list) < 2:
                continue
            g_info = game_map[aid]
            for t1, t2 in combinations(sorted(t_list), 2):
                if (t1, t2) in _REDUNDANT_PAIRS or (t2, t1) in _REDUNDANT_PAIRS:
                    continue
                pair_games.setdefault((t1, t2), []).append(g_info)

        records: list[dict[str, Any]] = []
        for (t1, t2), g_list in pair_games.items():
            if len(g_list) < min_pair_count:
                continue

            owners_vals = [int(g["estimated_owners_p50"] or 0) for g in g_list]
            rev_vals = [float(g["net_revenue_usd"] or 0.0) for g in g_list]
            pair_median = round(float(np.median(owners_vals)))
            pair_rev_median = round(float(np.median(rev_vals)), 2)

            base_t1 = single_medians.get(t1, pair_median)
            base_t2 = single_medians.get(t2, pair_median)
            baseline_max = max(base_t1, base_t2, 1)
            synergy_lift = round(pair_median / baseline_max, 2)

            hit_rate = round(
                (sum(1 for v in owners_vals if v >= 100_000) / len(owners_vals)) * 100.0, 1
            )
            top_games = sorted(
                g_list, key=lambda x: int(x.get("estimated_owners_p50") or 0), reverse=True
            )[:3]
            examples = ", ".join(str(g["name"]) for g in top_games)

            records.append(
                {
                    "tag_a": t1,
                    "tag_b": t2,
                    "pair_label": f"{t1} + {t2}",
                    "co_occurrence_count": len(g_list),
                    "pair_median_owners": pair_median,
                    "pair_median_net_revenue_usd": pair_rev_median,
                    "baseline_single_tag_owners": baseline_max,
                    "synergy_lift": synergy_lift,
                    "pair_hit_rate_100k_pct": hit_rate,
                    "top_example_games": examples,
                }
            )

        if not records:
            return pl.DataFrame()

        return pl.DataFrame(records).sort(
            by=["synergy_lift", "pair_median_owners"], descending=[True, True]
        )

    @staticmethod
    def summarize_catalog_cohorts(enriched_games_df: pl.DataFrame) -> dict[str, int]:
        """Count catalog composition across Top Sellers, Benchmarks, Broad Sample, and On-Demand entries."""
        counts = {
            "top_sellers": 0,
            "benchmarks": 0,
            "broad_sample": 0,
            "on_demand": 0,
            "demo_snapshot": 0,
        }
        if enriched_games_df.is_empty():
            return counts
        for g in enriched_games_df.to_dicts():
            src = str(g.get("data_source") or "")
            if src == "broad_sample":
                counts["broad_sample"] += 1
            elif src == "milestone_benchmark":
                counts["benchmarks"] += 1
            elif src == "on_demand_lookup":
                counts["on_demand"] += 1
            elif src == "demo_snapshot":
                counts["demo_snapshot"] += 1
            else:
                counts["top_sellers"] += 1
        return counts

    def simulate_new_game(
        self,
        enriched_games_df: pl.DataFrame,
        tags_df: pl.DataFrame,
        selected_tags: list[str],
        price_usd: float = 19.99,
        target_review_score: float = 85.0,
        planned_updates_per_year: int = 6,
        reference_year: int | None = None,
        cohort_scope: str = "auto",
    ) -> SimulationResult:
        """
        Simulate expected sales percentiles and net revenue for a hypothetical new game,
        with explicit cohort scope selection and survivorship-bias disclosures.
        """
        if enriched_games_df.is_empty() or tags_df.is_empty() or not selected_tags:
            return {}

        ref_year = reference_year or current_year()
        raw_scope = str(cohort_scope or "auto").strip().lower().replace("-", "_")
        if raw_scope not in ("auto", "top_sellers", "broad_sample", "all_catalog"):
            raw_scope = "auto"

        all_games = enriched_games_df.to_dicts()
        cohort_breakdown = self.summarize_catalog_cohorts(enriched_games_df)
        has_broad_sample = cohort_breakdown["broad_sample"] > 0

        cohort_fallback_used = False
        if raw_scope == "broad_sample":
            active_games = [g for g in all_games if str(g.get("data_source") or "") == "broad_sample"]
            if not active_games:
                active_games = list(all_games)
                cohort_fallback_used = True
        elif raw_scope == "top_sellers":
            active_games = [
                g
                for g in all_games
                if str(g.get("data_source") or "")
                in ("steam_top_sellers", "milestone_benchmark", "demo_snapshot", "")
                or bool(g.get("in_latest_top_sellers"))
            ]
            if not active_games:
                active_games = list(all_games)
                cohort_fallback_used = True
        else:
            active_games = list(all_games)

        active_broad_count = sum(
            1 for g in active_games if str(g.get("data_source") or "") == "broad_sample"
        )
        broad_ratio_pct = (
            round((active_broad_count / len(active_games)) * 100.0, 1) if active_games else 0.0
        )

        chosen_set = set(selected_tags)
        tags_by_app: dict[int, set[str]] = {}
        for r in tags_df.to_dicts():
            tags_by_app.setdefault(int(r["app_id"]), set()).add(str(r["tag"]))

        comparable_games: list[dict[str, Any]] = []
        weights: list[float] = []

        for g in active_games:
            aid = int(g["app_id"])
            g_tags = tags_by_app.get(aid, set())
            overlap = len(chosen_set.intersection(g_tags))
            if overlap > 0:
                g_copy = dict(g)
                g_copy["matching_tags_count"] = overlap
                comparable_games.append(g_copy)
                weights.append(float(overlap**2.2))

        comparable_fallback_used = False
        if not comparable_games:
            comparable_fallback_used = True
            comparable_games = [dict(g, matching_tags_count=0) for g in active_games]
            weights = [1.0] * len(comparable_games)

        if raw_scope == "broad_sample" and active_broad_count > 0:
            effective_scope = "broad_sample"
            cohort_label = "Broad Steam Sample (Long-Tail Included)"
            bias_risk = "low"
            disclaimer = (
                f"Modeled from {len(comparable_games)} comparable titles inside the {len(active_games)}-title "
                f"broad Steam sample (excludes Top-100 hit selection bias)."
            )
        elif active_broad_count > 0:
            effective_scope = "stratified_catalog"
            cohort_label = "Stratified Catalog (Top Sellers + Broad Sample)"
            bias_risk = "low" if broad_ratio_pct >= 30.0 else "moderate"
            extra_hint = (
                "Sample more long-tail titles (`steampulse collect --sample-broad 100`) to further dampen hit bias."
                if broad_ratio_pct < 30.0
                else "Percentiles reflect both breakout hits and broader long-tail Steam launches."
            )
            disclaimer = (
                f"Stratified cohort blending Top Sellers with {active_broad_count} broader long-tail Steam titles "
                f"({broad_ratio_pct:.0f}% broad sample). {extra_hint}"
            )
        else:
            effective_scope = "top_seller_cohort"
            cohort_label = "Top-Seller Cohort Benchmark"
            bias_risk = "high"
            fallback_note = (
                " Requested broad sample is not in the DB yet; showing Top-Seller Cohort."
                if cohort_fallback_used
                else ""
            )
            disclaimer = (
                f"Survivorship Bias Notice: Projections reflect {len(comparable_games)} matching titles in Steam's "
                f"Top-Seller & Benchmark Cohort ({len(active_games)} commercial winners), NOT the all-Steam launch median. "
                f"Run `steampulse collect --sample-broad 50` to include long-tail releases.{fallback_note}"
            )

        owners_arr = np.array(
            [float(g["estimated_owners_p50"] or 10_000) for g in comparable_games]
        )
        w_arr = np.array(weights) / np.sum(weights)

        sort_idx = np.argsort(owners_arr)
        sorted_owners = owners_arr[sort_idx]
        cum_weights = np.cumsum(w_arr[sort_idx])

        def _weighted_quantile(q: float) -> float:
            return float(np.interp(q, cum_weights, sorted_owners))

        base_p25 = _weighted_quantile(0.25)
        base_p50 = _weighted_quantile(0.50)
        base_p75 = _weighted_quantile(0.75)
        base_p90 = _weighted_quantile(0.90)

        quality_mult = 1.0 + np.clip((target_review_score - 82.0) * 0.022, -0.35, 0.45)
        update_mult = 1.0 + np.clip((planned_updates_per_year - 4) * 0.03, -0.10, 0.28)
        price_elasticity = 1.0 + np.clip((19.99 - price_usd) * 0.008, -0.18, 0.18)

        total_modifier = quality_mult * update_mult * price_elasticity

        sim_p25 = round(base_p25 * total_modifier)
        sim_p50 = round(base_p50 * total_modifier)
        sim_p75 = round(base_p75 * total_modifier)
        sim_p90 = round(base_p90 * total_modifier)

        _, net_p25 = HybridSalesEstimator.compute_revenues(
            sim_p25, price_usd, release_year=ref_year, reference_year=ref_year
        )
        gross_p50, net_p50 = HybridSalesEstimator.compute_revenues(
            sim_p50, price_usd, release_year=ref_year, reference_year=ref_year
        )
        _, net_p75 = HybridSalesEstimator.compute_revenues(
            sim_p75, price_usd, release_year=ref_year, reference_year=ref_year
        )
        _, net_p90 = HybridSalesEstimator.compute_revenues(
            sim_p90, price_usd, release_year=ref_year, reference_year=ref_year
        )

        active_df = pl.DataFrame(active_games)
        synergies_df = self.analyze_tag_synergies(active_df, tags_df, min_pair_count=2)
        recommended_tags: list[dict[str, Any]] = []
        if not synergies_df.is_empty():
            seen_rec: set[str] = set()
            for row in synergies_df.to_dicts():
                ta, tb = str(row["tag_a"]), str(row["tag_b"])
                candidate = None
                if ta in chosen_set and tb not in chosen_set:
                    candidate = tb
                elif tb in chosen_set and ta not in chosen_set:
                    candidate = ta
                if candidate and candidate not in seen_rec:
                    seen_rec.add(candidate)
                    recommended_tags.append(
                        {
                            "tag": candidate,
                            "paired_with": ta if candidate == tb else tb,
                            "synergy_lift": float(row["synergy_lift"]),
                            "pair_median_owners": int(row["pair_median_owners"]),
                        }
                    )
                if len(recommended_tags) >= 4:
                    break

        top_comparables = sorted(
            comparable_games,
            key=lambda x: (
                int(x.get("matching_tags_count", 0)),
                int(x.get("estimated_owners_p50") or 0),
            ),
            reverse=True,
        )[:8]

        return {
            "selected_tags": selected_tags,
            "price_usd": price_usd,
            "target_review_score": target_review_score,
            "planned_updates_per_year": planned_updates_per_year,
            "comparable_count": len(comparable_games),
            "catalog_total_count": len(all_games),
            "cohort_scope": effective_scope,
            "cohort_label": cohort_label,
            "survivorship_bias_risk": bias_risk,
            "cohort_disclaimer": disclaimer,
            "cohort_breakdown": cohort_breakdown,
            "broad_sample_ratio_pct": broad_ratio_pct,
            "has_broad_sample": has_broad_sample,
            "comparable_fallback_used": comparable_fallback_used,
            "cohort_fallback_used": cohort_fallback_used,
            "owners_p25": sim_p25,
            "owners_p50": sim_p50,
            "owners_p75": sim_p75,
            "owners_p90": sim_p90,
            "gross_revenue_p50_usd": gross_p50,
            "net_revenue_p25_usd": net_p25,
            "net_revenue_p50_usd": net_p50,
            "net_revenue_p75_usd": net_p75,
            "net_revenue_p90_usd": net_p90,
            "recommended_complementary_tags": recommended_tags,
            "top_comparable_games": top_comparables,
        }
