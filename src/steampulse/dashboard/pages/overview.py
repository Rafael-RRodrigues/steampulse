"""Page 1: Executive Overview dashboard view."""

from __future__ import annotations

from typing import Any

import polars as pl
import streamlit as st

from steampulse.dashboard.components import (
    _short_price_tier_label,
    build_ccu_baseline_chart,
    build_ccu_history_chart,
    build_price_distribution_chart,
    build_top_subgenres_chart,
    format_compact,
    render_bento_summary_and_donuts,
    render_ccu_velocity_card,
    render_dark_cohort_card,
    render_milestone_feed_list,
    render_saas_games_table,
    render_sparkline_kpi_row,
)
from steampulse.dashboard.state import DashboardContext, load_ccu_telemetry


def deduplicate_milestone_feed(milestone_anns: pl.DataFrame) -> list[dict[str, Any]]:
    """Keep unique (app_id, milestone_value) entries in descending milestone order."""
    if milestone_anns.is_empty():
        return []
    dedup_feed: list[dict[str, Any]] = []
    seen_ms: set[tuple[int, int]] = set()
    for row in milestone_anns.to_dicts():
        ms_val = row.get("extracted_sales_milestone")
        if ms_val is None:
            continue
        key = (int(row["app_id"]), int(ms_val))
        if key not in seen_ms:
            seen_ms.add(key)
            dedup_feed.append(row)
    return dedup_feed


def render(ctx: DashboardContext) -> None:
    """Render the Executive Overview Bento KPIs, donuts, cohort velocity, CCU trajectory, and top 15."""
    render_sparkline_kpi_row(
        total_net_rev=ctx.total_net_rev,
        total_owners=ctx.total_owners,
        total_ccu=ctx.total_ccu,
        milestone_games_count=ctx.milestone_games_count,
        total_anns=ctx.anns_df.height,
        paid_count=ctx.paid_games_df.height,
        f2p_count=ctx.f2p_count,
    )

    render_bento_summary_and_donuts(
        median_paid_owners=ctx.median_paid_owners,
        median_paid_price=ctx.median_paid_price,
        avg_review_score=ctx.avg_review_score,
        sentiment_segments=ctx.sentiment_segs,
        quadrant_segments=ctx.quadrant_segs,
        price_segments=ctx.price_segs,
    )

    col_left, col_right = st.columns([1.05, 1.25])

    with col_left:
        brackets_df = ctx.analyzer.analyze_price_brackets(ctx.games_df)
        cohort_bars: list[tuple[str, float, str]] = []
        for row in brackets_df.to_dicts():
            b_lbl = _short_price_tier_label(str(row["price_bracket"]))
            med_rev = float(row.get("median_net_revenue_usd") or 0.0)
            cohort_bars.append(
                (b_lbl, med_rev, f"{format_compact(med_rev, '$')} Med. Net")
            )
        render_dark_cohort_card(
            title="Net Revenue Velocity by Price Tier",
            subtitle="Median studio net revenue across Steam launch price brackets",
            bars=cohort_bars,
        )

    with col_right:
        dedup_feed = deduplicate_milestone_feed(ctx.milestone_anns)
        render_milestone_feed_list(dedup_feed, limit=8)

    st.write("")

    c_chart1, c_chart2 = st.columns(2)
    with c_chart1:
        st.plotly_chart(build_price_distribution_chart(ctx.paid_games_df), use_container_width=True)

    with c_chart2:
        if not ctx.trends_df.is_empty():
            st.plotly_chart(
                build_top_subgenres_chart(ctx.trends_df, limit=10, height=370, show_legend=True),
                use_container_width=True,
            )

    ccu_snapshots_df, ccu_velocity_df = load_ccu_telemetry(str(ctx.db.db_path))
    if not ccu_velocity_df.is_empty():
        max_snaps = int(ccu_velocity_df["snapshots_count"].max() or 1)
        col_vel, col_ccu_chart = st.columns([1.0, 1.35])
        with col_vel:
            render_ccu_velocity_card(ccu_velocity_df.to_dicts(), max_snapshots=max_snaps)
        with col_ccu_chart:
            top_ccu_ids = ccu_velocity_df.head(6)["app_id"].to_list()
            if max_snaps >= 2 and not ccu_snapshots_df.is_empty():
                st.plotly_chart(
                    build_ccu_history_chart(ccu_snapshots_df, top_ccu_ids),
                    use_container_width=True,
                    config={"displayModeBar": False},
                )
            else:
                st.plotly_chart(
                    build_ccu_baseline_chart(ccu_velocity_df, limit=8),
                    use_container_width=True,
                    config={"displayModeBar": False},
                )

    render_saas_games_table(
        ctx.games_df.sort("net_revenue_usd", descending=True).head(15).to_dicts(),
        table_title="Top 15 Revenue Leaders — Executive Snapshot",
    )
