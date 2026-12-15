"""Executive SaaS leaderboard tables, celebratory milestone feeds, and spotlight card grids."""

from __future__ import annotations

from typing import Any

from steampulse.dashboard.components._common import (
    format_compact,
    render_markdown_template,
    steam_thumb_parts,
)


def render_milestone_spotlight_grid(spotlight_rows: list[dict[str, Any]]) -> None:
    """Render Bento cards with Steam header artwork and verified sales milestone badges."""
    if not spotlight_rows:
        return
    cards: list[dict[str, Any]] = []
    for item in spotlight_rows[:8]:
        app_id = int(item["app_id"])
        kind = str(item.get("extracted_milestone_kind") or "copies_sold")
        if kind == "dlc_milestone":
            pill_cls, pill_txt = "sp-pill sp-pill-purple", "DLC Expansion"
        elif kind == "copies_sold":
            pill_cls, pill_txt = "sp-pill sp-pill-emerald", "Copies Sold"
        else:
            pill_cls, pill_txt = "sp-pill sp-pill-blue", "Players Reached"

        cards.append(
            {
                "app_id": app_id,
                "name": str(item["name"]),
                "ms_val_fmt": f"{int(item['extracted_sales_milestone']):,}",
                "title": str(item.get("title") or ""),
                "date_str": str(item.get("published_at") or "")[:10],
                "banner_url": f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{app_id}/header.jpg",
                "pill_cls": pill_cls,
                "pill_txt": pill_txt,
            }
        )
    render_markdown_template("milestone_spotlight_grid.html", cards=cards)


def render_saas_games_table(
    rows: list[dict[str, Any]],
    table_title: str = "Steam Top Sellers & Hybrid Revenue Leaderboard",
) -> None:
    """Render a Pepper-CRM & RelationHub style rich SaaS HTML table with fallback Steam thumbnails."""
    prepared_rows: list[dict[str, Any]] = []
    for idx, r in enumerate(rows):
        app_id = int(r["app_id"])
        rank = r.get("top_seller_rank")
        if rank:
            rank_str = f"#{rank}"
        elif str(r.get("data_source") or "") == "broad_sample":
            rank_str = "Sample"
        else:
            rank_str = "Bench"

        name = str(r.get("name") or "Unknown")
        dev = str(r.get("developer") or r.get("publisher") or "Steam Studio")[:26]
        is_free = bool(r.get("is_free"))
        price_val = float(r.get("price_usd") or 0.0)
        score = float(r.get("review_score_pct") or 0.0)
        owners_p50 = int(r.get("estimated_owners_p50") or 0)
        milestone = r.get("confirmed_milestone_owners")

        if milestone:
            stage_pill_cls = "sp-pill sp-pill-emerald"
            stage_pill_txt = f"✓ Verified ({format_compact(milestone)})"
        elif is_free:
            stage_pill_cls = "sp-pill sp-pill-purple"
            stage_pill_txt = "F2P Telemetry"
        elif owners_p50 >= 2_000_000:
            stage_pill_cls = "sp-pill sp-pill-blue"
            stage_pill_txt = "Blockbuster ML"
        else:
            stage_pill_cls = "sp-pill sp-pill-amber"
            stage_pill_txt = "Residual ML"

        if score >= 85:
            flag_cls, flag_sym = "sp-flag-circle sp-flag-top", "★"
        elif score >= 70:
            flag_cls, flag_sym = "sp-flag-circle sp-flag-good", "✓"
        else:
            flag_cls, flag_sym = "sp-flag-circle sp-flag-mid", "!"

        initials, cdn_url = steam_thumb_parts(app_id, name)
        prepared_rows.append(
            {
                "row_cls": "sp-row-featured" if idx < 3 else "",
                "rank_str": rank_str,
                "initials": initials,
                "cdn_url": cdn_url,
                "name": name,
                "dev": dev,
                "year": r.get("release_year") or "—",
                "stage_pill_cls": stage_pill_cls,
                "stage_pill_txt": stage_pill_txt,
                "flag_cls": flag_cls,
                "flag_sym": flag_sym,
                "score_fmt": f"{score:.1f}",
                "reviews_compact": format_compact(int(r.get("total_reviews") or 0)),
                "tags": [t.strip() for t in str(r.get("top_tags") or "").split(",") if t.strip()][:2],
                "price_str": "Free" if is_free or price_val <= 0 else f"${price_val:.2f}",
                "ccu_fmt": f"{int(r.get('current_ccu') or 0):,}",
                "owners_p50_fmt": f"{owners_p50:,}",
                "net_rev_fmt": f"{float(r.get('net_revenue_usd') or 0.0):,.0f}",
            }
        )

    render_markdown_template(
        "saas_games_table.html",
        table_title=table_title,
        rows=prepared_rows,
    )


def render_milestone_feed_list(rows: list[dict[str, Any]], limit: int = 12) -> None:
    """Render RelationHub 'Leads list' / Event Dashboard 'Recent Sells' style announcement feed."""
    if not rows:
        return
    items: list[dict[str, Any]] = []
    for idx, r in enumerate(rows[:limit]):
        app_id = int(r["app_id"])
        name = str(r.get("name") or "Steam Title")
        kind = str(r.get("extracted_milestone_kind") or "copies_sold")
        if kind == "dlc_milestone":
            badge_label = "DLC Expansion"
        elif kind == "copies_sold":
            badge_label = "Copies Sold"
        else:
            badge_label = "Players Reached"

        is_first = idx == 0
        if is_first:
            row_style = (
                "background: linear-gradient(90deg, #1868DB 0%, #2563EB 100%); "
                "color: #FFFFFF; border-radius: 12px; padding: 11px 14px; margin-bottom: 6px; "
                "display: flex; align-items: center; justify-content: space-between; gap: 12px;"
            )
            name_color, sub_color, val_color = "#FFFFFF", "rgba(255,255,255,0.82)", "#FFFFFF"
        else:
            row_style = (
                "background: #FFFFFF; border-bottom: 1px solid #F1F5F9; "
                "padding: 10px 12px; display: flex; align-items: center; "
                "justify-content: space-between; gap: 12px;"
            )
            name_color, sub_color, val_color = "#0F172A", "#64748B", "#0F172A"

        initials, cdn_url = steam_thumb_parts(app_id, name)
        items.append(
            {
                "is_first": is_first,
                "row_style": row_style,
                "name_color": name_color,
                "sub_color": sub_color,
                "val_color": val_color,
                "initials": initials,
                "cdn_url": cdn_url,
                "name": name,
                "title": str(r.get("title") or "")[:72],
                "date_str": str(r.get("published_at") or "")[:10],
                "badge_label": badge_label,
                "ms_val_fmt": f"{int(r.get('extracted_sales_milestone') or 0):,}",
            }
        )

    render_markdown_template("milestone_feed_list.html", items=items)
