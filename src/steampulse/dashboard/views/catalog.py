"""Page 3: Catalog Explorer & Single-Game Telemetry Inspector dashboard view."""

from __future__ import annotations

import polars as pl
import streamlit as st

from steampulse.dashboard.components import (
    build_single_game_ccu_chart,
    format_compact,
    render_plotly_card,
    render_saas_games_table,
    render_single_game_hero_card,
)
from steampulse.dashboard.state import DashboardContext, as_float, load_ccu_telemetry, run_view

SORT_COLUMN_MAP: dict[str, tuple[str, bool]] = {
    "Top Seller Rank": ("top_seller_rank", False),
    "Est. Sales (P50)": ("estimated_owners_p50", True),
    "Net Revenue ($)": ("net_revenue_usd", True),
    "Live CCU": ("current_ccu", True),
    "Total Reviews": ("total_reviews", True),
}


def filter_and_sort_catalog(
    games_df: pl.DataFrame,
    search_query: str = "",
    pricing_filter: str = "All Models",
    sort_by_opt: str = "Net Revenue ($)",
) -> pl.DataFrame:
    """Filter catalog by business model and search query, then sort cleanly."""
    filtered_games = games_df
    if pricing_filter == "Paid Only":
        filtered_games = filtered_games.filter(~pl.col("is_free") & (pl.col("price_usd") > 0))
    elif pricing_filter == "Free-to-Play":
        filtered_games = filtered_games.filter(pl.col("is_free") | (pl.col("price_usd") <= 0))

    if search_query.strip():
        q_low = search_query.strip().lower()
        filtered_games = filtered_games.filter(
            pl.col("name").str.to_lowercase().str.contains(q_low, literal=True)
            | pl.col("top_tags")
            .fill_null("")
            .str.to_lowercase()
            .str.contains(q_low, literal=True)
            | pl.col("developer")
            .fill_null("")
            .str.to_lowercase()
            .str.contains(q_low, literal=True)
        )

    s_col, s_desc = SORT_COLUMN_MAP.get(sort_by_opt, ("net_revenue_usd", True))
    return filtered_games.sort(s_col, descending=s_desc, nulls_last=True)


def _render_filter_summary_metrics(filtered_games: pl.DataFrame, total_catalog_count: int) -> None:
    """Render native Streamlit metric cards summarizing the active filtered catalog slice."""
    paid_filtered = filtered_games.filter(~pl.col("is_free") & (pl.col("price_usd") > 0))
    filtered_rev = float(filtered_games["net_revenue_usd"].sum() or 0.0)
    med_price_str = (
        "Free"
        if paid_filtered.is_empty()
        else f"${as_float(paid_filtered['price_usd'].median()):.2f}"
    )
    avg_score = as_float(filtered_games["review_score_pct"].mean()) if not filtered_games.is_empty() else 0.0

    m1, m2, m3, m4 = st.columns(4)
    m1.metric(
        "Matching Titles",
        f"{filtered_games.height:,}",
        delta=f"of {total_catalog_count:,} catalog",
        delta_color="off",
        border=True,
    )
    m2.metric(
        "Filtered Net Revenue",
        format_compact(filtered_rev, "$"),
        delta=f"{paid_filtered.height} paid titles",
        delta_color="off",
        border=True,
    )
    m3.metric(
        "Median Paid Price",
        med_price_str,
        delta=f"{filtered_games.height - paid_filtered.height} F2P",
        delta_color="off",
        border=True,
    )
    m4.metric(
        "Avg Positive Score",
        f"{avg_score:.1f}%" if not filtered_games.is_empty() else "—",
        delta="Steam Reviews",
        delta_color="off",
        border=True,
    )


