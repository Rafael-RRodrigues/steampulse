"""Streamlit + Plotly Interactive Dashboard for SteamPulse Market Intelligence."""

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


@st.cache_resource
def get_db() -> SteamPulseDB:
    return SteamPulseDB()


def load_data(db: SteamPulseDB) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    return (
        db.fetch_enriched_games_df(),
        db.fetch_tags_df(),
        db.fetch_announcements_df(),
    )


def main() -> None:
    db = get_db()
    analyzer = MarketTrendAnalyzer()

    st.title("🎮 SteamPulse — Steam Market Intelligence & Sales Estimator")
    st.caption(
        "Hybrid Sales & Revenue Estimation (Reviews + Live CCU + Playtime + Developer Announcements) "
        "& Genre Saturation / Blue Ocean Trend Analysis"
    )

    # Sidebar Controls
    with st.sidebar:
        st.header("⚡ Data Pipeline Controls")
        collect_limit = st.number_input(
            "Top Sellers Count", min_value=10, max_value=100, value=100, step=10
        )
        if st.button("🔄 Collect Steam Top Sellers", use_container_width=True, type="primary"):
            pipeline = CollectionPipeline(db=db)
            progress_bar = st.progress(0, text="Collecting Steam Top Sellers...")

            def _cb(done: int, total: int, name: str) -> None:
                pct = int((done / max(total, 1)) * 100)
                progress_bar.progress(pct, text=f"[{done}/{total}] {name[:28]}")

            summary = asyncio.run(
                pipeline.collect_top_sellers(limit=int(collect_limit), progress_callback=_cb)
            )
            st.success(
                f"Collected {summary['games_collected']} games, "
                f"{summary['tags_stored']} tags, and {summary['announcements_analyzed']} announcements!"
            )
            st.rerun()

        st.divider()
        st.subheader("🔎 Add Game by Steam AppID")
        custom_appid = st.number_input("Steam AppID", min_value=10, value=1145360, step=1)
        if st.button("➕ Fetch & Analyze AppID", use_container_width=True):
            pipeline = CollectionPipeline(db=db)
            with st.spinner(f"Fetching AppID {custom_appid} from Steam & SteamSpy..."):
                res = asyncio.run(pipeline.collect_single_app(int(custom_appid)))
            if res:
                st.success(f"Added {res['name']}!")
                st.rerun()
            else:
                st.error("Could not fetch AppID details.")

        st.divider()
        st.subheader("🎛️ Analytical Filters")
        min_tag_games = st.slider("Min. Games per Tag", min_value=2, max_value=15, value=3)

    games_df, tags_df, anns_df = load_data(db)

    if games_df.is_empty():
        st.warning(
            "No games found in the local DuckDB database yet. "
            "Click **Collect Steam Top Sellers** in the sidebar or run `steampulse collect`."
        )
        return

    # Top-level KPI Metrics
    total_games = games_df.height
    total_ccu = int(games_df["current_ccu"].sum() or 0)
    median_owners = int(games_df["estimated_owners_p50"].median() or 0)
    total_net_rev = float(games_df["net_revenue_usd"].sum() or 0.0)
    total_anns = anns_df.height

    kpi1, kpi2, kpi3, kpi4, kpi5 = st.columns(5)
    kpi1.metric("Games Analyzed", f"{total_games:,}")
    kpi2.metric("Live Active Players (CCU)", f"{total_ccu:,}")
    kpi3.metric("Median Est. Owners (P50)", f"{median_owners:,}")
    kpi4.metric("Est. Catalog Net Revenue", f"${total_net_rev / 1e6:,.1f}M")
    kpi5.metric("Dev Announcements Parsed", f"{total_anns:,}")

    tab_trends, tab_synergy, tab_games, tab_sim = st.tabs(
        [
            "🧭 1. Genre & Tag Trend Radar",
            "🔗 2. Mechanic & Tag Synergies",
            "🏆 3. Top Sellers & Dev Announcements",
            "🧪 4. Market Potential Simulator",
        ]
    )

    # TAB 1: Genre & Tag Trend Radar
    with tab_trends:
        st.subheader("Market Quadrants: Supply Saturation vs. Median Demand")
        trends_df = analyzer.analyze_tag_trends(games_df, tags_df, min_games=int(min_tag_games))

        if trends_df.is_empty():
            st.info("Not enough tag associations for the selected filter threshold.")
        else:
            trends_pd = trends_df.to_pandas()

            quad_colors = {
                "Blue Ocean (High Opportunity)": "#00CC96",
                "Consolidated Blockbuster": "#636EFA",
                "Niche & Loyal": "#FFA15A",
                "Red Ocean (Crowded)": "#EF553B",
            }

            fig_quad = px.scatter(
                trends_pd,
                x="game_count",
                y="median_owners",
                size="total_net_revenue_usd",
                color="market_quadrant",
                color_discrete_map=quad_colors,
                hover_name="tag",
                text="tag",
                log_y=True,
                size_max=48,
                hover_data={
                    "game_count": True,
                    "median_owners": ":,",
                    "median_net_revenue_usd": ":$,.0f",
                    "hit_rate_100k_pct": True,
                    "blue_ocean_score": True,
                    "avg_current_ccu": ":,",
                },
                labels={
                    "game_count": "Number of Top-Selling Games with Tag (Supply Presence)",
                    "median_owners": "Median Estimated Owners - P50 (Log Scale)",
                    "market_quadrant": "Market Quadrant",
                },
                title="Genre & Subgenre Positioning Matrix (Bubble Size = Total Net Revenue USD)",
            )
            fig_quad.update_traces(textposition="top center")
            fig_quad.update_layout(height=540)
            st.plotly_chart(fig_quad, use_container_width=True)

            col_l, col_r = st.columns(2)
            with col_l:
                top_opp = trends_pd.head(15).sort_values("blue_ocean_score", ascending=True)
                fig_opp = px.bar(
                    top_opp,
                    x="blue_ocean_score",
                    y="tag",
                    color="market_quadrant",
                    color_discrete_map=quad_colors,
                    orientation="h",
                    title="Top 15 Tags by Blue Ocean Opportunity Score",
                    labels={"blue_ocean_score": "Blue Ocean Score (0-100)", "tag": "Tag"},
                )
                fig_opp.update_layout(height=440, showlegend=False)
                st.plotly_chart(fig_opp, use_container_width=True)

            with col_r:
                top_rev = (
                    trends_pd.sort_values("median_net_revenue_usd", ascending=False)
                    .head(15)
                    .sort_values("median_net_revenue_usd", ascending=True)
                )
                fig_rev = px.bar(
                    top_rev,
                    x="median_net_revenue_usd",
                    y="tag",
                    color="hit_rate_100k_pct",
                    color_continuous_scale="Viridis",
                    orientation="h",
                    title="Top 15 Tags by Median Net Developer Revenue (USD)",
                    labels={
                        "median_net_revenue_usd": "Median Net Revenue (USD)",
                        "tag": "Tag",
                        "hit_rate_100k_pct": "Hit Rate %",
                    },
                )
                fig_rev.update_layout(height=440)
                st.plotly_chart(fig_rev, use_container_width=True)

            st.subheader("📈 Release Cohort & Temporal Trends by Tag")
            all_tag_names = trends_df["tag"].to_list()
            selected_trend_tags = st.multiselect(
                "Select Tags to Compare Across Release Years",
                options=all_tag_names,
                default=all_tag_names[:5],
            )
            if selected_trend_tags:
                yearly_df = analyzer.analyze_yearly_trends(
                    games_df, tags_df, selected_tags=selected_trend_tags
                )
                if not yearly_df.is_empty():
                    fig_yr = px.line(
                        yearly_df.to_pandas(),
                        x="release_year",
                        y="median_owners",
                        color="tag",
                        markers=True,
                        title="Median Estimated Owners by Release Year Cohort",
                        labels={
                            "release_year": "Release Year",
                            "median_owners": "Median Estimated Owners (P50)",
                            "tag": "Tag",
                        },
                    )
                    st.plotly_chart(fig_yr, use_container_width=True)

            st.subheader("📋 Complete Genre & Tag Intelligence Table")
            st.dataframe(trends_pd, use_container_width=True, hide_index=True)

    # TAB 2: Mechanic & Tag Synergies
    with tab_synergy:
        st.subheader("🔗 Tag Co-Occurrence & Mechanic Synergy Lift")
        st.markdown(
            "**Synergy Lift** measures how much combining `Tag A + Tag B` multiplies median game sales "
            "compared to the higher-performing single tag alone ($\text{Lift} > 1.0\times$ indicates positive synergy)."
        )
        synergy_df = analyzer.analyze_tag_synergies(
            games_df, tags_df, min_pair_count=max(2, int(min_tag_games) - 1)
        )
        if synergy_df.is_empty():
            st.info("Not enough tag pairs meet the minimum co-occurrence count.")
        else:
            syn_pd = synergy_df.to_pandas()
            top_syn = syn_pd.head(20).sort_values("synergy_lift", ascending=True)

            fig_syn = px.bar(
                top_syn,
                x="synergy_lift",
                y="pair_label",
                color="pair_median_net_revenue_usd",
                color_continuous_scale="Tealgrn",
                orientation="h",
                hover_data=["co_occurrence_count", "pair_median_owners", "top_example_games"],
                title="Top 20 Tag Combinations by Sales Synergy Lift Multiplier",
                labels={
                    "synergy_lift": "Synergy Lift Multiplier (x)",
                    "pair_label": "Tag Combination",
                    "pair_median_net_revenue_usd": "Median Net Revenue ($)",
                },
            )
            fig_syn.update_layout(height=560)
            st.plotly_chart(fig_syn, use_container_width=True)

            st.dataframe(syn_pd, use_container_width=True, hide_index=True)

    # TAB 3: Top Sellers Explorer & Dev Announcements
    with tab_games:
        st.subheader("🏆 Steam Top Sellers — Active Players vs. Reviews & Sales Estimates")
        games_pd = games_df.to_pandas()

        fig_rel = px.scatter(
            games_pd,
            x="total_reviews",
            y="current_ccu",
            size="estimated_owners_p50",
            color="review_score_pct",
            color_continuous_scale="Plasma",
            hover_name="name",
            log_x=True,
            log_y=True,
            size_max=45,
            hover_data={
                "top_seller_rank": True,
                "price_usd": ":$.2f",
                "estimated_owners_p50": ":,",
                "net_revenue_usd": ":$,.0f",
                "effective_multiplier": True,
            },
            labels={
                "total_reviews": "Total User Reviews (Log Scale)",
                "current_ccu": "Live Concurrent Players - CCU (Log Scale)",
                "review_score_pct": "Review Score %",
            },
            title="Live Active Players (CCU) vs. Total Reviews (Bubble Size = Estimated Owners P50)",
        )
        fig_rel.update_layout(height=480)
        st.plotly_chart(fig_rel, use_container_width=True)

        display_cols = [
            "top_seller_rank",
            "name",
            "release_year",
            "price_usd",
            "total_reviews",
            "review_score_pct",
            "current_ccu",
            "estimated_owners_p10",
            "estimated_owners_p50",
            "estimated_owners_p90",
            "confirmed_milestone_owners",
            "milestone_headline",
            "effective_multiplier",
            "net_revenue_usd",
            "dev_update_count",
            "dev_activity_score",
            "top_tags",
        ]
        avail_cols = [c for c in display_cols if c in games_pd.columns]
        st.dataframe(games_pd[avail_cols], use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("🎉 Official Celebratory Sales & Player Milestones (Extracted from `ISteamNews`)")
        milestone_anns = (
            anns_df.filter(pl.col("extracted_sales_milestone").is_not_null())
            .join(games_df.select(["app_id", "name"]), on="app_id", how="inner")
            .sort(["extracted_sales_milestone", "published_at"], descending=[True, True])
        )
        if not milestone_anns.is_empty():
            st.dataframe(
                milestone_anns.select(
                    [
                        "name",
                        "extracted_sales_milestone",
                        "extracted_milestone_kind",
                        "title",
                        "published_at",
                        "feedlabel",
                    ]
                ).to_pandas(),
                use_container_width=True,
                hide_index=True,
            )

        st.divider()
        st.subheader("📢 Game Deep-Dive & Developer Announcements Inspector")
        game_options = {
            f"#{r.get('top_seller_rank') or '-'} — {r['name']} (AppID: {r['app_id']})": int(
                r["app_id"]
            )
            for r in games_df.to_dicts()
        }
        chosen_label = st.selectbox("Select a Game to Inspect", options=list(game_options.keys()))
        if chosen_label:
            chosen_appid = game_options[chosen_label]
            game_row = games_df.filter(pl.col("app_id") == chosen_appid).to_dicts()[0]

            c1, c2, c3, c4 = st.columns(4)
            c1.metric(
                "Estimated Owners (P50)",
                f"{int(game_row.get('estimated_owners_p50') or 0):,}",
                f"P10: {int(game_row.get('estimated_owners_p10') or 0):,} | P90: {int(game_row.get('estimated_owners_p90') or 0):,}",
            )
            c2.metric(
                "Est. Net Developer Revenue",
                f"${float(game_row.get('net_revenue_usd') or 0.0):,.0f}",
                f"Gross: ${float(game_row.get('gross_revenue_usd') or 0.0):,.0f}",
            )
            c3.metric(
                "Live Active Players (CCU)",
                f"{int(game_row.get('current_ccu') or 0):,}",
                f"Reviews: {int(game_row.get('total_reviews') or 0):,} ({float(game_row.get('review_score_pct') or 0):.1f}%)",
            )
            c4.metric(
                "Effective Sales/Review Mult.",
                f"{float(game_row.get('effective_multiplier') or 0):.2f}x",
                f"Dev Activity Score: {float(game_row.get('dev_activity_score') or 0):.1f}/100",
            )

            game_anns = anns_df.filter(pl.col("app_id") == chosen_appid)
            if game_anns.is_empty():
                st.info("No recent developer announcements stored for this title.")
            else:
                st.markdown("#### Recent Developer Announcements (`ISteamNews`)")
                st.dataframe(
                    game_anns.select(
                        [
                            "published_at",
                            "announcement_type",
                            "title",
                            "extracted_sales_milestone",
                            "extracted_milestone_kind",
                            "feedlabel",
                        ]
                    ).to_pandas(),
                    use_container_width=True,
                    hide_index=True,
                )

    # TAB 4: Market Potential Simulator
    with tab_sim:
        st.subheader("🧪 New Game Market Potential Simulator")
        st.markdown(
            "Select target genre/mechanic tags, pricing, and post-launch update frequency to estimate "
            "sales distribution and discover synergistic complementary tags."
        )
        available_tags = sorted(tags_df["tag"].unique().to_list()) if not tags_df.is_empty() else ["Action", "RPG"]
        default_sim_tags = [t for t in ["Action", "RPG", "Co-op", "Roguelike"] if t in available_tags][:3]
        if not default_sim_tags and available_tags:
            default_sim_tags = available_tags[:2]

        sc1, sc2, sc3, sc4 = st.columns([2, 1, 1, 1])
        sim_tags = sc1.multiselect("Target Game Tags", options=available_tags, default=default_sim_tags)
        sim_price = sc2.number_input("Launch Price (USD)", min_value=0.0, max_value=79.99, value=24.99, step=5.0)
        sim_score = sc3.slider("Target Review Score (%)", min_value=50, max_value=98, value=85)
        sim_updates = sc4.slider("Planned Major Updates / Year", min_value=0, max_value=24, value=6)

        if sim_tags:
            sim_res = analyzer.simulate_new_game(
                games_df,
                tags_df,
                selected_tags=sim_tags,
                price_usd=float(sim_price),
                target_review_score=float(sim_score),
                planned_updates_per_year=int(sim_updates),
            )
            if sim_res:
                m1, m2, m3, m4 = st.columns(4)
                m1.metric(
                    "Conservative (P25)",
                    f"{sim_res['owners_p25']:,} copies",
                    f"${sim_res['net_revenue_p25_usd']:,.0f} Net USD",
                )
                m2.metric(
                    "Expected Median (P50)",
                    f"{sim_res['owners_p50']:,} copies",
                    f"${sim_res['net_revenue_p50_usd']:,.0f} Net USD",
                )
                m3.metric(
                    "Strong Hit (P75)",
                    f"{sim_res['owners_p75']:,} copies",
                    f"${sim_res['net_revenue_p75_usd']:,.0f} Net USD",
                )
                m4.metric(
                    "Breakout Hit (P90)",
                    f"{sim_res['owners_p90']:,} copies",
                    f"${sim_res['net_revenue_p90_usd']:,.0f} Net USD",
                )

                fig_dist = go.Figure(
                    go.Bar(
                        x=["Conservative (P25)", "Median (P50)", "Strong Hit (P75)", "Breakout (P90)"],
                        y=[
                            sim_res["net_revenue_p25_usd"],
                            sim_res["net_revenue_p50_usd"],
                            sim_res["net_revenue_p75_usd"],
                            sim_res["net_revenue_p90_usd"],
                        ],
                        text=[
                            f"${sim_res['net_revenue_p25_usd']:,.0f}",
                            f"${sim_res['net_revenue_p50_usd']:,.0f}",
                            f"${sim_res['net_revenue_p75_usd']:,.0f}",
                            f"${sim_res['net_revenue_p90_usd']:,.0f}",
                        ],
                        textposition="auto",
                        marker_color=["#636EFA", "#00CC96", "#AB63FA", "#FFA15A"],
                    )
                )
                fig_dist.update_layout(
                    title="Projected Net Developer Revenue Percentiles (USD)",
                    yaxis_title="Net Revenue (USD)",
                    height=380,
                )
                st.plotly_chart(fig_dist, use_container_width=True)

                rc1, rc2 = st.columns(2)
                with rc1:
                    st.markdown("#### 💡 Recommended Complementary Tags (Highest Synergy Lift)")
                    if sim_res["recommended_complementary_tags"]:
                        st.dataframe(
                            pl.DataFrame(sim_res["recommended_complementary_tags"]).to_pandas(),
                            use_container_width=True,
                            hide_index=True,
                        )
                    else:
                        st.info("Select additional tags to compute complementary synergies.")

                with rc2:
                    st.markdown("#### 🎯 Closest Comparable Games in Catalog")
                    if sim_res["top_comparable_games"]:
                        comp_df = pl.DataFrame(sim_res["top_comparable_games"]).select(
                            [
                                "name",
                                "matching_tags_count",
                                "price_usd",
                                "estimated_owners_p50",
                                "net_revenue_usd",
                                "top_tags",
                            ]
                        )
                        st.dataframe(comp_df.to_pandas(), use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
