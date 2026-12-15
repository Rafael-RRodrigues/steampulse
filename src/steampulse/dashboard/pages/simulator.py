"""Page 5: New Game Concept Market Simulator dashboard view."""

from __future__ import annotations

import polars as pl
import streamlit as st

from steampulse.dashboard.components import (
    build_simulator_projection_chart,
    render_saas_games_table,
    render_simulator_cohort_banner,
    render_simulator_projection_kpis,
)
from steampulse.dashboard.state import DashboardContext

COHORT_LABEL_MAP: dict[str, str] = {
    "Auto (Full Catalog)": "auto",
    "Top-Seller Cohort Only": "top_sellers",
    "Broad Long-Tail Sample": "broad_sample",
}


def render(ctx: DashboardContext) -> None:
    """Render Concept Simulator parameters, cohort bias banner, P25-P90 projections, and comparables."""
    available_tags = (
        sorted(ctx.tags_df["tag"].unique().to_list())
        if not ctx.tags_df.is_empty()
        else ["Action RPG", "Souls-like"]
    )
    default_tags = [
        t
        for t in ["Souls-like", "Action RPG", "Open World", "Co-op"]
        if t in available_tags
    ][:3]
    if not default_tags and available_tags:
        default_tags = available_tags[:2]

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
    sim_cohort_choice = p5.selectbox(
        "Comparison Cohort",
        options=list(COHORT_LABEL_MAP.keys()),
        index=0,
    )

    st.write("")

    if not sim_tags:
        st.info("Select at least one subgenre or mechanic tag above to run the simulation.")
        return

    sim_res = ctx.analyzer.simulate_new_game(
        ctx.games_df,
        ctx.tags_df,
        selected_tags=sim_tags,
        price_usd=float(sim_price),
        target_review_score=float(sim_score),
        planned_updates_per_year=int(sim_updates),
        cohort_scope=COHORT_LABEL_MAP[sim_cohort_choice],
    )
    if not sim_res:
        return

    render_simulator_cohort_banner(sim_res)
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
            ctx.games_df.filter(pl.col("app_id").is_in(comp_ids))
            .sort("estimated_owners_p50", descending=True)
            .to_dicts()
        )
        render_saas_games_table(
            comp_rows,
            table_title="Closest Comparable Steam Releases",
        )
