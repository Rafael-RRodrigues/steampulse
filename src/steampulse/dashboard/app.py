"""Executive SaaS Bento UI/UX Dashboard for SteamPulse Market Intelligence."""

from __future__ import annotations

import asyncio

import polars as pl
import streamlit as st

from steampulse.analytics.trend_analyzer import MarketTrendAnalyzer
from steampulse.collectors.pipeline import CollectionPipeline
from steampulse.config import (
    PRICE_TIER_AA_MAX,
    PRICE_TIER_INDIE_MAX,
    PRICE_TIER_MID_MAX,
)
from steampulse.dashboard.components import (
    _short_price_tier_label,
    build_calibration_comparison_chart,
    build_ccu_baseline_chart,
    build_ccu_history_chart,
    build_price_distribution_chart,
    build_quadrant_bubble_chart,
    build_simulator_projection_chart,
    build_single_game_ccu_chart,
    build_synergy_chart,
    build_top_subgenres_chart,
    build_yearly_trajectory_chart,
    format_compact,
    inject_custom_css,
    render_bento_summary_and_donuts,
    render_calibration_metrics_row,
    render_ccu_velocity_card,
    render_dark_cohort_card,
    render_milestone_feed_list,
    render_milestone_spotlight_grid,
    render_saas_games_table,
    render_simulator_cohort_banner,
    render_simulator_projection_kpis,
    render_single_game_hero_card,
    render_sparkline_kpi_row,
    render_top_header,
    render_yearly_momentum_strip,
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


@st.cache_data(ttl=300)
def load_data(db_path: str) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    db = SteamPulseDB(db_path=db_path)
    return (
        db.fetch_enriched_games_df(),
        db.fetch_tags_df(),
        db.fetch_announcements_df(),
    )


@st.cache_data(ttl=300)
def load_calibration_metrics(db_path: str) -> dict[str, object] | None:
    db = SteamPulseDB(db_path=db_path)
    return db.fetch_latest_calibration_metrics()


@st.cache_data(ttl=300)
def load_ccu_telemetry(db_path: str) -> tuple[pl.DataFrame, pl.DataFrame]:
    db = SteamPulseDB(db_path=db_path)
    return (
        db.fetch_ccu_snapshots_df(days=90),
        db.fetch_ccu_velocity_df(),
    )


def _compute_donut_segments(
    games_df: pl.DataFrame, trends_df: pl.DataFrame
) -> tuple[
    list[tuple[str, int, str]],
    list[tuple[str, int, str]],
    list[tuple[str, int, str]],
]:
    """Compute segment counts & colors for the 3 Pepper-CRM style Donut Ring cards."""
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


def main() -> None:
    db = get_db()
    analyzer = MarketTrendAnalyzer()
    games_df, tags_df, anns_df = load_data(str(db.db_path))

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
                    <div style="font-size:0.70rem; color:#94A3B8; font-weight:700; letter-spacing:0.05em;">MARKET INTELLIGENCE OS</div>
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
        broad_sample_limit = st.number_input(
            "Broad Long-Tail Sample", min_value=0, max_value=100, value=0, step=10
        )
        if st.button("⚡ Sync Steam Telemetry", use_container_width=True, type="primary"):
            pipeline = CollectionPipeline(db=db)
            progress_bar = st.progress(0, text="Syncing Steam Top Sellers & Announcements...")

            def _cb(done: int, total: int, name: str) -> None:
                pct = int((done / max(total, 1)) * 100)
                progress_bar.progress(pct, text=f"[{done}/{total}] {name[:24]}")

            summary = asyncio.run(
                pipeline.collect_top_sellers(
                    limit=int(collect_limit),
                    sample_broad=int(broad_sample_limit),
                    progress_callback=_cb,
                )
            )
            load_data.clear()
            load_calibration_metrics.clear()
            load_ccu_telemetry.clear()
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
                    load_data.clear()
                    load_calibration_metrics.clear()
                    load_ccu_telemetry.clear()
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
            <div style="margin-top:20px; padding:12px 14px; border-radius:12px; background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.08); display:flex; align-items:center; justify-content:space-between;">
                <div>
                    <div style="font-size:0.79rem; font-weight:700; color:#F8FAFC;">Hybrid ML Engine v3.0</div>
                    <div style="font-size:0.69rem; color:#94A3B8;">Boxleiter + Residual CV</div>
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
    # PAGE 1: EXECUTIVE OVERVIEW
    # =========================================================================
    if active_page == "🏠 Executive Overview":
        render_sparkline_kpi_row(
            total_net_rev=total_net_rev,
            total_owners=total_owners,
            total_ccu=total_ccu,
            milestone_games_count=milestone_games_count,
            total_anns=anns_df.height,
            paid_count=paid_games_df.height,
            f2p_count=f2p_count,
        )

        render_bento_summary_and_donuts(
            median_paid_owners=median_paid_owners,
            median_paid_price=median_paid_price,
            avg_review_score=avg_review_score,
            sentiment_segments=sentiment_segs,
            quadrant_segments=quadrant_segs,
            price_segments=price_segs,
        )

        col_left, col_right = st.columns([1.05, 1.25])

        with col_left:
            brackets_df = analyzer.analyze_price_brackets(games_df)
            cohort_bars: list[tuple[str, float, str]] = []
            for r in brackets_df.to_dicts():
                b_lbl = _short_price_tier_label(str(r["price_bracket"]))
                med_rev = float(r.get("median_net_revenue_usd") or 0.0)
                cohort_bars.append(
                    (b_lbl, med_rev, f"{format_compact(med_rev, '$')} Med. Net")
                )
            render_dark_cohort_card(
                title="Net Revenue Velocity by Price Tier",
                subtitle="Median studio net revenue across Steam launch price brackets",
                bars=cohort_bars,
            )

        with col_right:
            dedup_feed = []
            seen_ms: set[tuple[int, int]] = set()
            for r in milestone_anns.to_dicts():
                key = (int(r["app_id"]), int(r["extracted_sales_milestone"]))
                if key not in seen_ms:
                    seen_ms.add(key)
                    dedup_feed.append(r)
            render_milestone_feed_list(dedup_feed, limit=8)

        st.write("")

        c_chart1, c_chart2 = st.columns(2)
        with c_chart1:
            st.plotly_chart(build_price_distribution_chart(paid_games_df), use_container_width=True)

        with c_chart2:
            if not trends_df.is_empty():
                st.plotly_chart(
                    build_top_subgenres_chart(trends_df, limit=10, height=370, show_legend=True),
                    use_container_width=True,
                )

        ccu_snapshots_df, ccu_velocity_df = load_ccu_telemetry(str(db.db_path))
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
            games_df.sort("net_revenue_usd", descending=True).head(15).to_dicts(),
            table_title="Top 15 Revenue Leaders — Executive Snapshot",
        )

    # =========================================================================
    # PAGE 2: VERIFIED SALES MILESTONES (GROUND TRUTH & CALIBRATION)
    # =========================================================================
    elif active_page == "🏆 Verified Milestones":
        cal_metrics = load_calibration_metrics(str(db.db_path))
        render_calibration_metrics_row(cal_metrics)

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
        # Keep the highest confirmed milestone per distinct game so spotlight cards don't repeat
        spotlight_rows = []
        seen_app_ids: set[int] = set()
        for r in milestone_anns.to_dicts():
            aid = int(r["app_id"])
            if aid in spotlight_targets and aid not in seen_app_ids:
                seen_app_ids.add(aid)
                spotlight_rows.append(r)

        render_milestone_spotlight_grid(spotlight_rows)

        # Full-width Calibration Chart (prevents axis/legend cramping)
        calibrated_df = (
            games_df.filter(
                pl.col("confirmed_milestone_owners").is_not_null()
                & (pl.col("confirmed_milestone_owners") <= 45_000_000)
            )
            .sort("confirmed_milestone_owners", descending=False)
            .tail(14)
        )
        if not calibrated_df.is_empty():
            st.plotly_chart(
                build_calibration_comparison_chart(calibrated_df),
                use_container_width=True,
            )

        # Full-width Verified Celebratory Feed below the chart
        render_milestone_feed_list(milestone_anns.to_dicts(), limit=25)

    # =========================================================================
    # PAGE 3: CATALOG EXPLORER & SINGLE-GAME TELEMETRY INSPECTOR
    # =========================================================================
    elif active_page == "📊 Catalog & Inspector":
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

        sort_map = {
            "Top Seller Rank": ("top_seller_rank", False),
            "Est. Sales (P50)": ("estimated_owners_p50", True),
            "Net Revenue ($)": ("net_revenue_usd", True),
            "Live CCU": ("current_ccu", True),
            "Total Reviews": ("total_reviews", True),
        }
        s_col, s_desc = sort_map[sort_by_opt]
        filtered_games = filtered_games.sort(s_col, descending=s_desc, nulls_last=True)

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
            for r in games_df.sort("estimated_owners_p50", descending=True).to_dicts()
        }
        selected_label = st.selectbox(
            "Select Title to Inspect Telemetry & ISteamNews History",
            options=list(game_options.keys()),
        )
        if selected_label:
            sel_appid = game_options[selected_label]
            g_row = games_df.filter(pl.col("app_id") == sel_appid).to_dicts()[0]
            render_single_game_hero_card(g_row)

            ccu_snapshots_df, ccu_velocity_df = load_ccu_telemetry(str(db.db_path))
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

            game_anns = anns_df.filter(pl.col("app_id") == sel_appid)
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

    # =========================================================================
    # PAGE 4: SUBGENRE POSITIONING & MECHANIC SYNERGY RADAR
    # =========================================================================
    elif active_page == "🧭 Subgenre & Synergy Radar":
        tc1, tc2 = st.columns([2.0, 1.0])
        subgenres_only = tc1.toggle(
            "🎯 Subgenres & Mechanics Only (hide broad tags)",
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
                synergy_df = analyzer.analyze_tag_synergies(
                    games_df, tags_df, min_pair_count=max(2, int(min_games_slider) - 1)
                )
                if not synergy_df.is_empty():
                    st.plotly_chart(
                        build_synergy_chart(synergy_df, limit=12),
                        use_container_width=True,
                        config={"displayModeBar": False},
                    )

        yearly_df = analyzer.analyze_yearly_trends(
            games_df,
            tags_df,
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
            yearly_mom_df = analyzer.summarize_yearly_momentum(yearly_df, min_years=2)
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
            yr_metric_map = {
                "Median Net Revenue ($)": "median_net_revenue_usd",
                "Median Owners (P50)": "median_owners",
                "Releases Count (Supply)": "releases_count",
                "Hit Rate (>100K %)": "hit_rate_100k_pct",
            }
            yr_metric_lbl = yc2.selectbox(
                "Yearly Cohort Metric",
                options=list(yr_metric_map.keys()),
                index=0,
            )
            yr_metric_col = yr_metric_map[yr_metric_lbl]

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

    # =========================================================================
    # PAGE 5: NEW GAME CONCEPT MARKET SIMULATOR
    # =========================================================================
    elif active_page == "🧪 Concept Simulator":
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

        # Full-width horizontal Parameter Bar so multiselect chips never clip
        st.markdown(
            """
            <div class="sp-bento-card" style="padding:14px 20px; margin-bottom:12px;">
                <div class="sp-bento-card-title" style="margin-bottom:4px;">⚙️ Hypothetical Game Concept Parameters</div>
                <div style="font-size:0.78rem; color:#64748B;">
                    Select subgenre tags, launch price, target review score, and post-launch cadence to model sales percentiles (P25–P90).
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        # Full-width Tag Selector above 3 balanced slider/price columns so chips never clip
        sim_tags = st.multiselect(
            "Core Subgenre & Mechanic Tags",
            options=available_tags,
            default=default_tags,
        )
        p2, p3, p4, p5 = st.columns([1.0, 1.0, 1.0, 1.35])
        sim_price = p2.number_input(
            "Launch Price ($ USD)",
            min_value=4.99,
            max_value=69.99,
            value=29.99,
            step=5.0,
        )
        sim_score = p3.slider(
            "Target Review Score (%)", min_value=60, max_value=98, value=86
        )
        sim_updates = p4.slider(
            "Major Updates / Year", min_value=0, max_value=16, value=6
        )
        cohort_label_map = {
            "Auto (Full Catalog)": "auto",
            "Top-Seller Cohort Only": "top_sellers",
            "Broad Long-Tail Sample": "broad_sample",
        }
        sim_cohort_choice = p5.selectbox(
            "Comparison Cohort",
            options=list(cohort_label_map.keys()),
            index=0,
        )

        st.write("")

        if not sim_tags:
            st.info("Select at least one subgenre or mechanic tag above to run the simulation.")
        else:
            sim_res = analyzer.simulate_new_game(
                games_df,
                tags_df,
                selected_tags=sim_tags,
                price_usd=float(sim_price),
                target_review_score=float(sim_score),
                planned_updates_per_year=int(sim_updates),
                cohort_scope=cohort_label_map[sim_cohort_choice],
            )
            if sim_res:
                render_simulator_cohort_banner(sim_res)
                # Dedicated Simulator Projection KPI Cards (P25, P50 Target, P75, P90)
                render_simulator_projection_kpis(sim_res)

                col_sim_chart, col_sim_recs = st.columns([1.25, 1.0])
                with col_sim_chart:
                    st.plotly_chart(
                        build_simulator_projection_chart(sim_res),
                        use_container_width=True,
                        config={"displayModeBar": False},
                    )

                with col_sim_recs:
                    st.markdown(
                        """
                        <div class="sp-bento-card" style="margin-bottom:12px; padding:14px 18px;">
                            <div class="sp-bento-card-title" style="margin-bottom:2px;">💡 Complementary Mechanics</div>
                            <div style="font-size:0.76rem; color:#64748B;">
                                Highest sales synergy multipliers paired with your selected tags.
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    recs = sim_res.get("recommended_complementary_tags") or []
                    if recs:
                        rec_pd = pl.DataFrame(recs).select(
                            [
                                pl.col("tag").alias("Suggested Tag"),
                                pl.col("paired_with").alias("Pairs With"),
                                pl.col("synergy_lift").alias("Lift"),
                                pl.col("pair_median_owners").alias("Median Sales"),
                            ]
                        ).to_pandas()
                        st.dataframe(
                            rec_pd,
                            use_container_width=True,
                            hide_index=True,
                            height=295,
                            column_config={
                                "Lift": st.column_config.NumberColumn("Lift", format="%.2fx"),
                                "Median Sales": st.column_config.NumberColumn(
                                    "Median Sales", format="%d"
                                ),
                            },
                        )
                    else:
                        st.info("Add broader genre tags to discover mechanic synergies.")

                if sim_res.get("top_comparable_games"):
                    comp_ids = [int(c["app_id"]) for c in sim_res["top_comparable_games"]]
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
