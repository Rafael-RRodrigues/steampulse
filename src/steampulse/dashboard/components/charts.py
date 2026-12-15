"""Executive Plotly theme and reusable market intelligence chart builders."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import plotly.express as px
import plotly.graph_objects as go
import polars as pl
import streamlit as st

from steampulse.dashboard.components._common import format_compact

if TYPE_CHECKING:
    from steampulse.analytics.trend_analyzer import SimulationResult

QUADRANT_COLORS: dict[str, str] = {
    "Blue Ocean (High Opportunity)": "#10B981",
    "Consolidated Blockbuster": "#2563EB",
    "Niche & Loyal": "#F59E0B",
    "Red Ocean (Crowded)": "#EF4444",
}


def apply_executive_plotly_theme(
    fig: go.Figure,
    height: int = 420,
    show_legend_bottom: bool = False,
) -> go.Figure:
    """Style Plotly charts with generous margins, automargin axes, and zero title/legend collisions."""
    legend_cfg = (
        {
            "orientation": "h",
            "yanchor": "top",
            "y": -0.20,
            "xanchor": "center",
            "x": 0.5,
            "font": {"size": 11, "color": "#475569"},
        }
        if show_legend_bottom
        else {
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.01,
            "xanchor": "right",
            "x": 1.0,
            "font": {"size": 11, "color": "#475569"},
        }
    )

    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font={"family": "Plus Jakarta Sans, Inter, sans-serif", "color": "#1E293B", "size": 12},
        title={
            "font": {"family": "Plus Jakarta Sans, Inter, sans-serif", "color": "#0F172A", "size": 14},
            "x": 0.0,
            "xanchor": "left",
            "y": 0.97,
            "yanchor": "top",
        },
        height=height,
        margin={
            "l": 16,
            "r": 20,
            "t": 58 if show_legend_bottom else 76,
            "b": 56 if show_legend_bottom else 32,
        },
        legend=legend_cfg,
        hoverlabel={
            "bgcolor": "#141619",
            "font_size": 12,
            "font_family": "Plus Jakarta Sans, sans-serif",
            "font_color": "#F8FAFC",
        },
        xaxis={
            "automargin": True,
            "gridcolor": "#F1F5F9",
            "linecolor": "#E2E8F0",
            "zerolinecolor": "#E2E8F0",
        },
        yaxis={
            "automargin": True,
            "gridcolor": "#F1F5F9",
            "linecolor": "#E2E8F0",
            "zerolinecolor": "#E2E8F0",
        },
    )
    return fig


def build_price_distribution_chart(paid_games_df: pl.DataFrame) -> go.Figure:
    """Build the base launch price histogram for paid catalog titles."""
    fig = px.histogram(
        paid_games_df.to_pandas(),
        x="price_usd",
        nbins=20,
        color_discrete_sequence=["#2563EB"],
        title="Base Launch Price Distribution (Paid Top Sellers)",
        labels={"price_usd": "Launch Price ($ USD)", "count": "Title Count"},
    )
    fig.update_traces(marker_line_color="#FFFFFF", marker_line_width=1.2)
    return apply_executive_plotly_theme(fig, height=370, show_legend_bottom=True)


def build_top_subgenres_chart(
    trends_df: pl.DataFrame,
    limit: int = 10,
    height: int = 370,
    show_legend: bool = True,
) -> go.Figure:
    """Build a horizontal bar chart of top subgenres ranked by median net revenue."""
    top_pd = (
        trends_df.sort("median_net_revenue_usd", descending=True)
        .head(limit)
        .to_pandas()
        .sort_values("median_net_revenue_usd", ascending=True)
    )
    title = (
        f"Top {limit} Subgenres by Median Net Revenue ($ USD)"
        if show_legend
        else f"Top {limit} Subgenres by Median Net Revenue"
    )
    fig = px.bar(
        top_pd,
        x="median_net_revenue_usd",
        y="tag",
        color="market_quadrant",
        color_discrete_map=QUADRANT_COLORS,
        orientation="h",
        title=title,
        labels={
            "median_net_revenue_usd": "Median Net Revenue ($ USD)" if show_legend else "Median Net Revenue ($)",
            "tag": "",
            "market_quadrant": "",
        },
    )
    fig.update_yaxes(categoryorder="total ascending")
    if show_legend:
        fig.update_xaxes(tickprefix="$", tickangle=0)
    else:
        fig.update_xaxes(tickprefix="$", tickangle=0, nticks=4)
        fig.update_layout(showlegend=False)
    return apply_executive_plotly_theme(fig, height=height, show_legend_bottom=True)


def build_ccu_history_chart(ccu_snapshots_df: pl.DataFrame, top_app_ids: list[int]) -> go.Figure:
    """Build a multi-series historical CCU line trajectory across collected snapshots."""
    hist_pd = ccu_snapshots_df.filter(pl.col("app_id").is_in(top_app_ids)).to_pandas()
    fig = px.line(
        hist_pd,
        x="captured_at",
        y="ccu",
        color="name",
        markers=True,
        title="Live CCU Historical Trajectory (ccu_snapshots)",
        labels={"captured_at": "Snapshot UTC", "ccu": "Concurrent Players", "name": ""},
    )
    fig.update_traces(line={"width": 2.4}, marker={"size": 6})
    return apply_executive_plotly_theme(fig, height=380, show_legend_bottom=True)


def build_ccu_baseline_chart(ccu_velocity_df: pl.DataFrame, limit: int = 8) -> go.Figure:
    """Build a horizontal bar chart showing the initial CCU baseline before multi-sync deltas."""
    base_pd = (
        ccu_velocity_df.sort("latest_ccu", descending=True)
        .head(limit)
        .to_pandas()
        .sort_values("latest_ccu", ascending=True)
    )
    fig = px.bar(
        base_pd,
        x="latest_ccu",
        y="name",
        orientation="h",
        color_discrete_sequence=["#2563EB"],
        title="Latest CCU Snapshot Baseline (Run Syncs to Track 7d/30d Velocity)",
        labels={"latest_ccu": "Live Concurrent Players", "name": ""},
    )
    fig.update_yaxes(categoryorder="total ascending")
    return apply_executive_plotly_theme(fig, height=380, show_legend_bottom=False)


def build_calibration_comparison_chart(calibrated_df: pl.DataFrame) -> go.Figure:
    """Build a log-scale grouped bar chart comparing hybrid P50 estimates vs. official milestones."""
    cal_pd = calibrated_df.to_pandas()
    cal_pd["short_name"] = cal_pd["name"].apply(
        lambda s: (str(s)[:28] + "…") if len(str(s)) > 29 else str(s)
    )
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            y=cal_pd["short_name"],
            x=cal_pd["confirmed_milestone_owners"],
            name="Official Announced Milestone",
            orientation="h",
            marker_color="#2563EB",
        )
    )
    fig.add_trace(
        go.Bar(
            y=cal_pd["short_name"],
            x=cal_pd["estimated_owners_p50"],
            name="SteamPulse Hybrid Estimate (P50)",
            orientation="h",
            marker_color="#10B981",
        )
    )
    fig.update_layout(
        title="Model Calibration vs. Official Developer Announcements (Log Scale)",
        barmode="group",
        xaxis_type="log",
        xaxis_title="Confirmed Copies / Players (Log Scale)",
        yaxis_title="",
    )
    fig.update_xaxes(dtick=1, minor={"showgrid": False})
    return apply_executive_plotly_theme(fig, height=480, show_legend_bottom=True)


def build_single_game_ccu_chart(
    game_ccu_df: pl.DataFrame,
    game_name: str,
    velocity_row: dict[str, Any] | None = None,
) -> go.Figure:
    """Build an area chart of a single title's CCU snapshot history with velocity annotations."""
    subtitle_parts: list[str] = []
    if velocity_row:
        if velocity_row.get("momentum_7d_pct") is not None:
            subtitle_parts.append(f"7d: {float(velocity_row['momentum_7d_pct']):+.1f}%")
        if velocity_row.get("momentum_30d_pct") is not None:
            subtitle_parts.append(f"30d: {float(velocity_row['momentum_30d_pct']):+.1f}%")
        if velocity_row.get("ccu_velocity_per_day") is not None:
            subtitle_parts.append(f"Velocity: {float(velocity_row['ccu_velocity_per_day']):+,.1f} CCU/day")
    vel_suffix = f" ({' • '.join(subtitle_parts)})" if subtitle_parts else ""
    fig = px.area(
        game_ccu_df.to_pandas(),
        x="captured_at",
        y="ccu",
        markers=True,
        title=f"Live CCU Snapshot History — {game_name}{vel_suffix}",
        labels={"captured_at": "Snapshot UTC", "ccu": "Concurrent Players"},
        color_discrete_sequence=["#2563EB"],
    )
    fig.update_traces(line={"width": 2.4}, fillcolor="rgba(37, 99, 235, 0.12)")
    return apply_executive_plotly_theme(fig, height=280, show_legend_bottom=False)


