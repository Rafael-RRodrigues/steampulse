"""Page 2: Verified Sales Milestones (Ground Truth & Calibration) dashboard view."""

from __future__ import annotations

from typing import Any

import polars as pl

from steampulse.dashboard.components import (
    build_calibration_comparison_chart,
    render_calibration_metrics_row,
    render_milestone_feed_list,
    render_milestone_spotlight_grid,
    render_plotly_card,
)
from steampulse.dashboard.state import DashboardContext, load_calibration_metrics, run_view


def select_milestone_spotlight_rows(
    milestone_anns: pl.DataFrame,
    limit: int = 8,
) -> list[dict[str, Any]]:
    """Select top N distinct titles ranked by their highest verified sales/player milestone."""
    if milestone_anns.is_empty() or limit <= 0:
        return []

    filtered = milestone_anns.filter(pl.col("extracted_sales_milestone").is_not_null())
    if filtered.is_empty():
        return []

    sort_cols = ["extracted_sales_milestone"]
    if "published_at" in filtered.columns:
        sort_cols.append("published_at")
    ranked = filtered.sort(sort_cols, descending=[True] * len(sort_cols))

    spotlight_rows: list[dict[str, Any]] = []
    seen_app_ids: set[int] = set()
    for row in ranked.to_dicts():
        aid = int(row["app_id"])
        if aid not in seen_app_ids:
            seen_app_ids.add(aid)
            spotlight_rows.append(row)
            if len(spotlight_rows) >= limit:
                break
    return spotlight_rows


def render(ctx: DashboardContext) -> None:
    """Render CV calibration metrics, dynamic milestone spotlight cards, log calibration chart, and feed."""
    cal_metrics = load_calibration_metrics(str(ctx.db.db_path))
    render_calibration_metrics_row(cal_metrics)

    spotlight_rows = select_milestone_spotlight_rows(ctx.milestone_anns, limit=8)
    render_milestone_spotlight_grid(spotlight_rows)

    calibrated_df = (
        ctx.games_df.filter(
            pl.col("confirmed_milestone_owners").is_not_null()
            & (pl.col("confirmed_milestone_owners") <= 45_000_000)
        )
        .sort("confirmed_milestone_owners", descending=False)
        .tail(14)
    )
    if not calibrated_df.is_empty():
        render_plotly_card(build_calibration_comparison_chart(calibrated_df))

    render_milestone_feed_list(ctx.milestone_anns.to_dicts(), limit=25)


if __name__ == "__main__":
    run_view(render)