def _render_raw_catalog_dataframe(filtered_games: pl.DataFrame) -> None:
    """Render interactive st.dataframe with full Streamlit column_config formatting."""
    table_pd = filtered_games.with_columns(
        [
            (
                pl.lit("https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/")
                + pl.col("app_id").cast(pl.Utf8)
                + pl.lit("/capsule_sm_120.jpg")
            ).alias("Art"),
            (
                pl.lit("https://store.steampowered.com/app/") + pl.col("app_id").cast(pl.Utf8)
            ).alias("Store"),
        ]
    ).select(
        [
            pl.col("Art"),
            pl.col("top_seller_rank").alias("Rank"),
            pl.col("name").alias("Game"),
            pl.col("release_year").alias("Year"),
            pl.col("price_usd").alias("Price"),
            pl.col("total_reviews").alias("Reviews"),
            pl.col("review_score_pct").alias("Positive %"),
            pl.col("current_ccu").alias("Live CCU"),
            pl.col("estimated_owners_p50").alias("Est. Owners (P50)"),
            pl.col("confirmed_milestone_owners").alias("Official Milestone"),
            pl.col("net_revenue_usd").alias("Est. Net Revenue"),
            pl.col("top_tags").alias("Core Tags"),
            pl.col("Store"),
        ]
    ).to_pandas()

    st.dataframe(
        table_pd,
        use_container_width=True,
        hide_index=True,
        height=460,
        column_config={
            "Art": st.column_config.ImageColumn("Art", width="small"),
            "Rank": st.column_config.NumberColumn("Rank", format="#%d", width="small"),
            "Game": st.column_config.TextColumn("Game", width="medium"),
            "Year": st.column_config.NumberColumn("Year", format="%d", width="small"),
            "Price": st.column_config.NumberColumn("Price", format="$%.2f", width="small"),
            "Reviews": st.column_config.NumberColumn("Reviews", format="%d"),
            "Positive %": st.column_config.ProgressColumn(
                "Positive %", format="%.1f%%", min_value=0, max_value=100
            ),
            "Live CCU": st.column_config.NumberColumn("Live CCU", format="%d"),
            "Est. Owners (P50)": st.column_config.NumberColumn("Est. Owners (P50)", format="%d"),
            "Official Milestone": st.column_config.NumberColumn("Official Milestone", format="%d"),
            "Est. Net Revenue": st.column_config.NumberColumn("Est. Net Revenue", format="$%,.0f"),
            "Core Tags": st.column_config.TextColumn("Core Tags", width="large"),
            "Store": st.column_config.LinkColumn("Store", display_text="Steam ↗", width="small"),
        },
    )