def build_quadrant_bubble_chart(trends_df: pl.DataFrame) -> go.Figure:
    """Build the Blue Ocean vs. Red Ocean subgenre supply vs. median sales bubble scatter."""
    trends_pd = trends_df.to_pandas()
    top_label_tags = set(
        trends_pd.sort_values("median_net_revenue_usd", ascending=False).head(5)["tag"].tolist()
    )
    trends_pd["chart_label"] = trends_pd["tag"].apply(lambda t: t if t in top_label_tags else "")

    fig = px.scatter(
        trends_pd,
        x="game_count",
        y="median_owners",
        size="median_net_revenue_usd",
        color="market_quadrant",
        color_discrete_map=QUADRANT_COLORS,
        hover_name="tag",
        text="chart_label",
        log_y=True,
        size_max=40,
        title="Subgenre Supply vs. Median Sales (Hover Any Bubble for Details)",
        labels={
            "game_count": "Top-Selling Titles (Supply)",
            "median_owners": "Median Owners — P50 (Log)",
            "market_quadrant": "",
        },
    )
    fig.add_vline(x=float(trends_pd["game_count"].median()), line_dash="dot", line_color="#94A3B8")
    fig.add_hline(y=float(trends_pd["median_owners"].median()), line_dash="dot", line_color="#94A3B8")
    fig.update_traces(
        textposition="top center",
        textfont={"size": 10, "color": "#0F172A"},
        marker={"line": {"width": 1.4, "color": "#FFFFFF"}},
    )
    return apply_executive_plotly_theme(fig, height=480, show_legend_bottom=True)


