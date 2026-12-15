"""Page 4: Subgenre Positioning & Mechanic Synergy Radar dashboard view."""

from __future__ import annotations

import polars as pl
import streamlit as st

from steampulse.dashboard.components import (
    build_quadrant_bubble_chart,
    build_synergy_chart,
    build_top_subgenres_chart,
    build_yearly_trajectory_chart,
    render_plotly_card,
    render_yearly_momentum_strip,
)
from steampulse.dashboard.state import DashboardContext, run_view

YEARLY_METRIC_MAP: dict[str, str] = {
    "Median Net Revenue ($)": "median_net_revenue_usd",
    "Median Owners (P50)": "median_owners",
    "Releases Count (Supply)": "releases_count",
    "Hit Rate (>100K %)": "hit_rate_100k_pct",
}


def _render_radar_summary_metrics(
    sub_trends_df: pl.DataFrame,
    synergy_df: pl.DataFrame,
    min_games: int,
) -> None:
    """Render native Streamlit KPI metric cards for subgenre saturation and synergy peaks."""
    blue_ocean_cnt = sub_trends_df.filter(
        pl.col("market_quadrant") == "Blue Ocean (High Opportunity)"
    ).height
    top_row = sub_trends_df.sort("blue_ocean_score", descending=True).to_dicts()[0]
    peak_syn = synergy_df.sort("synergy_lift", descending=True).to_dicts()[0] if not synergy_df.is_empty() else None

    r1, r2, r3, r4 = st.columns(4)
    r1.metric(
        "Analyzed Subgenres",
        f"{sub_trends_df.height:,}",
        delta=f"min {min_games} titles",
        delta_color="off",
        border=True,
    )
    r2.metric(
        "Blue Ocean Niches",
        f"{blue_ocean_cnt:,}",
        delta="High Opportunity",
        delta_color="off",
        border=True,
    )
    r3.metric(
        "Top Opportunity Score",
        f"{float(top_row.get('blue_ocean_score') or 0.0):.1f}/100",
        delta=str(top_row.get("tag") or "—"),
        delta_color="off",
        border=True,
    )
    r4.metric(
        "Peak Synergy Lift",
        f"{float(peak_syn['synergy_lift']):.2f}x" if peak_syn else "—",
        delta=str(peak_syn.get("pair_label") or "No pairs") if peak_syn else "Expand sample",
        delta_color="off",
        border=True,
    )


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
    synergy_df = ctx.analyzer.analyze_tag_synergies(
        ctx.games_df, ctx.tags_df, min_pair_count=max(2, int(min_games_slider) - 1)
    )

    if sub_trends_df.is_empty():
        st.info("Not enough subgenres match the current filter.")
    else:
        _render_radar_summary_metrics(sub_trends_df, synergy_df, int(min_games_slider))
        render_plotly_card(
            build_quadrant_bubble_chart(sub_trends_df),
            config={"displayModeBar": False},
        )

        bc1, bc2 = st.columns(2)
        with bc1:
            render_plotly_card(
                build_top_subgenres_chart(
                    sub_trends_df, limit=12, height=440, show_legend=False
                ),
                config={"displayModeBar": False},
            )

        with bc2:
            if not synergy_df.is_empty():
                render_plotly_card(
                    build_synergy_chart(synergy_df, limit=12),
                    config={"displayModeBar": False},
                )

        with st.expander("📋 Subgenre Opportunity & Quadrant Table", expanded=False):
            radar_pd = sub_trends_df.select(
                [
                    pl.col("tag").alias("Subgenre"),
                    pl.col("market_quadrant").alias("Quadrant"),
                    pl.col("game_count").alias("Titles"),
                    pl.col("blue_ocean_score").alias("Opportunity"),
                    pl.col("median_owners").alias("Median Owners"),
                    pl.col("median_net_revenue_usd").alias("Median Net ($)"),
                    pl.col("hit_rate_100k_pct").alias("Hit Rate (>100K)"),
                ]
            ).to_pandas()
            st.dataframe(
                radar_pd,
                use_container_width=True,
                hide_index=True,
                height=320,
                column_config={
                    "Titles": st.column_config.NumberColumn("Titles", format="%d"),
                    "Opportunity": st.column_config.ProgressColumn(
                        "Opportunity", format="%.1f", min_value=0, max_value=100
                    ),
                    "Median Owners": st.column_config.NumberColumn("Median Owners", format="%d"),
                    "Median Net ($)": st.column_config.NumberColumn("Median Net ($)", format="$%,.0f"),
                    "Hit Rate (>100K)": st.column_config.ProgressColumn(
                        "Hit Rate (>100K)", format="%.1f%%", min_value=0, max_value=100
                    ),
                },
            )

    yearly_df = ctx.analyzer.analyze_yearly_trends(
        ctx.games_df,
        ctx.tags_df,
        subgenres_only=bool(subgenres_only),
    )
    if not yearly_df.is_empty():
        with st.container(border=True):
            st.markdown("#### 📈 Yearly Subgenre Trajectory (Release-Year Cohorts)")
            st.caption(
                "Inspect rising vs. declining subgenres across Steam release years via historical cohort demand and launch supply."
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
            render_plotly_card(
                build_yearly_trajectory_chart(
                    yearly_df, sel_yr_tags, yr_metric_col, yr_metric_lbl
                ),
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


if __name__ == "__main__":
    run_view(render)
