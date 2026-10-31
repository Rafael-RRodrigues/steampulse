"""Redesigned Streamlit + Plotly Market Intelligence Dashboard for SteamPulse."""

from __future__ import annotations

import asyncio

import plotly.express as px
import plotly.graph_objects as go
import polars as pl
import streamlit as st

from steampulse.analytics.trend_analyzer import MarketTrendAnalyzer
from steampulse.collectors.pipeline import CollectionPipeline
from steampulse.storage.db import SteamPulseDB

st.set_page_config(
    page_title="SteamPulse — Game Market Intelligence",
    page_icon="🎮",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Clean, modern executive dashboard CSS styling
st.markdown(
    """
    <style>
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2rem;
        max-width: 1440px;
    }
    div[data-testid="stMetric"] {
        background: rgba(28, 36, 52, 0.55);
        border: 1px solid rgba(120, 145, 180, 0.22);
        border-radius: 10px;
        padding: 14px 18px;
    }
    .milestone-card {
        background: linear-gradient(135deg, rgba(23, 32, 48, 0.92), rgba(32, 45, 68, 0.78));
        border: 1px solid rgba(99, 179, 237, 0.28);
        border-left: 4px solid #38BDF8;
        border-radius: 10px;
        padding: 14px 16px;
        margin-bottom: 12px;
    }
    .milestone-game {
        font-size: 0.85rem;
        color: #94A3B8;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        font-weight: 600;
    }
    .milestone-number {
        font-size: 1.55rem;
        font-weight: 800;
        color: #F8FAFC;
        margin: 2px 0;
    }
    .milestone-post {
        font-size: 0.86rem;
        color: #38BDF8;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .quadrant-legend {
        background: rgba(28, 36, 52, 0.45);
        border: 1px solid rgba(120, 145, 180, 0.18);
        border-radius: 8px;
        padding: 10px 16px;
        font-size: 0.88rem;
        margin-bottom: 12px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def get_db() -> SteamPulseDB:
    return SteamPulseDB()


def load_data(db: SteamPulseDB) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    return (
        db.fetch_enriched_games_df(),
        db.fetch_tags_df(),
        db.fetch_announcements_df(),
    )


def _format_compact(num: float | int | None, prefix: str = "") -> str:
    """Format large numbers compactly (e.g. 30.5M, $588.6M, 500K)."""
    if num is None:
        return "—"
    val = float(num)
    if abs(val) >= 1_000_000:
        return f"{prefix}{val / 1_000_000:.1f}M"
    if abs(val) >= 1_000:
        return f"{prefix}{val / 1_000:.0f}K"
    return f"{prefix}{val:,.0f}"


def main() -> None:
    db = get_db()
    analyzer = MarketTrendAnalyzer()

    # Sidebar Controls
    with st.sidebar:
        st.markdown("### 🎮 SteamPulse Engine")
        st.caption("High-Confidence Steam Market & Milestone Intelligence")
        st.divider()

        st.markdown("#### 🔄 Live Data Acquisition")
        collect_limit = st.number_input(
            "Top Sellers Count", min_value=20, max_value=100, value=100, step=10
        )
        if st.button("🚀 Refresh Top Sellers & Milestones", use_container_width=True, type="primary"):
            pipeline = CollectionPipeline(db=db)
            progress_bar = st.progress(0, text="Collecting Steam Top Sellers & Announcements...")

            def _cb(done: int, total: int, name: str) -> None:
                pct = int((done / max(total, 1)) * 100)
                progress_bar.progress(pct, text=f"[{done}/{total}] {name[:26]}")

            summary = asyncio.run(
                pipeline.collect_top_sellers(limit=int(collect_limit), progress_callback=_cb)
            )
            st.success(
                f"Updated {summary['games_collected']} games & "
                f"{summary['announcements_analyzed']} announcements!"
            )
            st.rerun()

        st.divider()
        st.markdown("#### ➕ Add Specific Steam Game")
        custom_appid = st.number_input(
            "Steam AppID (e.g. 1245620 = Elden Ring)", min_value=10, value=1245620, step=1
        )
        if st.button("Fetch & Analyze AppID", use_container_width=True):
            pipeline = CollectionPipeline(db=db)
            with st.spinner(f"Fetching AppID {custom_appid}..."):
                res = asyncio.run(pipeline.collect_single_app(int(custom_appid)))
            if res:
                st.success(f"Added {res['name']}!")
                st.rerun()
            else:
                st.error("AppID not found.")

    games_df, tags_df, anns_df = load_data(db)

    if games_df.is_empty():
        st.warning("Database is empty. Click **Refresh Top Sellers & Milestones** in the sidebar.")
        return

    # Header & Executive KPI Row
    st.markdown("## 🎮 SteamPulse — Market Intelligence & Verified Sales Analytics")
    paid_games_df = games_df.filter(~pl.col("is_free"))
    milestone_games_count = games_df.filter(pl.col("confirmed_milestone_owners").is_not_null()).height
    total_ccu = int(games_df["current_ccu"].sum() or 0)
    median_paid_owners = int(paid_games_df["estimated_owners_p50"].median() or 0)
    total_net_rev = float(paid_games_df["net_revenue_usd"].sum() or 0.0)

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Catalog Analyzed", f"{games_df.height} Titles", f"{paid_games_df.height} Paid / {games_df.height - paid_games_df.height} F2P")
    k2.metric("Verified Milestone Games", f"{milestone_games_count} Titles", f"From {anns_df.height:,} Official Posts")
    k3.metric("Live Concurrent Players", _format_compact(total_ccu), "Real-time Steam CCU")
    k4.metric("Median Sales (Paid Games)", _format_compact(median_paid_owners), "Hybrid P50 Estimate")
    k5.metric("Est. Catalog Net Revenue", _format_compact(total_net_rev, "$"), "After VAT, Refunds & Valve Cut")

    st.write("")

    tab_milestones, tab_catalog, tab_trends, tab_sim = st.tabs(
        [
            "🏆 1. Verified Sales Milestones (Ground Truth)",
            "📊 2. Top Sellers Explorer & Game Inspector",
            "🧭 3. Genre Trends & Mechanic Synergies",
            "🧪 4. New Game Market Simulator",
        ]
    )

    # =========================================================================
    # TAB 1: VERIFIED SALES MILESTONES (GROUND TRUTH & CALIBRATION)
    # =========================================================================
    with tab_milestones:
        st.markdown(
            "### 🎉 Celebratory Sales & Player Milestones Extracted from Official Steam Posts"
        )
        st.caption(
            "Automatically extracted from untruncated `ISteamNews` developer announcements "
            "(including thematic lore nouns like *Tarnished*, *Nightfarers*, *Flameborn*, *Shopkeepers*)."
        )

        # Spotlight Cards for Key Flagship Milestones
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

        # Deduplicate per (app_id, title) for clean display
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

        if spotlight_rows:
            cols = st.columns(4)
            for idx, item in enumerate(spotlight_rows[:8]):
                kind_badge = (
                    "DLC Expansion"
                    if item["extracted_milestone_kind"] == "dlc_milestone"
                    else (
                        "Copies Sold"
                        if item["extracted_milestone_kind"] == "copies_sold"
                        else "Players Reached"
                    )
                )
                date_str = str(item.get("published_at") or "")[:10]
                with cols[idx % 4]:
                    st.markdown(
                        f"""
                        <div class="milestone-card">
                            <div class="milestone-game">{item['name']} • {kind_badge}</div>
                            <div class="milestone-number">{int(item['extracted_sales_milestone']):,}</div>
                            <div class="milestone-post" title="{item['title']}">📢 "{item['title']}" ({date_str})</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

        st.write("")
        col_chart, col_table = st.columns([1.1, 1.2])

        with col_chart:
            st.markdown("#### 🎯 Model Calibration vs. Official Developer Announcements")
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
                        marker_color="#38BDF8",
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
                    barmode="group",
                    xaxis_type="log",
                    xaxis_title="Copies / Players (Log Scale)",
                    yaxis_title="",
                    height=500,
                    margin=dict(l=10, r=10, t=20, b=20),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                )
                st.plotly_chart(fig_cal, use_container_width=True)

        with col_table:
            st.markdown("#### 📜 Complete Log of Verified Celebratory Posts")
            if not milestone_anns.is_empty():
                clean_ms_pd = milestone_anns.select(
                    [
                        pl.col("name").alias("Game"),
                        pl.col("extracted_sales_milestone").alias("Milestone"),
                        pl.col("extracted_milestone_kind").alias("Category"),
                        pl.col("title").alias("Official Post Title"),
                        pl.col("published_at").cast(pl.Date).alias("Date"),
                    ]
                ).to_pandas()
                st.dataframe(
                    clean_ms_pd,
                    use_container_width=True,
                    hide_index=True,
                    height=500,
                    column_config={
                        "Milestone": st.column_config.NumberColumn(
                            "Confirmed Milestone", format="%d"
                        ),
                        "Category": st.column_config.TextColumn("Type"),
                        "Official Post Title": st.column_config.TextColumn(
                            "Official Announcement Headline", width="large"
                        ),
                    },
                )

    # =========================================================================
    # TAB 2: TOP SELLERS EXPLORER & GAME INSPECTOR
    # =========================================================================
    with tab_catalog:
        st.markdown("### 📊 Steam Top Sellers & Revenue Leaderboard")

        # Clean Filter Bar
        f1, f2, f3 = st.columns([2, 1.2, 1.2])
        search_query = f1.text_input(
            "🔍 Filter by Game Title or Tag", placeholder="e.g. Elden Ring, RPG, Roguelike..."
        )
        pricing_filter = f2.selectbox(
            "💵 Business Model",
            options=["All Games", "Paid Games Only", "Free-to-Play Only"],
            index=0,
        )
        sort_by_opt = f3.selectbox(
            "🔃 Sort By",
            options=[
                "Steam Top Seller Rank",
                "Estimated Sales (P50)",
                "Estimated Net Revenue ($)",
                "Live Active Players (CCU)",
                "Total User Reviews",
            ],
            index=0,
        )

        filtered_games = games_df
        if pricing_filter == "Paid Games Only":
            filtered_games = filtered_games.filter(~pl.col("is_free"))
        elif pricing_filter == "Free-to-Play Only":
            filtered_games = filtered_games.filter(pl.col("is_free"))

        if search_query.strip():
            q_low = search_query.strip().lower()
            filtered_games = filtered_games.filter(
                pl.col("name").str.to_lowercase().str.contains(q_low, literal=True)
                | pl.col("top_tags").fill_null("").str.to_lowercase().str.contains(q_low, literal=True)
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

        # Clean formatted table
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

        st.dataframe(
            table_pd,
            use_container_width=True,
            hide_index=True,
            height=420,
            column_config={
                "Rank": st.column_config.NumberColumn("Rank", format="#%d", width="small"),
                "Game": st.column_config.TextColumn("Game Title", width="medium"),
                "Year": st.column_config.NumberColumn("Year", format="%d", width="small"),
                "Price": st.column_config.NumberColumn("Price", format="$%.2f", width="small"),
                "Reviews": st.column_config.NumberColumn("Global Reviews", format="%d"),
                "Positive %": st.column_config.ProgressColumn(
                    "Review Score", format="%.1f%%", min_value=0, max_value=100
                ),
                "Live CCU": st.column_config.NumberColumn("Live CCU", format="%d"),
                "Est. Owners (P50)": st.column_config.NumberColumn(
                    "Est. Sales (P50)", format="%d"
                ),
                "Official Milestone": st.column_config.NumberColumn(
                    "Confirmed Milestone", format="%d"
                ),
                "Est. Net Revenue": st.column_config.NumberColumn(
                    "Net Revenue (USD)", format="$%d"
                ),
                "Core Tags": st.column_config.TextColumn("Top Tags", width="large"),
            },
        )

        st.divider()
        st.markdown("### 🔎 Single-Game Telemetry & Official Announcement Inspector")
        game_options = {
            f"{r['name']} ({r.get('release_year') or 'N/A'}) — {_format_compact(r.get('estimated_owners_p50'))} est. owners": int(
                r["app_id"]
            )
            for r in games_df.sort("estimated_owners_p50", descending=True).to_dicts()
        }
        selected_label = st.selectbox(
            "Choose a Game to Inspect Telemetry & Announcements",
            options=list(game_options.keys()),
        )
        if selected_label:
            sel_appid = game_options[selected_label]
            g_row = games_df.filter(pl.col("app_id") == sel_appid).to_dicts()[0]

            ic1, ic2, ic3, ic4 = st.columns(4)
            ic1.metric(
                "Estimated Sales (P50)",
                f"{int(g_row.get('estimated_owners_p50') or 0):,}",
                f"Range: {_format_compact(g_row.get('estimated_owners_p10'))} – {_format_compact(g_row.get('estimated_owners_p90'))}",
            )
            ic2.metric(
                "Confirmed Official Milestone",
                _format_compact(g_row.get("confirmed_milestone_owners"))
                if g_row.get("confirmed_milestone_owners")
                else "No Milestone Post",
                g_row.get("milestone_headline") or "Calibrated via Reviews + CCU",
            )
            ic3.metric(
                "Estimated Net Revenue",
                _format_compact(g_row.get("net_revenue_usd"), "$"),
                f"Gross: {_format_compact(g_row.get('gross_revenue_usd'), '$')}",
            )
            ic4.metric(
                "Live Active Players (CCU)",
                f"{int(g_row.get('current_ccu') or 0):,}",
                f"Global Reviews: {int(g_row.get('total_reviews') or 0):,} ({float(g_row.get('review_score_pct') or 0):.1f}%)",
            )

            game_anns = anns_df.filter(pl.col("app_id") == sel_appid)
            if not game_anns.is_empty():
                st.dataframe(
                    game_anns.select(
                        [
                            pl.col("published_at").cast(pl.Date).alias("Date"),
                            pl.col("announcement_type").alias("Category"),
                            pl.col("title").alias("Announcement Title"),
                            pl.col("extracted_sales_milestone").alias("Extracted Milestone"),
                            pl.col("feedlabel").alias("Source"),
                        ]
                    ).to_pandas(),
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "Extracted Milestone": st.column_config.NumberColumn(
                            "Extracted Milestone", format="%d"
                        ),
                        "Announcement Title": st.column_config.TextColumn(
                            "Announcement Title", width="large"
                        ),
                    },
                )

    # =========================================================================
    # TAB 3: GENRE TRENDS & MECHANIC SYNERGIES
    # =========================================================================
    with tab_trends:
        st.markdown("### 🧭 Subgenre & Mechanic Positioning Radar")

        tc1, tc2 = st.columns([2, 1])
        subgenres_only = tc1.toggle(
            "🎯 Focus on Specific Subgenres & Mechanics (hides broad descriptors like 'Singleplayer', '3D', 'Violent')",
            value=True,
        )
        min_games_slider = tc2.slider(
            "Minimum Games per Subgenre", min_value=2, max_value=10, value=3
        )

        trends_df = analyzer.analyze_tag_trends(
            games_df,
            tags_df,
            min_games=int(min_games_slider),
            subgenres_only=bool(subgenres_only),
        )

        if trends_df.is_empty():
            st.info("Not enough subgenres match the filter criteria.")
        else:
            st.markdown(
                """
                <div class="quadrant-legend">
                    🟢 <b>Blue Ocean (High Opportunity):</b> High median sales & strong hit-rate without excessive crowding &nbsp;|&nbsp;
                    🔵 <b>Consolidated Blockbuster:</b> High volume of major hits, fierce AAA/AA competition &nbsp;|&nbsp;
                    🟠 <b>Niche & Loyal:</b> Specialized audience with steady returns &nbsp;|&nbsp;
                    🔴 <b>Red Ocean (Crowded):</b> High supply relative to lower median sales
                </div>
                """,
                unsafe_allow_html=True,
            )

            trends_pd = trends_df.to_pandas()
            # Only label the top 16 subgenres on the chart so text never overlaps
            top_label_tags = set(trends_pd.head(16)["tag"].tolist())
            trends_pd["chart_label"] = trends_pd["tag"].apply(
                lambda t: t if t in top_label_tags else ""
            )

            quad_colors = {
                "Blue Ocean (High Opportunity)": "#10B981",
                "Consolidated Blockbuster": "#3B82F6",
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
                size_max=42,
                hover_data={
                    "chart_label": False,
                    "game_count": True,
                    "median_owners": ":,",
                    "median_net_revenue_usd": ":$,.0f",
                    "avg_current_ccu": ":,",
                    "blue_ocean_score": True,
                },
                labels={
                    "game_count": "Number of Top-Selling Games with Subgenre (Supply)",
                    "median_owners": "Median Estimated Owners - P50 (Log Scale)",
                    "market_quadrant": "Market Quadrant",
                },
                title="Subgenre Supply vs. Median Sales (Bubble Size = Median Net Revenue USD)",
            )
            med_x = float(trends_pd["game_count"].median())
            med_y = float(trends_pd["median_owners"].median())
            fig_quad.add_vline(x=med_x, line_dash="dot", line_color="rgba(148,163,184,0.4)")
            fig_quad.add_hline(y=med_y, line_dash="dot", line_color="rgba(148,163,184,0.4)")
            fig_quad.update_traces(textposition="top center", textfont=dict(size=11))
            fig_quad.update_layout(
                height=500,
                margin=dict(l=10, r=10, t=40, b=10),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            )
            st.plotly_chart(fig_quad, use_container_width=True)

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
                    title="Top 12 Subgenres by Median Net Revenue (USD)",
                    labels={
                        "median_net_revenue_usd": "Median Net Revenue ($ USD)",
                        "tag": "",
                    },
                )
                fig_rev.update_layout(height=400, showlegend=False, margin=dict(l=10, r=10, t=40, b=10))
                st.plotly_chart(fig_rev, use_container_width=True)

            with bc2:
                synergy_df = analyzer.analyze_tag_synergies(
                    games_df, tags_df, min_pair_count=max(2, int(min_games_slider) - 1)
                )
                if not synergy_df.is_empty():
                    syn_pd = synergy_df.to_pandas().head(12).sort_values("synergy_lift", ascending=True)
                    fig_syn = px.bar(
                        syn_pd,
                        x="synergy_lift",
                        y="pair_label",
                        orientation="h",
                        color="pair_median_net_revenue_usd",
                        color_continuous_scale="Tealgrn",
                        hover_data=["co_occurrence_count", "pair_median_owners", "top_example_games"],
                        title="Top 12 Mechanic Combinations by Sales Synergy Lift (x)",
                        labels={
                            "synergy_lift": "Sales Multiplier Lift vs. Single Tag (x)",
                            "pair_label": "",
                            "pair_median_net_revenue_usd": "Med. Net Rev ($)",
                        },
                    )
                    fig_syn.update_layout(height=400, margin=dict(l=10, r=10, t=40, b=10))
                    st.plotly_chart(fig_syn, use_container_width=True)

            st.markdown("#### 📋 Subgenre Metrics Summary")
            clean_trends_pd = trends_df.select(
                [
                    pl.col("tag").alias("Subgenre / Tag"),
                    pl.col("market_quadrant").alias("Quadrant"),
                    pl.col("blue_ocean_score").alias("Opportunity Score"),
                    pl.col("game_count").alias("Games"),
                    pl.col("median_owners").alias("Median Sales (P50)"),
                    pl.col("median_net_revenue_usd").alias("Median Net Revenue"),
                    pl.col("avg_current_ccu").alias("Avg Live CCU"),
                    pl.col("median_price_usd").alias("Median Price"),
                    pl.col("median_review_score").alias("Median Score %"),
                ]
            ).to_pandas()
            st.dataframe(
                clean_trends_pd,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Opportunity Score": st.column_config.ProgressColumn(
                        "Opportunity Score", format="%.1f", min_value=0, max_value=100
                    ),
                    "Median Sales (P50)": st.column_config.NumberColumn("Median Sales", format="%d"),
                    "Median Net Revenue": st.column_config.NumberColumn(
                        "Median Net Revenue", format="$%d"
                    ),
                    "Avg Live CCU": st.column_config.NumberColumn("Avg Live CCU", format="%d"),
                    "Median Price": st.column_config.NumberColumn("Median Price", format="$%.2f"),
                    "Median Score %": st.column_config.NumberColumn("Median Review %", format="%.1f%%"),
                },
            )

            st.divider()
            st.markdown("#### 💵 Price Bracket & Revenue Elasticity Breakdown")
            brackets_df = analyzer.analyze_price_brackets(games_df)
            if not brackets_df.is_empty():
                b_pd = brackets_df.to_pandas()
                pb1, pb2 = st.columns([1.1, 1.2])
                with pb1:
                    fig_pb = px.bar(
                        b_pd,
                        x="price_bracket",
                        y="median_net_revenue_usd",
                        color="median_owners",
                        color_continuous_scale="Blues",
                        title="Median Net Developer Revenue by Price Bracket (USD)",
                        labels={
                            "price_bracket": "Price Tier",
                            "median_net_revenue_usd": "Median Net Revenue ($)",
                            "median_owners": "Median Sales",
                        },
                    )
                    fig_pb.update_layout(height=340, margin=dict(l=10, r=10, t=40, b=10))
                    st.plotly_chart(fig_pb, use_container_width=True)
                with pb2:
                    st.dataframe(
                        brackets_df.select(
                            [
                                pl.col("price_bracket").alias("Price Tier"),
                                pl.col("game_count").alias("Games"),
                                pl.col("median_owners").alias("Median Sales (P50)"),
                                pl.col("median_net_revenue_usd").alias("Median Net Revenue"),
                                pl.col("median_playtime_hours").alias("Median Playtime (h)"),
                                pl.col("median_review_score").alias("Median Review %"),
                            ]
                        ).to_pandas(),
                        use_container_width=True,
                        hide_index=True,
                        column_config={
                            "Median Sales (P50)": st.column_config.NumberColumn(
                                "Median Sales", format="%d"
                            ),
                            "Median Net Revenue": st.column_config.NumberColumn(
                                "Median Net Revenue", format="$%d"
                            ),
                            "Median Playtime (h)": st.column_config.NumberColumn(
                                "Median Playtime", format="%.1f h"
                            ),
                            "Median Review %": st.column_config.NumberColumn(
                                "Median Score", format="%.1f%%"
                            ),
                        },
                    )

    # =========================================================================
    # TAB 4: NEW GAME MARKET SIMULATOR
    # =========================================================================
    with tab_sim:
        st.markdown("### 🧪 New Game Concept Market Simulator")
        col_cfg, col_out = st.columns([1, 1.8])

        available_tags = (
            sorted(tags_df["tag"].unique().to_list()) if not tags_df.is_empty() else ["Action RPG", "Souls-like"]
        )
        default_tags = [
            t for t in ["Souls-like", "Action RPG", "Open World", "Co-op"] if t in available_tags
        ][:3]
        if not default_tags and available_tags:
            default_tags = available_tags[:2]

        with col_cfg:
            st.markdown("#### ⚙️ Concept Parameters")
            sim_tags = st.multiselect(
                "Select Core Subgenre & Mechanic Tags",
                options=available_tags,
                default=default_tags,
            )
            sim_price = st.number_input(
                "Target Launch Price (USD)", min_value=4.99, max_value=69.99, value=29.99, step=5.0
            )
            sim_score = st.slider(
                "Expected Review Score (%)", min_value=60, max_value=98, value=86
            )
            sim_updates = st.slider(
                "Planned Major Content Updates / Year", min_value=0, max_value=16, value=6
            )

        with col_out:
            if not sim_tags:
                st.info("Select at least one tag on the left to run the market simulation.")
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
                    st.markdown(
                        f"#### 📈 Projected Performance (Based on {sim_res['comparable_count']} Comparable Titles)"
                    )
                    sm1, sm2, sm3, sm4 = st.columns(4)
                    sm1.metric(
                        "Conservative (P25)",
                        _format_compact(sim_res["owners_p25"]) + " copies",
                        _format_compact(sim_res["net_revenue_p25_usd"], "$") + " Net",
                    )
                    sm2.metric(
                        "Expected Median (P50)",
                        _format_compact(sim_res["owners_p50"]) + " copies",
                        _format_compact(sim_res["net_revenue_p50_usd"], "$") + " Net",
                    )
                    sm3.metric(
                        "Strong Hit (P75)",
                        _format_compact(sim_res["owners_p75"]) + " copies",
                        _format_compact(sim_res["net_revenue_p75_usd"], "$") + " Net",
                    )
                    sm4.metric(
                        "Breakout Hit (P90)",
                        _format_compact(sim_res["owners_p90"]) + " copies",
                        _format_compact(sim_res["net_revenue_p90_usd"], "$") + " Net",
                    )

                    if sim_res["recommended_complementary_tags"]:
                        st.markdown("##### 💡 Recommended Complementary Mechanics (Highest Synergy Lift)")
                        rec_pd = pl.DataFrame(sim_res["recommended_complementary_tags"]).select(
                            [
                                pl.col("tag").alias("Suggested Tag"),
                                pl.col("paired_with").alias("Synergizes With"),
                                pl.col("synergy_lift").alias("Sales Lift (x)"),
                                pl.col("pair_median_owners").alias("Pair Median Sales"),
                            ]
                        ).to_pandas()
                        st.dataframe(
                            rec_pd,
                            use_container_width=True,
                            hide_index=True,
                            column_config={
                                "Sales Lift (x)": st.column_config.NumberColumn(
                                    "Sales Lift", format="%.2fx"
                                ),
                                "Pair Median Sales": st.column_config.NumberColumn(
                                    "Pair Median Sales", format="%d"
                                ),
                            },
                        )

                    if sim_res["top_comparable_games"]:
                        st.markdown("##### 🎯 Closest Comparable Benchmarks")
                        comp_pd = pl.DataFrame(sim_res["top_comparable_games"]).select(
                            [
                                pl.col("name").alias("Game"),
                                pl.col("matching_tags_count").alias("Matching Tags"),
                                pl.col("price_usd").alias("Price"),
                                pl.col("estimated_owners_p50").alias("Est. Sales (P50)"),
                                pl.col("net_revenue_usd").alias("Net Revenue"),
                            ]
                        ).to_pandas()
                        st.dataframe(
                            comp_pd,
                            use_container_width=True,
                            hide_index=True,
                            column_config={
                                "Price": st.column_config.NumberColumn("Price", format="$%.2f"),
                                "Est. Sales (P50)": st.column_config.NumberColumn(
                                    "Est. Sales (P50)", format="%d"
                                ),
                                "Net Revenue": st.column_config.NumberColumn(
                                    "Net Revenue", format="$%d"
                                ),
                            },
                        )


if __name__ == "__main__":
    main()