def build_synergy_chart(synergy_df: pl.DataFrame, limit: int = 12) -> go.Figure:
    """Build a horizontal bar chart of top mechanic tag combinations ranked by synergy lift."""
    syn_pd = synergy_df.to_pandas().head(limit).sort_values("synergy_lift", ascending=True)
    syn_pd["short_pair"] = syn_pd["pair_label"].apply(
        lambda s: (str(s)[:24] + "…") if len(str(s)) > 25 else str(s)
    )
    fig = px.bar(
        syn_pd,
        x="synergy_lift",
        y="short_pair",
        orientation="h",
        color="pair_median_net_revenue_usd",
        color_continuous_scale="Blues",
        hover_data={
            "short_pair": False,
            "pair_label": True,
            "co_occurrence_count": True,
            "pair_median_owners": ":,",
            "top_example_games": True,
        },
        title=f"Top {limit} Mechanic Combinations by Synergy",
        labels={
            "synergy_lift": "Sales Multiplier Lift (x)",
            "short_pair": "",
            "pair_median_net_revenue_usd": "Med. Rev",
        },
    )
    fig.update_yaxes(categoryorder="total ascending")
    fig.update_xaxes(ticksuffix="x", tickangle=0, nticks=4)
    fig.update_layout(coloraxis_showscale=False)
    return apply_executive_plotly_theme(fig, height=440, show_legend_bottom=True)


def build_yearly_trajectory_chart(
    yearly_df: pl.DataFrame,
    selected_tags: list[str],
    metric_col: str,
    metric_label: str,
) -> go.Figure:
    """Build a multi-line chart of subgenre cohort metrics by release year."""
    yr_plot_pd = (
        yearly_df.filter(pl.col("tag").is_in(selected_tags))
        .sort(["tag", "release_year"])
        .to_pandas()
    )
    fig = px.line(
        yr_plot_pd,
        x="release_year",
        y=metric_col,
        color="tag",
        markers=True,
        title=f"Subgenre Performance by Release Year — {metric_label}",
        labels={"release_year": "Release Year", metric_col: metric_label, "tag": ""},
    )
    fig.update_traces(line={"width": 2.5}, marker={"size": 7})
    fig.update_xaxes(dtick=1)
    if metric_col == "median_net_revenue_usd":
        fig.update_yaxes(tickprefix="$")
    elif metric_col == "hit_rate_100k_pct":
        fig.update_yaxes(ticksuffix="%")
    return apply_executive_plotly_theme(fig, height=430, show_legend_bottom=True)


def build_simulator_projection_chart(sim_res: SimulationResult | dict[str, Any]) -> go.Figure:
    """Build the Concept Simulator P25/P50/P75/P90 net revenue projection bar chart."""
    p_df = pl.DataFrame(
        {
            "Scenario": ["P25<br>Conservative", "P50<br>Expected", "P75<br>Strong Hit", "P90<br>Breakout"],
            "Net Revenue ($ USD)": [
                sim_res["net_revenue_p25_usd"],
                sim_res["net_revenue_p50_usd"],
                sim_res["net_revenue_p75_usd"],
                sim_res["net_revenue_p90_usd"],
            ],
            "Label": [
                format_compact(sim_res["net_revenue_p25_usd"], "$"),
                format_compact(sim_res["net_revenue_p50_usd"], "$"),
                format_compact(sim_res["net_revenue_p75_usd"], "$"),
                format_compact(sim_res["net_revenue_p90_usd"], "$"),
            ],
        }
    ).to_pandas()
    cohort_lbl = sim_res.get("cohort_label", "Top-Seller Cohort")
    fig = px.bar(
        p_df,
        x="Scenario",
        y="Net Revenue ($ USD)",
        text="Label",
        color="Scenario",
        color_discrete_sequence=["#94A3B8", "#2563EB", "#10B981", "#8B5CF6"],
        title=f"Projected Net Revenue — {cohort_lbl} ({sim_res['comparable_count']} Titles)",
    )
    fig.update_traces(
        textposition="outside",
        textangle=0,
        textfont={"size": 12, "color": "#0F172A"},
        cliponaxis=False,
    )
    fig.update_yaxes(tickprefix="$")
    fig.update_xaxes(tickangle=0, title_text="")
    fig.update_layout(showlegend=False)
    return apply_executive_plotly_theme(fig, height=380, show_legend_bottom=True)


def render_plotly_card(
    fig: go.Figure,
    *,
    config: dict[str, Any] | None = None,
) -> None:
    """Render a Plotly figure inside a native bordered Streamlit card container."""
    with st.container(border=True):
        st.plotly_chart(fig, use_container_width=True, config=config)
