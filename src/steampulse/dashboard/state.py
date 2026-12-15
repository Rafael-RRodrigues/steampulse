"""Shared dashboard state, cached DuckDB loaders, and catalog context aggregation."""

from __future__ import annotations

import contextvars
import os
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

import polars as pl
import streamlit as st

from steampulse.analytics.trend_analyzer import MarketTrendAnalyzer
from steampulse.config import (
    PRICE_TIER_AA_MAX,
    PRICE_TIER_INDIE_MAX,
    PRICE_TIER_MID_MAX,
)
from steampulse.storage.db import SteamPulseDB

DonutSegments = tuple[
    list[tuple[str, int, str]],
    list[tuple[str, int, str]],
    list[tuple[str, int, str]],
]


def as_int(val: object, default: int = 0) -> int:
    """Safely convert a Polars scalar or numeric value to int."""
    if isinstance(val, bool) or val is None:
        return default
    if isinstance(val, int | float | Decimal):
        return int(val)
    return default


def as_float(val: object, default: float = 0.0) -> float:
    """Safely convert a Polars scalar or numeric value to float."""
    if isinstance(val, bool) or val is None:
        return default
    if isinstance(val, int | float | Decimal):
        return float(val)
    return default


@dataclass(frozen=True)
class DashboardContext:
    """Immutable snapshot of catalog DataFrames and precomputed executive metrics."""

    db: SteamPulseDB
    analyzer: MarketTrendAnalyzer
    games_df: pl.DataFrame
    paid_games_df: pl.DataFrame
    tags_df: pl.DataFrame
    anns_df: pl.DataFrame
    milestone_anns: pl.DataFrame
    trends_df: pl.DataFrame
    f2p_count: int
    milestone_games_count: int
    total_ccu: int
    total_owners: int
    median_paid_owners: int
    median_paid_price: float
    avg_review_score: float
    total_net_rev: float
    sentiment_segs: list[tuple[str, int, str]]
    quadrant_segs: list[tuple[str, int, str]]
    price_segs: list[tuple[str, int, str]]


@st.cache_resource
def get_db() -> SteamPulseDB:
    """Return a cached DuckDB storage handle (respecting STEAMPULSE_DB_PATH if set)."""
    env_db = os.environ.get("STEAMPULSE_DB_PATH")
    return SteamPulseDB(db_path=env_db) if env_db else SteamPulseDB()


@st.cache_data(ttl=300)
def load_data(db_path: str) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    """Load enriched games, tags, and developer announcements with 5-minute TTL cache."""
    db = SteamPulseDB(db_path=db_path)
    return (
        db.fetch_enriched_games_df(),
        db.fetch_tags_df(),
        db.fetch_announcements_df(),
    )


@st.cache_data(ttl=300)
def load_calibration_metrics(db_path: str) -> dict[str, object] | None:
    """Load the latest persisted cross-validated calibration metrics."""
    db = SteamPulseDB(db_path=db_path)
    return db.fetch_latest_calibration_metrics()


