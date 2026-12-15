"""Executive SaaS Bento UI/UX Dashboard shell powered by native st.navigation."""

from __future__ import annotations

import asyncio
from typing import Any

import polars as pl
import streamlit as st

from steampulse.analytics.trend_analyzer import MarketTrendAnalyzer
from steampulse.collectors.pipeline import CollectionPipeline
from steampulse.dashboard.components import (
    LOGO_ICON_PATH,
    LOGO_PATH,
    inject_custom_css,
    render_top_header,
)
from steampulse.dashboard.state import (
    build_dashboard_context,
    clear_dashboard_caches,
    compute_donut_segments,
    get_db,
    load_calibration_metrics,
    load_ccu_telemetry,
    load_data,
    reset_active_context,
    set_active_context,
)
from steampulse.dashboard.views import PAGE_SPECS
from steampulse.storage.db import SteamPulseDB

_compute_donut_segments = compute_donut_segments

__all__ = [
    "_compute_donut_segments",
    "build_navigation_pages",
    "get_db",
    "load_calibration_metrics",
    "load_ccu_telemetry",
    "load_data",
    "main",
    "render_sidebar",
    "run_app",
]


def build_navigation_pages() -> dict[str, list[Any]]:
    """Construct grouped native st.Page entries for Streamlit's sidebar navigation."""
    return {
        "NAVIGATION MENU": [
            st.Page(
                spec.script_path,
                title=spec.title,
                icon=spec.icon,
                url_path=spec.url_path,
                default=spec.default,
            )
            for spec in PAGE_SPECS
        ]
    }


def render_sidebar(db: SteamPulseDB, games_df: pl.DataFrame) -> None:
    """Render dark sidebar pipeline controls, custom AppID tracker, and CSV export."""
    with st.sidebar:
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

        with st.container(border=True):
            st.caption("HYBRID ML ENGINE")
            st.markdown("**Boxleiter + Residual CV**")


def main() -> None:
    """Mount native st.navigation, render shared shell header/sidebar, and run active view."""
    inject_custom_css()
    st.logo(str(LOGO_PATH), icon_image=str(LOGO_ICON_PATH), size="large")

    pg = st.navigation(build_navigation_pages(), position="sidebar", expanded=True)

    db = get_db()
    games_df, tags_df, anns_df = load_data(str(db.db_path))
    render_sidebar(db, games_df)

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
        title=pg.title,
        subtitle="Hybrid Sales Estimation (Reviews + Live CCU + Official ISteamNews Celebratory Milestones)",
        total_games=ctx.games_df.height,
        milestone_posts=ctx.milestone_anns.height,
        total_ccu=ctx.total_ccu,
    )

    token = set_active_context(ctx)
    try:
        pg.run()
    finally:
        reset_active_context(token)


def run_app() -> None:
    """Configure Streamlit page metadata and launch the multipage Executive Bento shell."""
    st.set_page_config(
        page_title="SteamPulse — Executive Market Intelligence",
        page_icon="⚡",
        layout="wide",
        initial_sidebar_state="expanded",
        menu_items={"Get Help": None, "Report a bug": None, "About": None},
    )
    main()


if __name__ == "__main__":
    run_app()