def render(ctx: DashboardContext) -> None:
    """Render the interactive catalog leaderboard and single-game telemetry inspector."""
    f1, f2, f3, f4 = st.columns([2.2, 1.15, 1.35, 1.0])
    search_query = f1.text_input(
        "🔍 Search Title, Studio or Tag",
        placeholder="e.g. Elden Ring, FromSoftware, Souls-like...",
    )
    pricing_filter = f2.selectbox(
        "💵 Business Model",
        options=["All Models", "Paid Only", "Free-to-Play"],
        index=0,
    )
    sort_by_opt = f3.selectbox(
        "🔃 Sort By",
        options=[
            "Net Revenue ($)",
            "Est. Sales (P50)",
            "Live CCU",
            "Top Seller Rank",
            "Total Reviews",
        ],
        index=0,
    )
    view_mode = f4.selectbox(
        "🎨 View Mode",
        options=["SaaS Table", "Raw Grid"],
        index=0,
    )

    filtered_games = filter_and_sort_catalog(
        ctx.games_df,
        search_query=search_query,
        pricing_filter=pricing_filter,
        sort_by_opt=sort_by_opt,
    )

    _render_filter_summary_metrics(filtered_games, ctx.games_df.height)

    if view_mode == "SaaS Table":
        render_saas_games_table(
            filtered_games.to_dicts(),
            table_title="Catalog Telemetry & Hybrid Revenue Leaderboard",
        )
    else:
        _render_raw_catalog_dataframe(filtered_games)

    st.markdown("#### 🔎 Single-Game Telemetry & Official Announcement Inspector")
    game_options = {
        f"{r['name']} ({r.get('release_year') or 'N/A'}) — {format_compact(r.get('estimated_owners_p50'))} est. owners": int(
            r["app_id"]
        )
        for r in ctx.games_df.sort("estimated_owners_p50", descending=True).to_dicts()
    }
    selected_label = st.selectbox(
        "Select Title to Inspect Telemetry & ISteamNews History",
        options=list(game_options.keys()),
    )
    if selected_label:
        sel_appid = game_options[selected_label]
        g_row = ctx.games_df.filter(pl.col("app_id") == sel_appid).to_dicts()[0]
        render_single_game_hero_card(g_row)

        ccu_snapshots_df, ccu_velocity_df = load_ccu_telemetry(str(ctx.db.db_path))
        game_ccu = ccu_snapshots_df.filter(pl.col("app_id") == sel_appid)
        vel_match = ccu_velocity_df.filter(pl.col("app_id") == sel_appid)
        vel_row = vel_match.to_dicts()[0] if not vel_match.is_empty() else None

        m7 = vel_row.get("momentum_7d_pct") if vel_row else None
        m30 = vel_row.get("momentum_30d_pct") if vel_row else None
        tm1, tm2, tm3, tm4 = st.columns(4)
        tm1.metric(
            "Live CCU Snapshot",
            f"{int(g_row.get('current_ccu') or 0):,}",
            delta=f"{float(m7):+.1f}% (7d)" if m7 is not None else "Active Steam CCU",
            delta_color="normal" if m7 is not None else "off",
            border=True,
        )
        tm2.metric(
            "30d CCU Momentum",
            f"{float(m30):+.1f}%" if m30 is not None else "Baseline",
            delta=(
                f"{int(vel_row.get('snapshots_count') or 1)} sync snapshots"
                if vel_row
                else "Single snapshot"
            ),
            delta_color="off",
            border=True,
        )
        tm3.metric(
            "Dev Activity Score",
            f"{float(g_row.get('dev_activity_score') or 0.0):.0f}/100",
            delta=f"{int(g_row.get('dev_update_count') or 0)} official posts",
            delta_color="off",
            border=True,
        )
        eff_mult = float(g_row.get("effective_multiplier") or 0.0)
        tm4.metric(
            "Owners / Review Mult.",
            f"{eff_mult:.1f}x" if eff_mult > 0 else "—",
            delta=str(g_row.get("estimation_method") or "hybrid"),
            delta_color="off",
            border=True,
        )

        if game_ccu.height >= 2:
            render_plotly_card(
                build_single_game_ccu_chart(game_ccu, str(g_row["name"]), velocity_row=vel_row),
                config={"displayModeBar": False},
            )

        game_anns = ctx.anns_df.filter(pl.col("app_id") == sel_appid)
        if not game_anns.is_empty():
            st.dataframe(
                game_anns.select(
                    [
                        pl.col("published_at").dt.strftime("%Y-%m-%d").alias("Published"),
                        pl.col("announcement_type").alias("Category"),
                        pl.col("title").alias("Official Announcement Headline"),
                        pl.col("extracted_sales_milestone").alias("Milestone"),
                        pl.col("feedlabel").alias("Source"),
                    ]
                ).to_pandas(),
                use_container_width=True,
                hide_index=True,
                height=280,
                column_config={
                    "Published": st.column_config.TextColumn("Published", width="small"),
                    "Category": st.column_config.TextColumn("Category", width="small"),
                    "Official Announcement Headline": st.column_config.TextColumn(
                        "Official Announcement Headline", width="large"
                    ),
                    "Milestone": st.column_config.NumberColumn("Milestone", format="%d"),
                    "Source": st.column_config.TextColumn("Source", width="medium"),
                },
            )


if __name__ == "__main__":
    run_view(render)