@st.cache_data(ttl=300)
def load_ccu_telemetry(db_path: str) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Load historical CCU snapshots (90d) and per-game velocity metrics."""
    db = SteamPulseDB(db_path=db_path)
    return (
        db.fetch_ccu_snapshots_df(days=90),
        db.fetch_ccu_velocity_df(),
    )


def clear_dashboard_caches() -> None:
    """Invalidate all cached DuckDB query results after live sync or custom AppID fetch."""
    load_data.clear()
    load_calibration_metrics.clear()
    load_ccu_telemetry.clear()


def compute_donut_segments(games_df: pl.DataFrame, trends_df: pl.DataFrame) -> DonutSegments:
    """Compute segment counts and colors for the 3 Bento Donut Ring cards."""
    s_over = games_df.filter(pl.col("review_score_pct") >= 90).height
    s_vpos = games_df.filter(
        (pl.col("review_score_pct") >= 80) & (pl.col("review_score_pct") < 90)
    ).height
    s_pos = games_df.filter(
        (pl.col("review_score_pct") >= 70) & (pl.col("review_score_pct") < 80)
    ).height
    s_mix = games_df.filter(pl.col("review_score_pct") < 70).height
    sentiment_segments = [
        ("90–100%", s_over, "#10B981"),
        ("80–89%", s_vpos, "#3B82F6"),
        ("70–79%", s_pos, "#F59E0B"),
        ("Under 70%", s_mix, "#F43F5E"),
    ]

    quad_map = {
        "Blue Ocean (High Opportunity)": ("Blue Ocean", "#10B981"),
        "Consolidated Blockbuster": ("Blockbuster", "#2563EB"),
        "Niche & Loyal": ("Niche Loyal", "#F59E0B"),
        "Red Ocean (Crowded)": ("Red Ocean", "#EF4444"),
    }
    quadrant_segments: list[tuple[str, int, str]] = []
    for full_k, (short_lbl, color) in quad_map.items():
        cnt = (
            trends_df.filter(pl.col("market_quadrant") == full_k).height
            if not trends_df.is_empty()
            else 0
        )
        quadrant_segments.append((short_lbl, cnt, color))

    p_f2p = games_df.filter(pl.col("is_free") | (pl.col("price_usd") <= 0)).height
    p_indie = games_df.filter(
        (~pl.col("is_free")) & (pl.col("price_usd") > 0) & (pl.col("price_usd") < PRICE_TIER_INDIE_MAX)
    ).height
    p_mid = games_df.filter(
        (~pl.col("is_free"))
        & (pl.col("price_usd") >= PRICE_TIER_INDIE_MAX)
        & (pl.col("price_usd") < PRICE_TIER_MID_MAX)
    ).height
    p_aa = games_df.filter(
        (~pl.col("is_free"))
        & (pl.col("price_usd") >= PRICE_TIER_MID_MAX)
        & (pl.col("price_usd") < PRICE_TIER_AA_MAX)
    ).height
    p_aaa = games_df.filter(
        (~pl.col("is_free")) & (pl.col("price_usd") >= PRICE_TIER_AA_MAX)
    ).height
    price_segments = [
        ("AAA ($50+)", p_aaa, "#2563EB"),
        ("AA ($30–49)", p_aa, "#10B981"),
        ("Mid ($15–29)", p_mid, "#0EA5E9"),
        ("Indie (<$15)", p_indie, "#F59E0B"),
        ("Free-to-Play", p_f2p, "#8B5CF6"),
    ]
    return sentiment_segments, quadrant_segments, price_segments


def build_dashboard_context(
    db: SteamPulseDB,
    *,
    analyzer: MarketTrendAnalyzer | None = None,
    games_df: pl.DataFrame | None = None,
    tags_df: pl.DataFrame | None = None,
    anns_df: pl.DataFrame | None = None,
) -> DashboardContext | None:
    """Assemble shared catalog aggregations and market metrics for all dashboard pages."""
    if games_df is None or tags_df is None or anns_df is None:
        games_df, tags_df, anns_df = load_data(str(db.db_path))

    if games_df.is_empty():
        return None

    active_analyzer = analyzer or MarketTrendAnalyzer()
    paid_games_df = games_df.filter(~pl.col("is_free") & (pl.col("price_usd") > 0))
    f2p_count = games_df.height - paid_games_df.height
    milestone_anns = (
        anns_df.filter(pl.col("extracted_sales_milestone").is_not_null())
        .join(
            games_df.select(
                [
                    "app_id",
                    "name",
                    "total_reviews",
                    "current_ccu",
                    "estimated_owners_p50",
                    "net_revenue_usd",
                ]
            ),
            on="app_id",
            how="inner",
        )
        .sort(["extracted_sales_milestone", "published_at"], descending=[True, True])
    )
    milestone_games_count = games_df.filter(
        pl.col("confirmed_milestone_owners").is_not_null()
    ).height
    total_ccu = int(games_df["current_ccu"].sum() or 0)
    total_owners = int(games_df["estimated_owners_p50"].sum() or 0)
    median_paid_owners = as_int(paid_games_df["estimated_owners_p50"].median(), 0)
    median_paid_price = as_float(paid_games_df["price_usd"].median(), 29.99)
    avg_review_score = as_float(games_df["review_score_pct"].mean(), 80.0)
    total_net_rev = float(paid_games_df["net_revenue_usd"].sum() or 0.0)

    trends_df = active_analyzer.analyze_tag_trends(
        games_df, tags_df, min_games=3, subgenres_only=True
    )
    sentiment_segs, quadrant_segs, price_segs = compute_donut_segments(games_df, trends_df)

    return DashboardContext(
        db=db,
        analyzer=active_analyzer,
        games_df=games_df,
        paid_games_df=paid_games_df,
        tags_df=tags_df,
        anns_df=anns_df,
        milestone_anns=milestone_anns,
        trends_df=trends_df,
        f2p_count=f2p_count,
        milestone_games_count=milestone_games_count,
        total_ccu=total_ccu,
        total_owners=total_owners,
        median_paid_owners=median_paid_owners,
        median_paid_price=median_paid_price,
        avg_review_score=avg_review_score,
        total_net_rev=total_net_rev,
        sentiment_segs=sentiment_segs,
        quadrant_segs=quadrant_segs,
        price_segs=price_segs,
    )


_ACTIVE_CONTEXT: contextvars.ContextVar[DashboardContext | None] = contextvars.ContextVar(
    "steampulse_active_dashboard_context",
    default=None,
)


def set_active_context(ctx: DashboardContext | None) -> contextvars.Token[DashboardContext | None]:
    """Bind the active DashboardContext for the duration of st.navigation page execution."""
    return _ACTIVE_CONTEXT.set(ctx)


def reset_active_context(token: contextvars.Token[DashboardContext | None]) -> None:
    """Restore the previous active DashboardContext token after page execution."""
    _ACTIVE_CONTEXT.reset(token)


def get_active_context() -> DashboardContext | None:
    """Return the bound DashboardContext or build one cleanly from cached DuckDB data."""
    ctx = _ACTIVE_CONTEXT.get()
    if ctx is not None:
        return ctx
    return build_dashboard_context(get_db())


def run_view(renderer: Callable[[DashboardContext], None]) -> None:
    """Execute a modular view renderer using the active DashboardContext."""
    ctx = get_active_context()
    if ctx is not None:
        renderer(ctx)
