"""Executive SaaS Bento UI/UX Dashboard shell for SteamPulse Market Intelligence."""

from __future__ import annotations

import asyncio

import polars as pl
import streamlit as st

from steampulse.analytics.trend_analyzer import MarketTrendAnalyzer
from steampulse.collectors.pipeline import CollectionPipeline
from steampulse.dashboard.components import inject_custom_css, render_top_header
from steampulse.dashboard.pages import PAGE_OPTIONS, PAGE_RENDERERS
from steampulse.dashboard.state import (
    build_dashboard_context,
    clear_dashboard_caches,
    compute_donut_segments,
    get_db,
    load_calibration_metrics,
    load_ccu_telemetry,
    load_data,
)
from steampulse.storage.db import SteamPulseDB

_compute_donut_segments = compute_donut_segments

__all__ = [
    "_compute_donut_segments",
    "get_db",
    "load_calibration_metrics",
    "load_ccu_telemetry",
    "load_data",
    "main",
    "render_sidebar",
    "run_app",
]


def render_sidebar(db: SteamPulseDB, games_df: pl.DataFrame) -> str:
    """Render dark charcoal sidebar navigation, live collection controls, and CSV export."""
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
            options=list(PAGE_OPTIONS),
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
            clear_dashboard_caches()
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
                    clear_dashboard_caches()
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
    return str(active_page)


def main() -> None:
    """Render the SteamPulse dashboard shell and dispatch to the active page module."""
    inject_custom_css()
    db = get_db()
    games_df, tags_df, anns_df = load_data(str(db.db_path))
    active_page = render_sidebar(db, games_df)

    ctx = build_dashboard_context(
        db,
        analyzer=MarketTrendAnalyzer(),
        games_df=games_df,
        tags_df=tags_df,
        anns_df=anns_df,
    )
    if ctx is None:
        st.warning("Database is empty. Click **⚡ Sync Steam Telemetry** in the sidebar.")
        return

    render_top_header(
        title=active_page.split(" ", 1)[1] if " " in active_page else active_page,
        subtitle="Hybrid Sales Estimation (Reviews + Live CCU + Official ISteamNews Celebratory Milestones)",
        total_games=ctx.games_df.height,
        milestone_posts=ctx.milestone_anns.height,
        total_ccu=ctx.total_ccu,
    )

    page_renderer = PAGE_RENDERERS.get(active_page)
    if page_renderer is not None:
        page_renderer(ctx)


def run_app() -> None:
    """Configure Streamlit page metadata and mount the hidden multipage shell."""
    st.set_page_config(
        page_title="SteamPulse — Executive Market Intelligence",
        page_icon="⚡",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    pg = st.navigation(
        [st.Page(main, title="SteamPulse — Executive Market Intelligence", icon="⚡", default=True)],
        position="hidden",
    )
    pg.run()


if __name__ == "__main__":
    run_app()
