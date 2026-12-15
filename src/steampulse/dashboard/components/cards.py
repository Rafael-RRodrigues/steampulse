"""Executive SaaS Bento cards, KPI sparklines, donut rings, and telemetry inspector cards."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from markupsafe import Markup

from steampulse.config import REFUND_AND_VAT_FACTOR, current_year
from steampulse.dashboard.components._common import (
    _prepare_donut_context,
    _svg_sparkline,
    format_compact,
    render_markdown_template,
    render_template,
    steam_thumb_parts,
)

if TYPE_CHECKING:
    from steampulse.analytics.trend_analyzer import SimulationResult


def _kpi_card(
    title: str,
    badge: str,
    value: str,
    delta: str,
    subtitle: str,
    *,
    is_blue: bool = False,
    value_style: str = "",
    spark_svg: Markup | None = None,
) -> dict[str, Any]:
    return {
        "title": title,
        "badge": badge,
        "value": value,
        "delta": delta,
        "subtitle": subtitle,
        "is_blue": is_blue,
        "value_style": value_style,
        "spark_svg": spark_svg,
    }


def render_top_header(
    title: str, subtitle: str, total_games: int, milestone_posts: int, total_ccu: int
) -> None:
    """Render the executive top navigation bar (flex-wrap safe, zero text collision)."""
    render_markdown_template(
        "top_header.html",
        title=title,
        subtitle=subtitle,
        total_games=total_games,
        milestone_posts=milestone_posts,
        total_ccu_compact=format_compact(total_ccu),
    )


def render_sparkline_kpi_row(
    total_net_rev: float,
    total_owners: int,
    total_ccu: int,
    milestone_games_count: int,
    total_anns: int,
    paid_count: int,
    f2p_count: int,
    reference_year: int | None = None,
) -> None:
    """Render 4 Hero KPI Cards with subtle non-overlapping bottom SVG area sparklines."""
    year_badge = str(reference_year if reference_year is not None else current_year())
    cards = [
        _kpi_card(
            "Est. Catalog Net Revenue", year_badge, format_compact(total_net_rev, "$"),
            f"↑ {paid_count} Paid", "After VAT, Refunds & 30% Cut",
            spark_svg=_svg_sparkline([12, 18, 25, 31, 45, 62, 88, 100], "#2563EB", "rgba(37, 99, 235, 0.10)"),
        ),
        _kpi_card(
            "Total Estimated Copies Sold", "P50 Hybrid", format_compact(total_owners),
            "↑ ML + Boxleiter", f"{paid_count} Paid • {f2p_count} F2P",
            spark_svg=_svg_sparkline([10, 22, 19, 36, 48, 54, 79, 95], "#0EA5E9", "rgba(14, 165, 233, 0.10)"),
        ),
        _kpi_card(
            "Live Concurrent Players", "Real-Time", format_compact(total_ccu),
            "● Active CCU", "ISteamUserStats Telemetry",
            spark_svg=_svg_sparkline([35, 28, 46, 40, 68, 55, 82, 76], "#10B981", "rgba(16, 185, 129, 0.10)"),
        ),
        _kpi_card(
            "Verified Ground-Truth", "ISteamNews", f"{milestone_games_count} Titles",
            f"✓ {total_anns:,} Posts", "Official Dev Milestones", is_blue=True,
            spark_svg=_svg_sparkline(
                [18, 35, 24, 52, 41, 74, 62, 92], "rgba(255, 255, 255, 0.85)", "rgba(255, 255, 255, 0.15)"
            ),
        ),
    ]
    render_markdown_template("kpi_grid.html", cards=cards)


def render_simulator_projection_kpis(sim_res: SimulationResult | dict[str, Any]) -> None:
    """Render 4 dedicated Concept Simulator Projection KPI Cards (P25, P50, P75, P90)."""
    comp_cnt = int(sim_res.get("comparable_count") or 0)
    cards = [
        _kpi_card(
            "Conservative (P25)", "Downside", format_compact(sim_res["net_revenue_p25_usd"], "$"),
            f"{format_compact(sim_res['owners_p25'])} copies", "Net Studio Revenue",
            spark_svg=_svg_sparkline([15, 22, 24, 30, 32, 38, 42], "#64748B", "rgba(100, 116, 139, 0.10)"),
        ),
        _kpi_card(
            "Expected Median (P50)", "Target", format_compact(sim_res["net_revenue_p50_usd"], "$"),
            f"★ {format_compact(sim_res['owners_p50'])} copies", f"{comp_cnt} Comparable Titles", is_blue=True,
            spark_svg=_svg_sparkline(
                [16, 28, 35, 48, 60, 74, 92], "rgba(255, 255, 255, 0.88)", "rgba(255, 255, 255, 0.16)"
            ),
        ),
        _kpi_card(
            "Strong Hit (P75)", "Upside", format_compact(sim_res["net_revenue_p75_usd"], "$"),
            f"↑ {format_compact(sim_res['owners_p75'])} copies", "Top Quartile Outcome",
            spark_svg=_svg_sparkline([14, 24, 38, 52, 68, 82, 96], "#10B981", "rgba(16, 185, 129, 0.10)"),
        ),
        _kpi_card(
            "Breakout Hit (P90)", "Viral", format_compact(sim_res["net_revenue_p90_usd"], "$"),
            f"🚀 {format_compact(sim_res['owners_p90'])} copies", "Top Decile Benchmark",
            spark_svg=_svg_sparkline([10, 18, 30, 44, 66, 86, 100], "#8B5CF6", "rgba(139, 92, 246, 0.10)"),
        ),
    ]
    render_markdown_template("kpi_grid.html", cards=cards)


def render_simulator_cohort_banner(sim_res: SimulationResult | dict[str, Any]) -> None:
    """Render an Executive Bento cohort scope and survivorship-bias disclosure banner."""
    if not sim_res:
        return
    risk = str(sim_res.get("survivorship_bias_risk") or "high").lower()
    comp_cnt = int(sim_res.get("comparable_count") or 0)
    total_cnt = int(sim_res.get("catalog_total_count") or comp_cnt)
    breakdown = sim_res.get("cohort_breakdown") or {}
    if risk == "low":
        risk_pill_cls, risk_pill_text, border_accent = "sp-pill-emerald", "Low Bias Risk", "#10B981"
    elif risk == "moderate":
        risk_pill_cls, risk_pill_text, border_accent = "sp-pill-blue", "Moderate Bias Risk", "#2563EB"
    else:
        risk_pill_cls, risk_pill_text, border_accent = "sp-pill-amber", "⚠ Top-Seller Cohort Bias", "#F59E0B"

    parts = [
        f"{int(breakdown.get('top_sellers', 0))} Top Sellers",
        f"{int(breakdown.get('benchmarks', 0))} Benchmarks",
        f"{int(breakdown.get('broad_sample', 0))} Broad Sample",
    ]
    if int(breakdown.get("demo_snapshot", 0)) > 0:
        parts.append(f"{int(breakdown['demo_snapshot'])} Demo")
    render_markdown_template(
        "simulator_cohort_banner.html",
        label=str(sim_res.get("cohort_label") or "Top-Seller Cohort Benchmark"),
        risk_pill_cls=risk_pill_cls, risk_pill_text=risk_pill_text, border_accent=border_accent,
        comp_cnt=comp_cnt, total_cnt=total_cnt, breakdown_str=" • ".join(parts),
        disclaimer=str(sim_res.get("cohort_disclaimer") or ""),
    )


def render_calibration_metrics_row(cal_metrics: dict[str, Any] | None) -> None:
    """Render 4 Executive SaaS KPI cards displaying K-fold cross-validated calibration diagnostics."""
    m = cal_metrics or {}
    is_cal = str(m.get("status") or "pending") == "calibrated_residual_cv"
    n_anc, req_anc = int(m.get("n_anchors") or 0), int(m.get("min_anchors_required") or 10)
    cv_folds, excluded = int(m.get("cv_folds") or 0), int(m.get("excluded_outliers") or 0)
    cv_mape, base_mape = m.get("cv_mape_pct"), m.get("baseline_mape_pct")
    cv_rmsle, base_rmsle = m.get("cv_rmsle"), m.get("baseline_rmsle")
    mae_raw = m.get("cv_mae") if m.get("cv_mae") is not None else m.get("baseline_mae")

    mape_val = (
        f"{float(cv_mape):.1f}%" if cv_mape is not None
        else (f"{float(base_mape):.1f}%" if base_mape is not None else "—")
    )
    rmsle_val = (
        f"{float(cv_rmsle):.3f}" if cv_rmsle is not None
        else (f"{float(base_rmsle):.3f}" if base_rmsle is not None else "—")
    )
    cards = [
        _kpi_card(
            "Calibration Engine", "Active CV" if is_cal else "Fallback",
            f"{cv_folds}-Fold CV Ridge" if is_cal else "Dynamic Boxleiter", f"✓ {n_anc} Anchors",
            f"Verified Anchors Only ({n_anc} titles)" if is_cal else f"Fallback ({n_anc}/{req_anc} min anchors)",
            is_blue=True, value_style="font-size:1.45rem;",
        ),
        _kpi_card(
            "CV Out-of-Fold MAPE" if is_cal else "Anchor MAPE", "Accuracy", mape_val,
            "↓ Out-of-Fold" if is_cal else "Baseline",
            f"Boxleiter Baseline: {float(base_mape):.1f}%" if cv_mape is not None and base_mape is not None else "Out-of-Fold Anchor Error",
        ),
        _kpi_card(
            "CV Out-of-Fold RMSLE" if is_cal else "Anchor RMSLE", "Log Error", rmsle_val,
            "● Scale Invariant",
            f"Baseline RMSLE: {float(base_rmsle):.3f}" if cv_rmsle is not None and base_rmsle is not None else "Log-Scale Error",
        ),
        _kpi_card(
            "CV Mean Abs. Error" if is_cal else "Anchor MAE", "Owners",
            format_compact(float(mae_raw)) if mae_raw is not None else "—", "✓ Unbiased",
            f"Excluded Outliers: {excluded}" if excluded > 0 else "Zero Target Leakage",
        ),
    ]
    render_markdown_template("kpi_grid.html", cards=cards)


def _build_svg_donut_card(
    title: str, center_label: str, center_value: str, segments: list[tuple[str, int, str]]
) -> str:
    """Build a Pepper-CRM style Bento Donut Card with centered total and dot-indicator legend."""
    return render_template(
        "svg_donut_card.html",
        donut=_prepare_donut_context(title, center_label, center_value, segments),
    )


def render_bento_summary_and_donuts(
    median_paid_owners: int,
    median_paid_price: float,
    avg_review_score: float,
    sentiment_segments: list[tuple[str, int, str]],
    quadrant_segments: list[tuple[str, int, str]],
    price_segments: list[tuple[str, int, str]],
) -> None:
    """Render Pepper CRM 4-card Summary + 3 Donut Ring Bento Row."""
    donuts = [
        _prepare_donut_context("Review Score Tiers", "Total", str(sum(c for _, c, _ in sentiment_segments)), sentiment_segments),
        _prepare_donut_context("Subgenre Quadrants", "Subgenres", str(sum(c for _, c, _ in quadrant_segments)), quadrant_segments),
        _prepare_donut_context("Price Tier Split", "Catalog", str(sum(c for _, c, _ in price_segments)), price_segments),
    ]
    render_markdown_template(
        "bento_summary_and_donuts.html",
        median_paid_owners_compact=format_compact(median_paid_owners),
        median_paid_price_fmt=f"{median_paid_price:.2f}",
        avg_review_score_fmt=f"{avg_review_score:.1f}",
        donuts=donuts,
    )


def render_dark_cohort_card(title: str, subtitle: str, bars: list[tuple[str, float, str]]) -> None:
    """Render RelationHub-style Dark Charcoal Progress Card with dynamic column count."""
    if not bars:
        return
    display_bars = bars[:6]
    n_cols = len(display_bars)
    max_val = max((v for _, v, _ in display_bars), default=1.0) or 1.0
    max_idx = max(range(n_cols), key=lambda i: display_bars[i][1])
    columns = [
        {
            "label": label, "callout": callout_text,
            "pct_h": int(max(16.0, (val / max_val) * 100.0)), "is_active": idx == max_idx,
        }
        for idx, (label, val, callout_text) in enumerate(display_bars)
    ]
    render_markdown_template("dark_cohort_card.html", title=title, subtitle=subtitle, n_cols=n_cols, columns=columns)


def render_single_game_hero_card(g_row: dict[str, Any]) -> None:
    """Render a responsive RelationHub 'Balance' + Steam Banner Hero Card for the Game Inspector."""
    app_id = int(g_row["app_id"])
    dev = str(g_row.get("developer") or "Unknown Studio")
    price, is_free = float(g_row.get("price_usd") or 0.0), bool(g_row.get("is_free"))
    gross, net = float(g_row.get("gross_revenue_usd") or 0.0), float(g_row.get("net_revenue_usd") or 0.0)
    milestone = g_row.get("confirmed_milestone_owners")

    show_seg_bar = gross > 0 and not is_free
    net_pct = valve_pct = vat_pct = 0.0
    if show_seg_bar:
        vat_refunds = max(0.0, gross * (1.0 - REFUND_AND_VAT_FACTOR))
        valve_cut = max(0.0, gross - net - vat_refunds)
        net_pct, valve_pct = round((net / gross) * 100.0, 1), round((valve_cut / gross) * 100.0, 1)
        vat_pct = round(max(0.0, 100.0 - net_pct - valve_pct), 1)

    render_markdown_template(
        "single_game_hero_card.html",
        app_id=app_id,
        banner_url=f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{app_id}/header.jpg",
        name=str(g_row.get("name") or "Unknown"), dev=dev, pub=str(g_row.get("publisher") or dev),
        year=g_row.get("release_year") or "N/A",
        price_str="Free-to-Play" if is_free or price <= 0 else f"${price:.2f} USD",
        ms_badge_cls="sp-pill sp-pill-emerald" if milestone else "sp-pill sp-pill-blue",
        ms_badge_text=f"✓ Verified: {int(milestone):,}" if milestone else "Hybrid ML + Boxleiter",
        tags=[t.strip() for t in str(g_row.get("top_tags") or "").split(",") if t.strip()][:5],
        p10_compact=format_compact(int(g_row.get("estimated_owners_p10") or 0)),
        p50_compact=format_compact(int(g_row.get("estimated_owners_p50") or 0)),
        p90_compact=format_compact(int(g_row.get("estimated_owners_p90") or 0)),
        gross_compact=format_compact(gross, "$"), net_compact=format_compact(net, "$"),
        deductions_compact=format_compact(max(0.0, gross - net), "$"),
        ccu_fmt=f"{int(g_row.get('current_ccu') or 0):,}",
        reviews_compact=format_compact(int(g_row.get("total_reviews") or 0)),
        score_fmt=f"{float(g_row.get('review_score_pct') or 0.0):.1f}",
        headline=str(g_row.get("milestone_headline") or "Calibrated via Reviews + CCU + Playtime"),
        show_seg_bar=show_seg_bar, net_pct=f"{net_pct:.1f}", valve_pct=f"{valve_pct:.1f}", vat_pct=f"{vat_pct:.1f}",
    )


def render_ccu_velocity_card(velocity_rows: list[dict[str, Any]], max_snapshots: int = 1) -> None:
    """Render an Executive Bento card summarizing historical CCU velocity (7d / 30d momentum)."""
    if not velocity_rows:
        return
    multi_sync = max_snapshots >= 2
    items: list[dict[str, Any]] = []
    for r in velocity_rows[:7]:
        app_id, name = int(r["app_id"]), str(r.get("name") or f"App #{r['app_id']}")
        latest_ccu, snaps = int(r.get("latest_ccu") or 0), int(r.get("snapshots_count") or 1)
        m7, m30, m_prev = r.get("momentum_7d_pct"), r.get("momentum_30d_pct"), r.get("momentum_prev_pct")
        vel = r.get("ccu_velocity_per_day")

        primary_pct = m7 if m7 is not None else (m30 if m30 is not None else m_prev)
        window_lbl = "7d" if m7 is not None else ("30d" if m30 is not None else "prev")
        if primary_pct is not None:
            pct_f = float(primary_pct)
            pill_cls = "sp-pill sp-pill-emerald" if pct_f >= 0 else "sp-pill sp-pill-rose"
            pill_txt = f"{window_lbl} {pct_f:+.1f}%"
        else:
            pill_cls, pill_txt = "sp-pill sp-pill-slate", f"{snaps} snap"

        if m30 is not None and m7 is not None:
            sub_txt = f"30d: {float(m30):+.1f}% • {float(vel or 0.0):+,.0f}/d"
        elif vel is not None:
            sub_txt = f"Velocity: {float(vel):+,.1f} CCU/d • {snaps} snaps"
        else:
            sub_txt = f"Peak Snapshot: {int(r.get('peak_snapshot_ccu') or latest_ccu):,} CCU"

        initials, cdn_url = steam_thumb_parts(app_id, name)
        items.append(
            {
                "name": name, "initials": initials, "cdn_url": cdn_url, "sub_txt": sub_txt,
                "latest_ccu_fmt": f"{latest_ccu:,}", "pill_cls": pill_cls, "pill_txt": pill_txt,
            }
        )

    render_markdown_template(
        "ccu_velocity_card.html",
        multi_sync=multi_sync,
        badge_txt=f"{max_snapshots} Syncs • 7d / 30d" if multi_sync else "1 Sync Baseline",
        badge_bg="#D9F938" if multi_sync else "#F1F5F9",
        badge_fg="#141619" if multi_sync else "#475569",
        items=items,
    )


def render_yearly_momentum_strip(momentum_rows: list[dict[str, Any]]) -> None:
    """Render an Executive Bento strip contrasting Rising vs. Declining subgenres across release years."""
    if not momentum_rows:
        return
    rising = [r for r in momentum_rows if r.get("trend_direction") == "Rising"][:3]
    declining = sorted(
        [r for r in momentum_rows if r.get("trend_direction") == "Declining"],
        key=lambda r: float(r.get("momentum_score") or 0.0),
    )[:3]

    def _build_col(title: str, items: list[dict[str, Any]], is_rising: bool) -> dict[str, Any]:
        return {
            "title": title,
            "pill_cls": "sp-pill sp-pill-emerald" if is_rising else "sp-pill sp-pill-rose",
            "accent": "#10B981" if is_rising else "#EF4444",
            "entries": [
                {
                    "tag": str(r["tag"]),
                    "span": f"{int(r['first_year'])}–{int(r['latest_year'])}",
                    "med_recent": format_compact(float(r.get("recent_median_net_rev_usd") or 0.0), "$"),
                    "sup_delta_fmt": f"{float(r.get('supply_change_pct') or 0.0):+.0f}%",
                    "rev_delta_fmt": f"{float(r.get('revenue_change_pct') or 0.0):+.1f}%",
                    "arrow": "↑" if float(r.get("revenue_change_pct") or 0.0) >= 0 else "↓",
                }
                for r in items
            ],
        }

    render_markdown_template(
        "yearly_momentum_strip.html",
        columns=[
            _build_col("📈 Rising Subgenres (Release-Year Momentum)", rising, True),
            _build_col("📉 Cooling / Declining Subgenres", declining, False),
        ],
    )
