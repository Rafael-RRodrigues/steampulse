"""Page 3: Catalog Explorer & Single-Game Telemetry Inspector dashboard view."""

from __future__ import annotations

import polars as pl
import streamlit as st

from steampulse.dashboard.components import (
    build_single_game_ccu_chart,
    format_compact,
    render_saas_games_table,
    render_single_game_hero_card,
)
from steampulse.dashboard.state import DashboardContext, load_ccu_telemetry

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

    if view_mode == "SaaS Table":
        render_saas_games_table(
            filtered_games.to_dicts(),
            table_title="Catalog Telemetry & Hybrid Revenue Leaderboard",
        )
    else:
        table_pd = filtered_games.select(
            [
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
            ]
        ).to_pandas()
        st.dataframe(table_pd, use_container_width=True, hide_index=True, height=460)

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
        if game_ccu.height >= 2:
            vel_match = ccu_velocity_df.filter(pl.col("app_id") == sel_appid)
            vel_row = vel_match.to_dicts()[0] if not vel_match.is_empty() else None
            st.plotly_chart(
                build_single_game_ccu_chart(game_ccu, str(g_row["name"]), velocity_row=vel_row),
                use_container_width=True,
                config={"displayModeBar": False},
            )
        elif game_ccu.height == 1:
            snap_row = game_ccu.to_dicts()[0]
            st.caption(
                f"Latest CCU Snapshot: {int(snap_row['ccu']):,} concurrent players "
                f"(captured {str(snap_row['captured_at'])[:16]} UTC — subsequent syncs build historical curve)."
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
                    "Milestone": st.column_config.NumberColumn("Milestone", format="%d"),
                    "Official Announcement Headline": st.column_config.TextColumn(
                        "Official Announcement Headline", width="large"
                    ),
                },
            )
