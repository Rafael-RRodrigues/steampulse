"""Page 4: Subgenre Positioning & Mechanic Synergy Radar dashboard view."""

from __future__ import annotations

import polars as pl
import streamlit as st

from steampulse.dashboard.components import (
    build_quadrant_bubble_chart,
    build_synergy_chart,
    build_top_subgenres_chart,
    build_yearly_trajectory_chart,
    render_yearly_momentum_strip,
)
from steampulse.dashboard.state import DashboardContext

YEARLY_METRIC_MAP: dict[str, str] = {
    "Median Net Revenue ($)": "median_net_revenue_usd",
    "Median Owners (P50)": "median_owners",
    "Releases Count (Supply)": "releases_count",
    "Hit Rate (>100K %)": "hit_rate_100k_pct",
}


def render(ctx: DashboardContext) -> None:
    """Render Blue Ocean quadrants, tag synergies, and release-year subgenre trajectories."""
    tc1, tc2 = st.columns([2.0, 1.0])
    subgenres_only = tc1.toggle(
        "🎯 Subgenres & Mechanics Only (hide broad tags)",
        value=True,
    )
    min_games_slider = tc2.slider(
        "Minimum Titles per Subgenre", min_value=2, max_value=10, value=3
    )

    sub_trends_df = ctx.analyzer.analyze_tag_trends(
        ctx.games_df,
        ctx.tags_df,
        min_games=int(min_games_slider),
        subgenres_only=bool(subgenres_only),
    )

    if sub_trends_df.is_empty():
        st.info("Not enough subgenres match the current filter.")
    else:
        st.plotly_chart(
            build_quadrant_bubble_chart(sub_trends_df),
            use_container_width=True,
            config={"displayModeBar": False},
        )

        bc1, bc2 = st.columns(2)
        with bc1:
            st.plotly_chart(
                build_top_subgenres_chart(
                    sub_trends_df, limit=12, height=440, show_legend=False
                ),
                use_container_width=True,
                config={"displayModeBar": False},
            )

        with bc2:
            synergy_df = ctx.analyzer.analyze_tag_synergies(
                ctx.games_df, ctx.tags_df, min_pair_count=max(2, int(min_games_slider) - 1)
            )
            if not synergy_df.is_empty():
                st.plotly_chart(
                    build_synergy_chart(synergy_df, limit=12),
                    use_container_width=True,
                    config={"displayModeBar": False},
                )

    yearly_df = ctx.analyzer.analyze_yearly_trends(
        ctx.games_df,
        ctx.tags_df,
        subgenres_only=bool(subgenres_only),
    )
    if not yearly_df.is_empty():
        st.markdown(
            """
            <div class="sp-bento-card" style="padding:14px 20px; margin:8px 0 14px 0;">
                <div class="sp-bento-card-title" style="margin-bottom:4px;">📈 Yearly Subgenre Trajectory (Release-Year Cohorts)</div>
                <div style="font-size:0.78rem; color:#64748B;">
                    Inspect rising vs. declining subgenres across Steam release years via historical cohort demand and launch supply.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        yearly_mom_df = ctx.analyzer.summarize_yearly_momentum(yearly_df, min_years=2)
        if not yearly_mom_df.is_empty():
            render_yearly_momentum_strip(yearly_mom_df.to_dicts())

        all_yr_tags = sorted(yearly_df["tag"].unique().to_list())
        multi_yr_tags = (
            yearly_mom_df["tag"].to_list() if not yearly_mom_df.is_empty() else all_yr_tags
        )
        default_yr_tags = multi_yr_tags[:5] if multi_yr_tags else all_yr_tags[:5]

        yc1, yc2 = st.columns([2.2, 1.0])
        sel_yr_tags = yc1.multiselect(
            "Subgenres to Compare Across Release Years",
            options=all_yr_tags,
            default=default_yr_tags,
        )
        yr_metric_lbl = yc2.selectbox(
            "Yearly Cohort Metric",
            options=list(YEARLY_METRIC_MAP.keys()),
            index=0,
        )
        yr_metric_col = YEARLY_METRIC_MAP[yr_metric_lbl]

        if sel_yr_tags:
            st.plotly_chart(
                build_yearly_trajectory_chart(
                    yearly_df, sel_yr_tags, yr_metric_col, yr_metric_lbl
                ),
                use_container_width=True,
                config={"displayModeBar": False},
            )

        if not yearly_mom_df.is_empty():
            mom_pd = yearly_mom_df.select(
                [
                    pl.col("tag").alias("Subgenre"),
                    pl.col("trend_direction").alias("Trajectory"),
                    pl.col("first_year").alias("First Year"),
                    pl.col("latest_year").alias("Latest Year"),
                    pl.col("total_releases").alias("Releases"),
                    pl.col("earlier_median_net_rev_usd").alias("Earlier Med. Net ($)"),
                    pl.col("recent_median_net_rev_usd").alias("Recent Med. Net ($)"),
                    pl.col("revenue_change_pct").alias("Rev Δ %"),
                    pl.col("supply_change_pct").alias("Supply Δ %"),
                ]
            ).to_pandas()
            st.dataframe(
                mom_pd,
                use_container_width=True,
                hide_index=True,
                height=300,
                column_config={
                    "Earlier Med. Net ($)": st.column_config.NumberColumn(
                        "Earlier Med. Net ($)", format="$%,.0f"
                    ),
                    "Recent Med. Net ($)": st.column_config.NumberColumn(
                        "Recent Med. Net ($)", format="$%,.0f"
                    ),
                    "Rev Δ %": st.column_config.NumberColumn("Rev Δ %", format="%+.1f%%"),
                    "Supply Δ %": st.column_config.NumberColumn("Supply Δ %", format="%+.1f%%"),
                },
            )
