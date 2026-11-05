"""Executive SaaS Bento UI/UX Dashboard for SteamPulse Market Intelligence."""

from __future__ import annotations

import asyncio

import plotly.express as px
import plotly.graph_objects as go
import polars as pl
import streamlit as st

from steampulse.analytics.trend_analyzer import MarketTrendAnalyzer
from steampulse.collectors.pipeline import CollectionPipeline
from steampulse.dashboard.components import (
    apply_executive_plotly_theme,
    format_compact,
    inject_custom_css,
    render_bento_summary_and_donuts,
    render_dark_cohort_card,
    render_milestone_feed_list,
    render_milestone_spotlight_grid,
    render_saas_games_table,
    render_single_game_hero_card,
    render_sparkline_kpi_row,
    render_top_header,
)
from steampulse.storage.db import SteamPulseDB

st.set_page_config(
    page_title="SteamPulse — Executive Market Intelligence",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_custom_css()


@st.cache_resource
def get_db() -> SteamPulseDB:
    return SteamPulseDB()


def load_data(db: SteamPulseDB) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    return (
        db.fetch_enriched_games_df(),
        db.fetch_tags_df(),
        db.fetch_announcements_df(),
    )


def _compute_donut_segments(
    games_df: pl.DataFrame, trends_df: pl.DataFrame
) -> tuple[
    list[tuple[str, int, str]],
    list[tuple[str, int, str]],
    list[tuple[str, int, str]],
]:
    """Compute segment counts & colors for the 3 Pepper-CRM style Donut Ring cards."""
    # 1. Review Score Tiers
    s_over = games_df.filter(pl.col("review_score_pct") >= 90).height
    s_vpos = games_df.filter(
        (pl.col("review_score_pct") >= 80) & (pl.col("review_score_pct") < 90)
    ).height
    s_pos = games_df.filter(
        (pl.col("review_score_pct") >= 70) & (pl.col("review_score_pct") < 80)
    ).height
    s_mix = games_df.filter(pl.col("review_score_pct") < 70).height
    sentiment_segments = [
        ("Score 90-100%", s_over, "#10B981"),
        ("Score 80-89%", s_vpos, "#3B82F6"),
        ("Score 70-79%", s_pos, "#F59E0B"),
        ("Below 70%", s_mix, "#F43F5E"),
    ]

    # 2. Subgenre Market Quadrants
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

    # 3. Price Tier Split
    p_f2p = games_df.filter(pl.col("is_free") | (pl.col("price_usd") <= 0)).height
    p_indie = games_df.filter(
        (~pl.col("is_free")) & (pl.col("price_usd") > 0) & (pl.col("price_usd") < 25)
    ).height
    p_aa = games_df.filter(
        (~pl.col("is_free")) & (pl.col("price_usd") >= 25) & (pl.col("price_usd") < 50)
    ).height
    p_aaa = games_df.filter((~pl.col("is_free")) & (pl.col("price_usd") >= 50)).height
    price_segments = [
        ("AAA ($50+)", p_aaa, "#2563EB"),
        ("AA ($25-$49)", p_aa, "#10B981"),
        ("Indie (<$25)", p_indie, "#F59E0B"),
        ("Free-to-Play", p_f2p, "#8B5CF6"),
    ]
    return sentiment_segments, quadrant_segments, price_segments


def main() -> None:
    db = get_db()
    analyzer = MarketTrendAnalyzer()
    games_df, tags_df, anns_df = load_data(db)

    # =========================================================================
    # DARK CHARCOAL SIDEBAR NAVIGATION (RelationHub & Pepper CRM Style)
    # =========================================================================
    with st.sidebar:
        st.markdown(
            """
            <div style="display:flex; align-items:center; gap:12px; padding:4px 2px 14px 2px;">
                <div style="width:36px; height:36px; border-radius:10px; background:#D9F938; color:#141619; display:flex; align-items:center; justify-content:center; font-weight:900; font-size:1.15rem;">
                    ⚡
                </div>
                <div>
                    <div style="font-size:1.15rem; font-weight:800; color:#FFFFFF; letter-spacing:-0.02em;">SteamPulse</div>
                    <div style="font-size:0.72rem; color:#94A3B8; font-weight:600;">MARKET INTELLIGENCE OS</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.caption("NAVIGATION MENU")
        active_page = st.radio(
            "Navigation",
            options=[
                "🏠 Executive Overview",
                "🏆 Verified Milestones",
                "📊 Catalog & Inspector",
                "🧭 Subgenre & Synergy Radar",
                "🧪 Concept Simulator",
            ],
            label_visibility="collapsed",
        )

        st.divider()
        st.caption("LIVE TELEMETRY PIPELINE")
        collect_limit = st.number_input(
            "Top Sellers Scope", min_value=20, max_value=100, value=100, step=10
        )
        if st.button("⚡ Sync Steam Telemetry", use_container_width=True, type="primary"):
            pipeline = CollectionPipeline(db=db)
            progress_bar = st.progress(0, text="Syncing Steam Top Sellers & Announcements...")

            def _cb(done: int, total: int, name: str) -> None:
                pct = int((done / max(total, 1)) * 100)
                progress_bar.progress(pct, text=f"[{done}/{total}] {name[:24]}")

            summary = asyncio.run(
                pipeline.collect_top_sellers(limit=int(collect_limit), progress_callback=_cb)
            )
            st.success(
                f"Synced {summary['games_collected']} games & "
                f"{summary['announcements_analyzed']} posts!"
            )
            st.rerun()

        with st.expander("➕ Track Custom Steam AppID"):
            custom_appid = st.number_input(
                "AppID (e.g. 1245620)", min_value=10, value=1245620, step=1
            )
            if st.button("Fetch & Calibrate AppID", use_container_width=True):
                pipeline = CollectionPipeline(db=db)
                with st.spinner(f"Collecting AppID {custom_appid}..."):
                    res = asyncio.run(pipeline.collect_single_app(int(custom_appid)))
                if res:
                    st.success(f"Added {res['name']}!")
                    st.rerun()
                else:
                    st.error("AppID not found.")

        if not games_df.is_empty():
            csv_bytes = games_df.write_csv().encode("utf-8")
            st.download_button(
                "⬇ Download Full CSV Report",
                data=csv_bytes,
                file_name="steampulse_market_report.csv",
                mime="text/csv",
                use_container_width=True,
            )

        st.markdown(
            """
            <div style="margin-top:24px; padding:12px 14px; border-radius:12px; background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.08); display:flex; align-items:center; justify-content:space-between;">
                <div>
                    <div style="font-size:0.80rem; font-weight:700; color:#F8FAFC;">Hybrid ML Engine v2.4</div>
                    <div style="font-size:0.70rem; color:#94A3B8;">Boxleiter + RF + ISteamNews</div>
                </div>
                <span style="width:9px; height:9px; border-radius:50%; background:#D9F938;"></span>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if games_df.is_empty():
        st.warning("Database is empty. Click **⚡ Sync Steam Telemetry** in the sidebar.")
        return

    # Core Catalog Aggregations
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
    median_paid_owners = int(paid_games_df["estimated_owners_p50"].median() or 0)
    median_paid_price = float(paid_games_df["price_usd"].median() or 29.99)
    avg_review_score = float(games_df["review_score_pct"].mean() or 80.0)
    total_net_rev = float(paid_games_df["net_revenue_usd"].sum() or 0.0)

    trends_df = analyzer.analyze_tag_trends(
        games_df, tags_df, min_games=3, subgenres_only=True
    )
    sentiment_segs, quadrant_segs, price_segs = _compute_donut_segments(games_df, trends_df)

    # Top Header Bar across all pages
    render_top_header(
        title=active_page.split(" ", 1)[1] if " " in active_page else active_page,
        subtitle="Hybrid Sales Estimation (Reviews + Live CCU + Official ISteamNews Celebratory Milestones)",
        total_games=games_df.height,
        milestone_posts=milestone_anns.height,
        total_ccu=total_ccu,
    )

    # =========================================================================
    # PAGE 1: EXECUTIVE OVERVIEW (Combines Image 1, 2, 3, 4 Bento Patterns)
    # =========================================================================
    if active_page == "🏠 Executive Overview":
        # Row 1: 4 Hero Sparkline KPI Cards (Image 1 & Image 3)
        render_sparkline_kpi_row(
            total_net_rev=total_net_rev,
            total_owners=total_owners,
            total_ccu=total_ccu,
            milestone_games_count=milestone_games_count,
            total_anns=anns_df.height,
            paid_count=paid_games_df.height,
            f2p_count=f2p_count,
        )

        # Row 2: Pepper CRM Summary + 3 Donut Ring Cards (Image 4)
        render_bento_summary_and_donuts(
            median_paid_owners=median_paid_owners,
            median_paid_price=median_paid_price,
            avg_review_score=avg_review_score,
            sentiment_segments=sentiment_segs,
            quadrant_segments=quadrant_segs,
            price_segments=price_segs,
        )

        # Row 3: Left = RelationHub Dark Progress Cohort Card + Price Distribution | Right = Verified Celebratory Feed
        col_left, col_right = st.columns([1.15, 1.15])

        with col_left:
            brackets_df = analyzer.analyze_price_brackets(games_df)
            cohort_bars: list[tuple[str, float, str]] = []
            for r in brackets_df.to_dicts():
                b_lbl = str(r["price_bracket"]).split(" ")[0]
                med_rev = float(r.get("median_net_revenue_usd") or 0.0)
                cohort_bars.append(
                    (b_lbl, med_rev, f"{format_compact(med_rev, '$')} Med. Net")
                )
            render_dark_cohort_card(
                title="Net Revenue Velocity by Price Tier",
                subtitle="Median studio net revenue across Steam pricing brackets",
                bars=cohort_bars,
            )

        with col_right:
            # Deduplicate milestone feed by (app_id, milestone) for executive clarity
            dedup_feed = []
            seen_ms: set[tuple[int, int]] = set()
            for r in milestone_anns.to_dicts():
                key = (int(r["app_id"]), int(r["extracted_sales_milestone"]))
                if key not in seen_ms:
                    seen_ms.add(key)
                    dedup_feed.append(r)
            render_milestone_feed_list(dedup_feed, limit=8)

        st.write("")

        # Row 4: Image 1 Style Side-by-Side White Chart Cards (Price Distribution + Revenue by Quadrant)
        c_chart1, c_chart2 = st.columns(2)
        with c_chart1:
            paid_pd = paid_games_df.to_pandas()
            fig_dist = px.histogram(
                paid_pd,
                x="price_usd",
                nbins=22,
                color_discrete_sequence=["#0EA5E9"],
                title="Base Launch Price Distribution (Paid Top Sellers)",
                labels={"price_usd": "Launch Price ($ USD)", "count": "Title Count"},
            )
            fig_dist.update_traces(marker_line_color="#FFFFFF", marker_line_width=1.2)
            st.plotly_chart(
                apply_executive_plotly_theme(fig_dist, height=360),
                use_container_width=True,
            )

        with c_chart2:
            if not trends_df.is_empty():
                top_sub_pd = (
                    trends_df.head(10)
                    .to_pandas()
                    .sort_values("median_net_revenue_usd", ascending=True)
                )
                quad_colors = {
                    "Blue Ocean (High Opportunity)": "#10B981",
                    "Consolidated Blockbuster": "#2563EB",
                    "Niche & Loyal": "#F59E0B",
                    "Red Ocean (Crowded)": "#EF4444",
                }
                fig_top_sub = px.bar(
                    top_sub_pd,
                    x="median_net_revenue_usd",
                    y="tag",
                    color="market_quadrant",
                    color_discrete_map=quad_colors,
                    orientation="h",
                    title="Top 10 High-Opportunity Subgenres by Median Net Revenue",
                    labels={
                        "median_net_revenue_usd": "Median Net Revenue ($ USD)",
                        "tag": "",
                        "market_quadrant": "Quadrant",
                    },
                )
                fig_top_sub.update_layout(
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
                )
                st.plotly_chart(
                    apply_executive_plotly_theme(fig_top_sub, height=360),
                    use_container_width=True,
                )

        # Row 5: Top 15 Leaderboard Preview in Rich SaaS Table Format
        render_saas_games_table(
            games_df.sort("net_revenue_usd", descending=True).head(15).to_dicts(),
            table_title="Top 15 Revenue Leaders — Executive Snapshot",
        )

    # =========================================================================
    # PAGE 2: VERIFIED SALES MILESTONES (GROUND TRUTH & CALIBRATION)
    # =========================================================================
    elif active_page == "🏆 Verified Milestones":
        spotlight_targets = [
            1245620,  # ELDEN RING
            2778580,  # Shadow of the Erdtree
            2622380,  # ELDEN RING NIGHTREIGN
            1623730,  # Palworld
            1771300,  # Kingdom Come: Deliverance II
            1203620,  # Enshrouded
            2379780,  # Balatro
            4348910,  # Probably Stolen
        ]
        spotlight_rows = []
        seen_spot: set[tuple[int, int]] = set()
        for r in milestone_anns.to_dicts():
            aid = int(r["app_id"])
            ms_val = int(r["extracted_sales_milestone"])
            if aid in spotlight_targets and (aid, ms_val) not in seen_spot:
                seen_spot.add((aid, ms_val))
                spotlight_rows.append(r)

        render_milestone_spotlight_grid(spotlight_rows)

        col_cal, col_feed = st.columns([1.15, 1.1])
        with col_cal:
            calibrated_df = (
                games_df.filter(
                    pl.col("confirmed_milestone_owners").is_not_null()
                    & (pl.col("confirmed_milestone_owners") <= 45_000_000)
                )
                .sort("confirmed_milestone_owners", descending=False)
                .tail(14)
            )
            if not calibrated_df.is_empty():
                cal_pd = calibrated_df.to_pandas()
                fig_cal = go.Figure()
                fig_cal.add_trace(
                    go.Bar(
                        y=cal_pd["name"],
                        x=cal_pd["confirmed_milestone_owners"],
                        name="Official Announced Milestone",
                        orientation="h",
                        marker_color="#2563EB",
                    )
                )
                fig_cal.add_trace(
                    go.Bar(
                        y=cal_pd["name"],
                        x=cal_pd["estimated_owners_p50"],
                        name="SteamPulse Hybrid Estimate (P50)",
                        orientation="h",
                        marker_color="#10B981",
                    )
                )
                fig_cal.update_layout(
                    title="Model Calibration vs. Official Developer Announcements (Log Scale)",
                    barmode="group",
                    xaxis_type="log",
                    xaxis_title="Confirmed Copies / Players (Log Scale)",
                    yaxis_title="",
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                )
                st.plotly_chart(
                    apply_executive_plotly_theme(fig_cal, height=510),
                    use_container_width=True,
                )

        with col_feed:
            render_milestone_feed_list(milestone_anns.to_dicts(), limit=25)

    # =========================================================================
    # PAGE 3: CATALOG EXPLORER & SINGLE-GAME TELEMETRY INSPECTOR
    # =========================================================================
    elif active_page == "📊 Catalog & Inspector":
        # Image 1 Style Clean Horizontal Filter Strip
        f1, f2, f3, f4 = st.columns([2.0, 1.1, 1.2, 0.9])
        search_query = f1.text_input(
            "🔍 Search Game Title, Studio or Mechanic Tag",
            placeholder="e.g. Elden Ring, FromSoftware, Souls-like, RPG...",
        )
        pricing_filter = f2.selectbox(
            "💵 Business Model",
            options=["All Models", "Paid Games Only", "Free-to-Play Only"],
            index=0,
        )
        sort_by_opt = f3.selectbox(
            "🔃 Sort Leaderboard By",
            options=[
                "Estimated Net Revenue ($)",
                "Estimated Sales (P50)",
                "Live Active Players (CCU)",
                "Steam Top Seller Rank",
                "Total User Reviews",
            ],
            index=0,
        )
        view_mode = f4.selectbox(
            "🎨 Table View",
            options=["Rich SaaS View", "Spreadsheet Grid"],
            index=0,
        )

        filtered_games = games_df
        if pricing_filter == "Paid Games Only":
            filtered_games = filtered_games.filter(~pl.col("is_free") & (pl.col("price_usd") > 0))
        elif pricing_filter == "Free-to-Play Only":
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

        sort_map = {
            "Steam Top Seller Rank": ("top_seller_rank", False),
            "Estimated Sales (P50)": ("estimated_owners_p50", True),
            "Estimated Net Revenue ($)": ("net_revenue_usd", True),
            "Live Active Players (CCU)": ("current_ccu", True),
            "Total User Reviews": ("total_reviews", True),
        }
        s_col, s_desc = sort_map[sort_by_opt]
        filtered_games = filtered_games.sort(s_col, descending=s_desc, nulls_last=True)

        if view_mode == "Rich SaaS View":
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
            for r in games_df.sort("estimated_owners_p50", descending=True).to_dicts()
        }
        selected_label = st.selectbox(
            "Select Title to Inspect Full Telemetry & Official ISteamNews History",
            options=list(game_options.keys()),
        )
        if selected_label:
            sel_appid = game_options[selected_label]
            g_row = games_df.filter(pl.col("app_id") == sel_appid).to_dicts()[0]
            render_single_game_hero_card(g_row)

            game_anns = anns_df.filter(pl.col("app_id") == sel_appid)
            if not game_anns.is_empty():
                st.dataframe(
                    game_anns.select(
                        [
                            pl.col("published_at").cast(pl.Date).alias("Published Date"),
                            pl.col("announcement_type").alias("Category"),
                            pl.col("title").alias("Official Announcement Headline"),
                            pl.col("extracted_sales_milestone").alias("Extracted Milestone"),
                            pl.col("feedlabel").alias("Feed Source"),
                        ]
                    ).to_pandas(),
                    use_container_width=True,
                    hide_index=True,
                    height=280,
                )

    # =========================================================================
    # PAGE 4: SUBGENRE POSITIONING & MECHANIC SYNERGY RADAR
    # =========================================================================
    elif active_page == "🧭 Subgenre & Synergy Radar":
        tc1, tc2 = st.columns([2.2, 1.0])
        subgenres_only = tc1.toggle(
            "🎯 Focus on Specific Subgenres & Mechanics (exclude broad descriptors like 'Singleplayer', '3D', 'Action')",
            value=True,
        )
        min_games_slider = tc2.slider(
            "Minimum Titles per Subgenre", min_value=2, max_value=10, value=3
        )

        sub_trends_df = analyzer.analyze_tag_trends(
            games_df,
            tags_df,
            min_games=int(min_games_slider),
            subgenres_only=bool(subgenres_only),
        )

        if sub_trends_df.is_empty():
            st.info("Not enough subgenres match the current filter.")
        else:
            trends_pd = sub_trends_df.to_pandas()
            top_label_tags = set(trends_pd.head(16)["tag"].tolist())
            trends_pd["chart_label"] = trends_pd["tag"].apply(
                lambda t: t if t in top_label_tags else ""
            )

            quad_colors = {
                "Blue Ocean (High Opportunity)": "#10B981",
                "Consolidated Blockbuster": "#2563EB",
                "Niche & Loyal": "#F59E0B",
                "Red Ocean (Crowded)": "#EF4444",
            }

            fig_quad = px.scatter(
                trends_pd,
                x="game_count",
                y="median_owners",
                size="median_net_revenue_usd",
                color="market_quadrant",
                color_discrete_map=quad_colors,
                hover_name="tag",
                text="chart_label",
                log_y=True,
                size_max=44,
                title="Subgenre Supply vs. Median Copies Sold (Bubble Size = Median Net Revenue USD)",
                labels={
                    "game_count": "Number of Top-Selling Titles (Supply)",
                    "median_owners": "Median Estimated Owners - P50 (Log Scale)",
                    "market_quadrant": "Market Quadrant",
                },
            )
            med_x = float(trends_pd["game_count"].median())
            med_y = float(trends_pd["median_owners"].median())
            fig_quad.add_vline(x=med_x, line_dash="dot", line_color="#94A3B8")
            fig_quad.add_hline(y=med_y, line_dash="dot", line_color="#94A3B8")
            fig_quad.update_traces(textposition="top center", textfont=dict(size=11))
            fig_quad.update_layout(
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
            )
            st.plotly_chart(
                apply_executive_plotly_theme(fig_quad, height=480),
                use_container_width=True,
            )

            bc1, bc2 = st.columns(2)
            with bc1:
                top_rev = (
                    trends_pd.sort_values("median_net_revenue_usd", ascending=False)
                    .head(12)
                    .sort_values("median_net_revenue_usd", ascending=True)
                )
                fig_rev = px.bar(
                    top_rev,
                    x="median_net_revenue_usd",
                    y="tag",
                    color="market_quadrant",
                    color_discrete_map=quad_colors,
                    orientation="h",
                    title="Top 12 Subgenres by Median Net Revenue ($ USD)",
                    labels={"median_net_revenue_usd": "Median Net Revenue ($)", "tag": ""},
                )
                fig_rev.update_layout(showlegend=False)
                st.plotly_chart(
                    apply_executive_plotly_theme(fig_rev, height=410),
                    use_container_width=True,
                )

            with bc2:
                synergy_df = analyzer.analyze_tag_synergies(
                    games_df, tags_df, min_pair_count=max(2, int(min_games_slider) - 1)
                )
                if not synergy_df.is_empty():
                    syn_pd = (
                        synergy_df.to_pandas()
                        .head(12)
                        .sort_values("synergy_lift", ascending=True)
                    )
                    fig_syn = px.bar(
                        syn_pd,
                        x="synergy_lift",
                        y="pair_label",
                        orientation="h",
                        color="pair_median_net_revenue_usd",
                        color_continuous_scale="Blues",
                        hover_data=[
                            "co_occurrence_count",
                            "pair_median_owners",
                            "top_example_games",
                        ],
                        title="Top 12 Mechanic Combinations by Sales Synergy Lift (x)",
                        labels={
                            "synergy_lift": "Sales Multiplier Lift vs. Single Tag (x)",
                            "pair_label": "",
                            "pair_median_net_revenue_usd": "Med. Net Rev ($)",
                        },
                    )
                    st.plotly_chart(
                        apply_executive_plotly_theme(fig_syn, height=410),
                        use_container_width=True,
                    )

    # =========================================================================
    # PAGE 5: NEW GAME CONCEPT MARKET SIMULATOR
    # =========================================================================
    elif active_page == "🧪 Concept Simulator":
        col_cfg, col_out = st.columns([1.0, 2.0])

        available_tags = (
            sorted(tags_df["tag"].unique().to_list())
            if not tags_df.is_empty()
            else ["Action RPG", "Souls-like"]
        )
        default_tags = [
            t
            for t in ["Souls-like", "Action RPG", "Open World", "Co-op"]
            if t in available_tags
        ][:3]
        if not default_tags and available_tags:
            default_tags = available_tags[:2]

        with col_cfg:
            st.markdown(
                """
                <div class="sp-bento-card">
                    <div class="sp-bento-card-title">⚙️ Concept Parameters</div>
                    <div style="font-size:0.78rem; color:#64748B; margin-bottom:8px;">
                        Configure your hypothetical Steam release to project sales percentiles (P25–P90) and net studio revenue.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            sim_tags = st.multiselect(
                "Core Subgenre & Mechanic Tags",
                options=available_tags,
                default=default_tags,
            )
            sim_price = st.number_input(
                "Target Launch Price ($ USD)",
                min_value=4.99,
                max_value=69.99,
                value=29.99,
                step=5.0,
            )
            sim_score = st.slider(
                "Target Steam Review Score (%)", min_value=60, max_value=98, value=86
            )
            sim_updates = st.slider(
                "Planned Major Post-Launch Updates / Year",
                min_value=0,
                max_value=16,
                value=6,
            )

        with col_out:
            if not sim_tags:
                st.info("Select at least one subgenre or mechanic tag to run the simulation.")
            else:
                sim_res = analyzer.simulate_new_game(
                    games_df,
                    tags_df,
                    selected_tags=sim_tags,
                    price_usd=float(sim_price),
                    target_review_score=float(sim_score),
                    planned_updates_per_year=int(sim_updates),
                )
                if sim_res:
                    render_sparkline_kpi_row(
                        total_net_rev=float(sim_res["net_revenue_p50_usd"]),
                        total_owners=int(sim_res["owners_p50"]),
                        total_ccu=int(sim_res["owners_p75"]),
                        milestone_games_count=int(sim_res["comparable_count"]),
                        total_anns=len(sim_res.get("recommended_complementary_tags") or []),
                        paid_count=int(sim_res["comparable_count"]),
                        f2p_count=0,
                    )

                    # Percentile bar chart
                    p_df = pl.DataFrame(
                        {
                            "Scenario": [
                                "Conservative (P25)",
                                "Expected Median (P50)",
                                "Strong Hit (P75)",
                                "Breakout Hit (P90)",
                            ],
                            "Net Revenue ($ USD)": [
                                sim_res["net_revenue_p25_usd"],
                                sim_res["net_revenue_p50_usd"],
                                sim_res["net_revenue_p75_usd"],
                                sim_res["net_revenue_p90_usd"],
                            ],
                            "Estimated Copies": [
                                sim_res["owners_p25"],
                                sim_res["owners_p50"],
                                sim_res["owners_p75"],
                                sim_res["owners_p90"],
                            ],
                        }
                    ).to_pandas()
                    fig_sim = px.bar(
                        p_df,
                        x="Scenario",
                        y="Net Revenue ($ USD)",
                        text_auto=".2s",
                        color="Scenario",
                        color_discrete_sequence=["#94A3B8", "#2563EB", "#10B981", "#8B5CF6"],
                        title=f"Projected Net Developer Revenue across {sim_res['comparable_count']} Comparable Titles",
                    )
                    fig_sim.update_layout(showlegend=False)
                    st.plotly_chart(
                        apply_executive_plotly_theme(fig_sim, height=340),
                        use_container_width=True,
                    )

                    if sim_res.get("top_comparables"):
                        comp_ids = [int(c["app_id"]) for c in sim_res["top_comparables"]]
                        comp_rows = (
                            games_df.filter(pl.col("app_id").is_in(comp_ids))
                            .sort("estimated_owners_p50", descending=True)
                            .to_dicts()
                        )
                        render_saas_games_table(
                            comp_rows,
                            table_title="Closest Comparable Steam Releases",
                        )


if __name__ == "__main__":
    main()
