"""Executive SaaS UI/UX components, SVG charts, and Bento cards for SteamPulse."""

from __future__ import annotations

import html
import math
from typing import Any

import plotly.graph_objects as go
import streamlit as st

from steampulse.config import REFUND_AND_VAT_FACTOR


def _clean_html(raw: str) -> str:
    """Collapse indentation so Streamlit Markdown never treats HTML lines as code blocks."""
    return "\n".join(line.strip() for line in raw.splitlines() if line.strip())


def format_compact(num: float | None, prefix: str = "") -> str:
    """Format large numbers compactly (e.g., $6.42B, 30.0M, 500K)."""
    if num is None:
        return "—"
    val = float(num)
    if abs(val) >= 1_000_000_000:
        return f"{prefix}{val / 1_000_000_000:.2f}B"
    if abs(val) >= 1_000_000:
        return f"{prefix}{val / 1_000_000:.2f}M"
    if abs(val) >= 1_000:
        return f"{prefix}{val / 1_000:.1f}K"
    return f"{prefix}{val:,.0f}"


def _short_price_tier_label(raw_bracket: str) -> str:
    """Map verbose price bracket strings to crisp chart axis labels."""
    low = raw_bracket.lower()
    if "free" in low or "$0" in low:
        return "F2P ($0)"
    if "<$15" in low or "indie" in low:
        return "Indie <$15"
    if "15" in low and "29" in low:
        return "Mid $15–29"
    if "30" in low and "49" in low:
        return "AA $30–49"
    if "50+" in low or "aaa" in low:
        return "AAA $50+"
    # Strip leading numbering like "1. "
    parts = raw_bracket.split(". ", 1)
    return parts[1][:12] if len(parts) > 1 else raw_bracket[:12]


def _steam_thumb_html(app_id: int, name: str, width: int = 64, height: int = 32) -> str:
    """Render a Steam capsule thumbnail with graceful monogram fallback if ORB/CDN blocks it."""
    safe_name = html.escape(name)
    initials = "".join(w[0] for w in name.split()[:2] if w).upper() or "SP"
    cdn_url = (
        f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/"
        f"{app_id}/capsule_sm_120.jpg"
    )
    return (
        f'<div style="position:relative; width:{width}px; height:{height}px; border-radius:7px; '
        f'background:linear-gradient(135deg,#1E293B,#0F172A); color:#D9F938; font-weight:800; '
        f'font-size:0.72rem; display:flex; align-items:center; justify-content:center; '
        f'overflow:hidden; flex-shrink:0; border:1px solid #E2E8F0;">'
        f'<span>{html.escape(initials)}</span>'
        f'<img src="{cdn_url}" alt="{safe_name}" loading="lazy" '
        f'onerror="this.style.display=\'none\'" '
        f'style="position:absolute; inset:0; width:100%; height:100%; object-fit:cover;" />'
        f"</div>"
    )


def inject_custom_css() -> None:
    """Inject modern SaaS Bento UI/UX stylesheet with full-width layout and high-contrast controls."""
    css = """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
        color: #0F172A;
    }

    /* Main App Canvas — Force true full-width container across all Streamlit versions */
    .stApp {
        background-color: #F4F7FB !important;
    }
    .block-container,
    [data-testid="stMainBlockContainer"] {
        max-width: 100% !important;
        width: 100% !important;
        padding-top: 1.25rem !important;
        padding-bottom: 2.5rem !important;
        padding-left: 2rem !important;
        padding-right: 2rem !important;
    }

    /* Hide Streamlit default chrome & Deploy button for a clean SaaS finish */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    [data-testid="stAppDeployButton"],
    .stDeployButton {
        display: none !important;
    }
    header[data-testid="stHeader"] {
        background: rgba(244, 247, 251, 0.85) !important;
        backdrop-filter: blur(8px);
        height: 2.6rem !important;
    }

    /* Wrap every Plotly chart cleanly in a white Bento card */
    div[data-testid="stPlotlyChart"] {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 16px;
        padding: 12px 14px 6px 14px;
        box-shadow: 0 4px 20px -4px rgba(15, 23, 42, 0.04);
        margin-bottom: 16px;
        overflow: hidden;
    }

    /* Crisp white styling for native Streamlit filter widgets on light canvas */
    div[data-testid="stSelectbox"] > div > div,
    div[data-testid="stTextInput"] > div > div,
    div[data-testid="stMultiSelect"] > div > div {
        background-color: #FFFFFF !important;
        border-radius: 10px !important;
        border-color: #DCE3EE !important;
    }

    /* =========================================================================
       DARK CHARCOAL SIDEBAR (RelationHub & Pepper CRM Style)
       ========================================================================= */
    section[data-testid="stSidebar"] {
        background-color: #141619 !important;
        border-right: 1px solid #23272F !important;
        min-width: 256px !important;
        max-width: 280px !important;
    }
    section[data-testid="stSidebar"] * {
        color: #E2E8F0 !important;
    }
    section[data-testid="stSidebar"] .stCaption,
    section[data-testid="stSidebar"] small {
        color: #94A3B8 !important;
        letter-spacing: 0.06em !important;
        font-weight: 700 !important;
        font-size: 0.70rem !important;
    }
    section[data-testid="stSidebar"] hr {
        border-color: rgba(148, 163, 184, 0.16) !important;
        margin: 14px 0 !important;
    }

    /* Sidebar Radio Navigation styled as sleek SaaS menu items (hide native radio circles) */
    section[data-testid="stSidebar"] div[role="radiogroup"] {
        gap: 6px !important;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] > label {
        background: rgba(255, 255, 255, 0.03) !important;
        border: 1px solid rgba(255, 255, 255, 0.06) !important;
        border-radius: 10px !important;
        padding: 10px 14px !important;
        transition: all 0.18s ease !important;
        cursor: pointer !important;
        width: 100% !important;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] > label > div:first-child,
    section[data-testid="stSidebar"] label[data-baseweb="radio"] > div:first-child {
        display: none !important;
        width: 0 !important;
        margin: 0 !important;
        padding: 0 !important;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:hover {
        background: rgba(217, 249, 56, 0.10) !important;
        border-color: rgba(217, 249, 56, 0.35) !important;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:checked) {
        background: rgba(217, 249, 56, 0.16) !important;
        border: 1px solid #D9F938 !important;
        box-shadow: 0 0 18px rgba(217, 249, 56, 0.12) !important;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:checked) p {
        color: #D9F938 !important;
        font-weight: 700 !important;
    }

    /* Fix dark sidebar NumberInput & Stepper (- / +) button contrast */
    section[data-testid="stSidebar"] div[data-testid="stNumberInputContainer"] {
        background-color: #1E2229 !important;
        border: 1px solid #333A48 !important;
        border-radius: 10px !important;
        overflow: hidden !important;
    }
    section[data-testid="stSidebar"] input {
        background-color: #1E2229 !important;
        color: #F8FAFC !important;
        border: none !important;
    }
    section[data-testid="stSidebar"] button[data-testid="stNumberInputStepDown"],
    section[data-testid="stSidebar"] button[data-testid="stNumberInputStepUp"] {
        background-color: #262B36 !important;
        color: #F8FAFC !important;
        border-left: 1px solid #333A48 !important;
    }
    section[data-testid="stSidebar"] button[data-testid="stNumberInputStepDown"]:hover,
    section[data-testid="stSidebar"] button[data-testid="stNumberInputStepUp"]:hover {
        background-color: #363D4D !important;
    }
    section[data-testid="stSidebar"] button[data-testid="stNumberInputStepDown"] svg,
    section[data-testid="stSidebar"] button[data-testid="stNumberInputStepUp"] svg {
        fill: #F8FAFC !important;
        color: #F8FAFC !important;
    }
    section[data-testid="stSidebar"] details {
        background: #1B1F27 !important;
        border: 1px solid #2A303C !important;
        border-radius: 10px !important;
    }
    section[data-testid="stSidebar"] button[kind="primary"] {
        background: linear-gradient(135deg, #D9F938 0%, #B8E619 100%) !important;
        color: #141619 !important;
        border: none !important;
        font-weight: 800 !important;
        border-radius: 10px !important;
    }
    section[data-testid="stSidebar"] button[kind="primary"] * {
        color: #141619 !important;
        font-weight: 800 !important;
    }
    section[data-testid="stSidebar"] button[kind="secondary"] {
        background: #1E2229 !important;
        border: 1px solid #333A48 !important;
        border-radius: 10px !important;
    }
    section[data-testid="stSidebar"] button[kind="secondary"]:hover {
        border-color: #D9F938 !important;
    }

    /* =========================================================================
       TOP EXECUTIVE HEADER BAR (Flex-wrap safe, zero collision)
       ========================================================================= */
    .sp-topbar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 14px 20px;
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 16px;
        padding: 16px 22px;
        margin-bottom: 18px;
        box-shadow: 0 4px 20px -4px rgba(15, 23, 42, 0.04);
    }
    .sp-topbar-left {
        display: flex;
        align-items: center;
        gap: 14px;
        min-width: 0;
        flex: 1 1 320px;
    }
    .sp-logo-badge {
        width: 44px;
        height: 44px;
        border-radius: 12px;
        background: #141619;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.25rem;
        flex-shrink: 0;
        border: 2px solid #D9F938;
    }
    .sp-topbar-title {
        font-size: 1.38rem;
        font-weight: 800;
        color: #0F172A;
        letter-spacing: -0.025em;
        margin: 0;
        line-height: 1.2;
    }
    .sp-topbar-sub {
        font-size: 0.82rem;
        color: #64748B;
        font-weight: 500;
        margin-top: 2px;
        line-height: 1.35;
    }
    .sp-topbar-right {
        display: flex;
        align-items: center;
        gap: 10px;
        flex-wrap: wrap;
        flex-shrink: 0;
    }
    .sp-live-pill {
        display: inline-flex;
        align-items: center;
        gap: 7px;
        background: #F0FDF4;
        border: 1px solid #BBF7D0;
        color: #15803D;
        font-size: 0.76rem;
        font-weight: 700;
        padding: 6px 13px;
        border-radius: 999px;
        white-space: nowrap;
    }
    .sp-live-dot {
        width: 8px;
        height: 8px;
        background: #22C55E;
        border-radius: 50%;
        box-shadow: 0 0 0 3px rgba(34, 197, 94, 0.25);
        flex-shrink: 0;
    }
    .sp-dark-pill {
        display: inline-flex;
        align-items: center;
        gap: 7px;
        background: #141619;
        color: #F8FAFC;
        font-size: 0.76rem;
        font-weight: 600;
        padding: 7px 14px;
        border-radius: 10px;
        white-space: nowrap;
    }

    /* =========================================================================
       ROW 1: HERO SPARKLINE KPI CARDS (Responsive auto-fit, non-overlapping wave)
       ========================================================================= */
    .sp-kpi-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(225px, 1fr));
        gap: 16px;
        margin-bottom: 18px;
    }
    .sp-kpi-card {
        position: relative;
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 16px;
        padding: 18px 20px 44px 20px;
        overflow: hidden;
        box-shadow: 0 4px 20px -4px rgba(15, 23, 42, 0.04);
        transition: transform 0.18s ease, box-shadow 0.18s ease;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        min-height: 164px;
    }
    .sp-kpi-card:hover {
        transform: translateY(-2px);
        box-shadow: 0 10px 26px -6px rgba(15, 23, 42, 0.09);
    }
    .sp-kpi-card-blue {
        background: linear-gradient(135deg, #1868DB 0%, #2563EB 55%, #1D4ED8 100%);
        border: 1px solid #1D4ED8;
        color: #FFFFFF;
        box-shadow: 0 10px 25px -5px rgba(37, 99, 235, 0.32);
    }
    .sp-kpi-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 8px;
        z-index: 2;
    }
    .sp-kpi-title {
        font-size: 0.80rem;
        font-weight: 700;
        color: #334155;
        letter-spacing: -0.01em;
    }
    .sp-kpi-card-blue .sp-kpi-title {
        color: rgba(255, 255, 255, 0.90);
        text-transform: uppercase;
        letter-spacing: 0.03em;
        font-size: 0.72rem;
    }
    .sp-kpi-year {
        font-size: 0.71rem;
        font-weight: 700;
        color: #64748B;
        background: #F8FAFC;
        padding: 3px 8px;
        border-radius: 6px;
        border: 1px solid #E2E8F0;
        white-space: nowrap;
        flex-shrink: 0;
    }
    .sp-kpi-card-blue .sp-kpi-year {
        background: rgba(255, 255, 255, 0.18);
        color: #FFFFFF;
        border-color: rgba(255, 255, 255, 0.28);
    }
    .sp-kpi-body {
        z-index: 2;
        margin: 12px 0 8px 0;
    }
    .sp-kpi-value {
        font-size: clamp(1.55rem, 2.1vw, 2.15rem);
        font-weight: 800;
        color: #0F172A;
        letter-spacing: -0.03em;
        line-height: 1.1;
        white-space: nowrap;
        font-variant-numeric: tabular-nums;
    }
    .sp-kpi-card-blue .sp-kpi-value {
        color: #FFFFFF;
    }
    .sp-kpi-footer {
        z-index: 2;
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 6px 8px;
        font-size: 0.75rem;
    }
    .sp-kpi-delta {
        display: inline-flex;
        align-items: center;
        gap: 4px;
        background: #ECFDF5;
        color: #059669;
        font-weight: 700;
        padding: 3px 8px;
        border-radius: 6px;
        font-size: 0.72rem;
        white-space: nowrap;
    }
    .sp-kpi-card-blue .sp-kpi-delta {
        background: rgba(255, 255, 255, 0.22);
        color: #FFFFFF;
    }
    .sp-kpi-sub {
        color: #64748B;
        font-weight: 500;
        font-size: 0.73rem;
        line-height: 1.25;
    }
    .sp-kpi-card-blue .sp-kpi-sub {
        color: rgba(255, 255, 255, 0.85);
    }
    .sp-kpi-spark {
        position: absolute;
        bottom: 0;
        left: 0;
        width: 100%;
        height: 40px;
        z-index: 1;
        pointer-events: none;
        opacity: 0.78;
    }

    /* =========================================================================
       ROW 2: PEPPER CRM SUMMARY + 3 DONUT RING CARDS (Responsive auto-fit)
       ========================================================================= */
    .sp-bento-row4 {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(235px, 1fr));
        gap: 14px;
        margin-bottom: 20px;
    }
    .sp-bento-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 16px;
        padding: 18px 20px;
        box-shadow: 0 4px 20px -4px rgba(15, 23, 42, 0.04);
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }
    .sp-bento-card-title {
        font-size: 0.94rem;
        font-weight: 700;
        color: #0F172A;
        margin-bottom: 14px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
    }
    .sp-summary-list {
        display: flex;
        flex-direction: column;
        gap: 11px;
    }
    .sp-summary-item {
        display: flex;
        align-items: center;
        gap: 12px;
    }
    .sp-summary-icon {
        width: 36px;
        height: 36px;
        border-radius: 50%;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 0.95rem;
        flex-shrink: 0;
    }
    .sp-summary-label {
        font-size: 0.74rem;
        color: #64748B;
        font-weight: 500;
        line-height: 1.2;
    }
    .sp-summary-val {
        font-size: 1.02rem;
        font-weight: 800;
        color: #0F172A;
        line-height: 1.25;
        font-variant-numeric: tabular-nums;
    }

    /* Donut Layout inside Bento Card */
    .sp-donut-wrap {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 14px;
        margin: auto 0;
    }
    .sp-donut-svg-box {
        position: relative;
        width: 108px;
        height: 108px;
        flex-shrink: 0;
    }
    .sp-donut-center {
        position: absolute;
        inset: 0;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        text-align: center;
        pointer-events: none;
    }
    .sp-donut-center-lbl {
        font-size: 0.64rem;
        color: #64748B;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.03em;
    }
    .sp-donut-center-num {
        font-size: 1.18rem;
        font-weight: 800;
        color: #0F172A;
        line-height: 1.15;
    }
    .sp-donut-legend {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 9px 10px;
        flex: 1;
        min-width: 0;
    }
    .sp-legend-item {
        display: flex;
        flex-direction: column;
        min-width: 0;
    }
    .sp-legend-top {
        display: flex;
        align-items: center;
        gap: 5px;
        font-size: 0.71rem;
        color: #64748B;
        font-weight: 600;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .sp-legend-dot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        flex-shrink: 0;
    }
    .sp-legend-num {
        font-size: 0.90rem;
        font-weight: 800;
        color: #0F172A;
        padding-left: 12px;
        line-height: 1.2;
        font-variant-numeric: tabular-nums;
    }

    /* =========================================================================
       DARK RELATIONHUB FEATURE CARD ("Net Revenue Velocity by Price Tier")
       ========================================================================= */
    .sp-dark-card {
        background: #141619;
        border: 1px solid #262A33;
        border-radius: 18px;
        padding: 22px 24px;
        color: #F8FAFC;
        box-shadow: 0 12px 28px -6px rgba(15, 23, 42, 0.16);
        height: 100%;
    }
    .sp-dark-card-top {
        display: flex;
        align-items: flex-start;
        justify-content: space-between;
        gap: 12px;
        margin-bottom: 18px;
    }
    .sp-dark-card-title {
        font-size: 1.05rem;
        font-weight: 700;
        color: #FFFFFF;
    }
    .sp-dark-card-sub {
        font-size: 0.80rem;
        color: #94A3B8;
        margin-top: 3px;
    }
    .sp-dark-badge {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        background: #D9F938;
        color: #141619;
        font-size: 0.72rem;
        font-weight: 800;
        padding: 4px 10px;
        border-radius: 999px;
        white-space: nowrap;
        flex-shrink: 0;
    }
    .sp-bar-columns {
        display: grid;
        gap: 14px;
        align-items: end;
        height: 185px;
        padding-top: 32px;
        border-bottom: 1px solid rgba(148, 163, 184, 0.16);
    }
    .sp-bar-col {
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: flex-end;
        height: 100%;
        position: relative;
    }
    .sp-bar-fill {
        width: 100%;
        max-width: 56px;
        border-radius: 10px 10px 4px 4px;
        background: #272B33;
    }
    .sp-bar-fill.active {
        background: repeating-linear-gradient(
            -45deg,
            #D9F938,
            #D9F938 6px,
            #C5E824 6px,
            #C5E824 12px
        );
        box-shadow: 0 0 22px rgba(217, 249, 56, 0.28);
    }
    .sp-bar-callout {
        position: absolute;
        top: -30px;
        background: #FFFFFF;
        color: #0F172A;
        font-size: 0.70rem;
        font-weight: 800;
        padding: 3px 9px;
        border-radius: 6px;
        white-space: nowrap;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.30);
    }
    .sp-bar-labels {
        display: grid;
        gap: 14px;
        margin-top: 10px;
        text-align: center;
        font-size: 0.73rem;
        color: #94A3B8;
        font-weight: 600;
    }

    /* =========================================================================
       RICH SAAS LEADERBOARD TABLE (Full-width responsive scroll container)
       ========================================================================= */
    .sp-table-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 16px;
        padding: 0;
        overflow: hidden;
        box-shadow: 0 4px 20px -4px rgba(15, 23, 42, 0.04);
        margin-bottom: 20px;
    }
    .sp-table-toolbar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 10px;
        padding: 15px 20px;
        border-bottom: 1px solid #F1F5F9;
        background: #FFFFFF;
    }
    .sp-table-title {
        font-size: 1.0rem;
        font-weight: 700;
        color: #0F172A;
        display: flex;
        align-items: center;
        gap: 10px;
        flex-wrap: wrap;
    }
    .sp-table-count {
        background: #EFF6FF;
        color: #2563EB;
        font-size: 0.73rem;
        font-weight: 700;
        padding: 3px 10px;
        border-radius: 999px;
        white-space: nowrap;
    }
    .sp-table-scroll {
        overflow-x: auto;
        max-height: 540px;
        overflow-y: auto;
    }
    table.sp-saas-table {
        width: 100%;
        border-collapse: collapse;
        font-size: 0.81rem;
    }
    table.sp-saas-table thead th {
        position: sticky;
        top: 0;
        background: #F8FAFC;
        color: #64748B;
        font-size: 0.69rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        padding: 10px 10px;
        text-align: left;
        border-bottom: 1px solid #E2E8F0;
        white-space: nowrap;
        z-index: 3;
    }
    table.sp-saas-table tbody tr {
        border-bottom: 1px solid #F1F5F9;
        transition: background 0.14s ease;
    }
    table.sp-saas-table tbody tr:hover {
        background: #F8FAFC;
    }
    table.sp-saas-table tbody tr.sp-row-featured {
        background: linear-gradient(90deg, rgba(37, 99, 235, 0.05) 0%, rgba(255, 255, 255, 0) 100%);
    }
    table.sp-saas-table td {
        padding: 9px 10px;
        vertical-align: middle;
        color: #1E293B;
    }
    .sp-game-cell {
        display: flex;
        align-items: center;
        gap: 9px;
        min-width: 175px;
    }
    .sp-game-name {
        font-weight: 700;
        color: #0F172A;
        font-size: 0.85rem;
        line-height: 1.2;
    }
    .sp-game-sub {
        font-size: 0.72rem;
        color: #64748B;
        margin-top: 2px;
        white-space: nowrap;
    }

    /* Colored Status & Stage Pills */
    .sp-pill {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        padding: 4px 10px;
        border-radius: 999px;
        font-size: 0.71rem;
        font-weight: 700;
        white-space: nowrap;
    }
    .sp-pill-emerald { background: #DCFCE7; color: #15803D; }
    .sp-pill-blue    { background: #DBEAFE; color: #1D4ED8; }
    .sp-pill-purple  { background: #F3E8FF; color: #7E22CE; }
    .sp-pill-amber   { background: #FEF3C7; color: #B45309; }
    .sp-pill-rose    { background: #FEE2E2; color: #B91C1C; }
    .sp-pill-dark    { background: #18181B; color: #F8FAFC; border-radius: 6px; }
    .sp-pill-slate   { background: #F1F5F9; color: #475569; }

    /* Sentiment Flag Circle */
    .sp-flag-circle {
        width: 26px;
        height: 26px;
        border-radius: 50%;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        font-size: 0.74rem;
        font-weight: 700;
        flex-shrink: 0;
    }
    .sp-flag-top  { background: #ECFDF5; border: 1.5px solid #10B981; color: #059669; }
    .sp-flag-good { background: #EFF6FF; border: 1.5px solid #3B82F6; color: #2563EB; }
    .sp-flag-mid  { background: #FFFBEB; border: 1.5px solid #F59E0B; color: #D97706; }

    .sp-num-bold {
        font-weight: 800;
        color: #0F172A;
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
    }
    .sp-num-rev {
        font-weight: 800;
        color: #059669;
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
    }

    /* =========================================================================
       MILESTONE SPOTLIGHT BENTO CARDS (Responsive auto-fit)
       ========================================================================= */
    .sp-ms-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
        gap: 16px;
        margin-bottom: 20px;
    }
    .sp-ms-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 16px;
        overflow: hidden;
        box-shadow: 0 4px 20px -4px rgba(15, 23, 42, 0.05);
        transition: transform 0.18s ease, box-shadow 0.18s ease;
        display: flex;
        flex-direction: column;
    }
    .sp-ms-card:hover {
        transform: translateY(-3px);
        box-shadow: 0 12px 28px -6px rgba(15, 23, 42, 0.10);
    }
    .sp-ms-banner {
        position: relative;
        height: 92px;
        background-color: #141619;
        background-size: cover;
        background-position: center;
        display: flex;
        align-items: flex-end;
        padding: 10px 14px;
    }
    .sp-ms-banner::after {
        content: "";
        position: absolute;
        inset: 0;
        background: linear-gradient(180deg, rgba(15,23,42,0.12) 0%, rgba(15,23,42,0.88) 100%);
    }
    .sp-ms-banner-content {
        position: relative;
        z-index: 2;
        width: 100%;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
    }
    .sp-ms-gamename {
        color: #FFFFFF;
        font-weight: 800;
        font-size: 0.85rem;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .sp-ms-body {
        padding: 14px 16px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        flex: 1;
    }
    .sp-ms-number {
        font-size: 1.6rem;
        font-weight: 800;
        color: #0F172A;
        letter-spacing: -0.03em;
        line-height: 1.1;
        font-variant-numeric: tabular-nums;
    }
    .sp-ms-post {
        font-size: 0.76rem;
        color: #475569;
        margin-top: 6px;
        display: -webkit-box;
        -webkit-line-clamp: 2;
        -webkit-box-orient: vertical;
        overflow: hidden;
        line-height: 1.35;
    }
    .sp-ms-meta {
        margin-top: 10px;
        padding-top: 8px;
        border-top: 1px solid #F1F5F9;
        display: flex;
        align-items: center;
        justify-content: space-between;
        font-size: 0.72rem;
        color: #64748B;
        font-weight: 600;
    }

    /* Single-game inspector responsive 2-column grid */
    .sp-hero-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
        gap: 16px;
        margin-bottom: 18px;
    }
    .sp-seg-bar {
        display: flex;
        gap: 6px;
        height: 11px;
        width: 100%;
        margin-top: 14px;
    }
    .sp-seg-item {
        height: 100%;
        border-radius: 4px;
    }
    </style>
    """
    st.markdown(_clean_html(css), unsafe_allow_html=True)


def _svg_sparkline(points: list[float], stroke: str, fill_rgba: str) -> str:
    """Build a subtle bottom SVG area sparkline that never collides with card text."""
    if not points or len(points) < 2:
        points = [15, 28, 24, 42, 38, 65, 85]
    lo, hi = min(points), max(points)
    span = max(hi - lo, 1e-6)
    w, h = 320.0, 42.0
    coords: list[tuple[float, float]] = []
    for idx, val in enumerate(points):
        x = (idx / (len(points) - 1)) * w
        norm = (val - lo) / span
        y = h - (norm * 28.0 + 6.0)
        coords.append((x, y))

    path_d = f"M {coords[0][0]:.1f},{coords[0][1]:.1f}"
    for i in range(len(coords) - 1):
        x0, y0 = coords[i]
        x1, y1 = coords[i + 1]
        cx = (x0 + x1) / 2.0
        path_d += f" C {cx:.1f},{y0:.1f} {cx:.1f},{y1:.1f} {x1:.1f},{y1:.1f}"

    area_d = f"{path_d} L {w:.1f},{h:.1f} L 0,{h:.1f} Z"
    return (
        f'<svg class="sp-kpi-spark" viewBox="0 0 {w:.0f} {h:.0f}" preserveAspectRatio="none">'
        f'<path d="{area_d}" fill="{fill_rgba}" />'
        f'<path d="{path_d}" fill="none" stroke="{stroke}" stroke-width="2.0" stroke-linecap="round" />'
        f"</svg>"
    )


def render_top_header(
    title: str,
    subtitle: str,
    total_games: int,
    milestone_posts: int,
    total_ccu: int,
) -> None:
    """Render the executive top navigation bar (flex-wrap safe, zero text collision)."""
    html_block = f"""
    <div class="sp-topbar">
        <div class="sp-topbar-left">
            <div class="sp-logo-badge">⚡</div>
            <div style="min-width:0;">
                <h1 class="sp-topbar-title">{html.escape(title)}</h1>
                <div class="sp-topbar-sub">{html.escape(subtitle)}</div>
            </div>
        </div>
        <div class="sp-topbar-right">
            <div class="sp-live-pill">
                <span class="sp-live-dot"></span>
                Live Steam Telemetry • {format_compact(total_ccu)} CCU
            </div>
            <div class="sp-dark-pill">
                🏆 {milestone_posts} Milestone Posts • {total_games} Titles
            </div>
        </div>
    </div>
    """
    st.markdown(_clean_html(html_block), unsafe_allow_html=True)


def render_sparkline_kpi_row(
    total_net_rev: float,
    total_owners: int,
    total_ccu: int,
    milestone_games_count: int,
    total_anns: int,
    paid_count: int,
    f2p_count: int,
) -> None:
    """Render 4 Hero KPI Cards with subtle non-overlapping bottom SVG area sparklines."""
    svg_rev = _svg_sparkline(
        [12, 18, 25, 31, 45, 62, 88, 100],
        stroke="#2563EB",
        fill_rgba="rgba(37, 99, 235, 0.10)",
    )
    svg_sales = _svg_sparkline(
        [10, 22, 19, 36, 48, 54, 79, 95],
        stroke="#0EA5E9",
        fill_rgba="rgba(14, 165, 233, 0.10)",
    )
    svg_ccu = _svg_sparkline(
        [35, 28, 46, 40, 68, 55, 82, 76],
        stroke="#10B981",
        fill_rgba="rgba(16, 185, 129, 0.10)",
    )
    svg_blue = _svg_sparkline(
        [18, 35, 24, 52, 41, 74, 62, 92],
        stroke="rgba(255, 255, 255, 0.85)",
        fill_rgba="rgba(255, 255, 255, 0.15)",
    )

    html_block = f"""
    <div class="sp-kpi-grid">
        <div class="sp-kpi-card">
            <div class="sp-kpi-header">
                <span class="sp-kpi-title">Est. Catalog Net Revenue</span>
                <span class="sp-kpi-year">2026</span>
            </div>
            <div class="sp-kpi-body">
                <div class="sp-kpi-value">{format_compact(total_net_rev, "$")}</div>
            </div>
            <div class="sp-kpi-footer">
                <span class="sp-kpi-delta">↑ {paid_count} Paid</span>
                <span class="sp-kpi-sub">After VAT, Refunds &amp; 30% Cut</span>
            </div>
            {svg_rev}
        </div>

        <div class="sp-kpi-card">
            <div class="sp-kpi-header">
                <span class="sp-kpi-title">Total Estimated Copies Sold</span>
                <span class="sp-kpi-year">P50 Hybrid</span>
            </div>
            <div class="sp-kpi-body">
                <div class="sp-kpi-value">{format_compact(total_owners)}</div>
            </div>
            <div class="sp-kpi-footer">
                <span class="sp-kpi-delta">↑ ML + Boxleiter</span>
                <span class="sp-kpi-sub">{paid_count} Paid • {f2p_count} F2P</span>
            </div>
            {svg_sales}
        </div>

        <div class="sp-kpi-card">
            <div class="sp-kpi-header">
                <span class="sp-kpi-title">Live Concurrent Players</span>
                <span class="sp-kpi-year">Real-Time</span>
            </div>
            <div class="sp-kpi-body">
                <div class="sp-kpi-value">{format_compact(total_ccu)}</div>
            </div>
            <div class="sp-kpi-footer">
                <span class="sp-kpi-delta">● Active CCU</span>
                <span class="sp-kpi-sub">ISteamUserStats Telemetry</span>
            </div>
            {svg_ccu}
        </div>

        <div class="sp-kpi-card sp-kpi-card-blue">
            <div class="sp-kpi-header">
                <span class="sp-kpi-title">Verified Ground-Truth</span>
                <span class="sp-kpi-year">ISteamNews</span>
            </div>
            <div class="sp-kpi-body">
                <div class="sp-kpi-value">{milestone_games_count} Titles</div>
            </div>
            <div class="sp-kpi-footer">
                <span class="sp-kpi-delta">✓ {total_anns:,} Posts</span>
                <span class="sp-kpi-sub">Official Dev Milestones</span>
            </div>
            {svg_blue}
        </div>
    </div>
    """
    st.markdown(_clean_html(html_block), unsafe_allow_html=True)


def render_simulator_projection_kpis(sim_res: dict[str, Any]) -> None:
    """Render 4 dedicated Concept Simulator Projection KPI Cards (P25, P50, P75, P90)."""
    comp_cnt = int(sim_res.get("comparable_count") or 0)
    svg_p25 = _svg_sparkline(
        [15, 22, 24, 30, 32, 38, 42],
        stroke="#64748B",
        fill_rgba="rgba(100, 116, 139, 0.10)",
    )
    svg_p50 = _svg_sparkline(
        [16, 28, 35, 48, 60, 74, 92],
        stroke="rgba(255, 255, 255, 0.88)",
        fill_rgba="rgba(255, 255, 255, 0.16)",
    )
    svg_p75 = _svg_sparkline(
        [14, 24, 38, 52, 68, 82, 96],
        stroke="#10B981",
        fill_rgba="rgba(16, 185, 129, 0.10)",
    )
    svg_p90 = _svg_sparkline(
        [10, 18, 30, 44, 66, 86, 100],
        stroke="#8B5CF6",
        fill_rgba="rgba(139, 92, 246, 0.10)",
    )

    html_block = f"""
    <div class="sp-kpi-grid">
        <div class="sp-kpi-card">
            <div class="sp-kpi-header">
                <span class="sp-kpi-title">Conservative (P25)</span>
                <span class="sp-kpi-year">Downside</span>
            </div>
            <div class="sp-kpi-body">
                <div class="sp-kpi-value">{format_compact(sim_res['net_revenue_p25_usd'], '$')}</div>
            </div>
            <div class="sp-kpi-footer">
                <span class="sp-kpi-delta">{format_compact(sim_res['owners_p25'])} copies</span>
                <span class="sp-kpi-sub">Net Studio Revenue</span>
            </div>
            {svg_p25}
        </div>

        <div class="sp-kpi-card sp-kpi-card-blue">
            <div class="sp-kpi-header">
                <span class="sp-kpi-title">Expected Median (P50)</span>
                <span class="sp-kpi-year">Target</span>
            </div>
            <div class="sp-kpi-body">
                <div class="sp-kpi-value">{format_compact(sim_res['net_revenue_p50_usd'], '$')}</div>
            </div>
            <div class="sp-kpi-footer">
                <span class="sp-kpi-delta">★ {format_compact(sim_res['owners_p50'])} copies</span>
                <span class="sp-kpi-sub">{comp_cnt} Comparable Titles</span>
            </div>
            {svg_p50}
        </div>

        <div class="sp-kpi-card">
            <div class="sp-kpi-header">
                <span class="sp-kpi-title">Strong Hit (P75)</span>
                <span class="sp-kpi-year">Upside</span>
            </div>
            <div class="sp-kpi-body">
                <div class="sp-kpi-value">{format_compact(sim_res['net_revenue_p75_usd'], '$')}</div>
            </div>
            <div class="sp-kpi-footer">
                <span class="sp-kpi-delta">↑ {format_compact(sim_res['owners_p75'])} copies</span>
                <span class="sp-kpi-sub">Top Quartile Outcome</span>
            </div>
            {svg_p75}
        </div>

        <div class="sp-kpi-card">
            <div class="sp-kpi-header">
                <span class="sp-kpi-title">Breakout Hit (P90)</span>
                <span class="sp-kpi-year">Viral</span>
            </div>
            <div class="sp-kpi-body">
                <div class="sp-kpi-value">{format_compact(sim_res['net_revenue_p90_usd'], '$')}</div>
            </div>
            <div class="sp-kpi-footer">
                <span class="sp-kpi-delta">🚀 {format_compact(sim_res['owners_p90'])} copies</span>
                <span class="sp-kpi-sub">Top Decile Benchmark</span>
            </div>
            {svg_p90}
        </div>
    </div>
    """
    st.markdown(_clean_html(html_block), unsafe_allow_html=True)


def render_simulator_cohort_banner(sim_res: dict[str, Any]) -> None:
    """Render an Executive Bento cohort scope and survivorship-bias disclosure banner."""
    if not sim_res:
        return
    label = html.escape(str(sim_res.get("cohort_label") or "Top-Seller Cohort Benchmark"))
    risk = str(sim_res.get("survivorship_bias_risk") or "high").lower()
    disclaimer = html.escape(str(sim_res.get("cohort_disclaimer") or ""))
    comp_cnt = int(sim_res.get("comparable_count") or 0)
    total_cnt = int(sim_res.get("catalog_total_count") or comp_cnt)
    breakdown = sim_res.get("cohort_breakdown") or {}

    if risk == "low":
        risk_pill = '<span class="sp-pill sp-pill-emerald">Low Bias Risk</span>'
        border_accent = "#10B981"
    elif risk == "moderate":
        risk_pill = '<span class="sp-pill sp-pill-blue">Moderate Bias Risk</span>'
        border_accent = "#2563EB"
    else:
        risk_pill = '<span class="sp-pill sp-pill-amber">⚠ Top-Seller Cohort Bias</span>'
        border_accent = "#F59E0B"

    parts = [
        f"{int(breakdown.get('top_sellers', 0))} Top Sellers",
        f"{int(breakdown.get('benchmarks', 0))} Benchmarks",
        f"{int(breakdown.get('broad_sample', 0))} Broad Sample",
    ]
    if int(breakdown.get("demo_snapshot", 0)) > 0:
        parts.append(f"{int(breakdown['demo_snapshot'])} Demo")
    breakdown_str = html.escape(" • ".join(parts))

    banner_html = f"""
    <div class="sp-bento-card" style="padding:14px 18px; margin-bottom:14px; border-left:4px solid {border_accent};">
        <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px; margin-bottom:6px;">
            <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
                <span style="font-size:0.88rem; font-weight:800; color:#0F172A;">{label}</span>
                {risk_pill}
            </div>
            <div style="font-size:0.75rem; font-weight:700; color:#475569;">
                Sample: {comp_cnt} matched / {total_cnt} catalog ({breakdown_str})
            </div>
        </div>
        <div style="font-size:0.77rem; color:#475569; line-height:1.45;">
            {disclaimer}
        </div>
    </div>
    """
    st.markdown(_clean_html(banner_html), unsafe_allow_html=True)


def render_calibration_metrics_row(cal_metrics: dict[str, Any] | None) -> None:
    """Render 4 Executive SaaS KPI cards displaying K-fold cross-validated calibration diagnostics."""
    m = cal_metrics or {}
    status = str(m.get("status") or "pending")
    is_calibrated = status == "calibrated_residual_cv"
    n_anchors = int(m.get("n_anchors") or 0)
    req_anchors = int(m.get("min_anchors_required") or 10)
    cv_folds = int(m.get("cv_folds") or 0)
    excluded = int(m.get("excluded_outliers") or 0)

    mode_label = f"{cv_folds}-Fold CV Ridge" if is_calibrated else "Dynamic Boxleiter"
    mode_sub = (
        f"Verified Anchors Only ({n_anchors} titles)"
        if is_calibrated
        else f"Fallback ({n_anchors}/{req_anchors} min anchors)"
    )

    cv_mape = m.get("cv_mape_pct")
    base_mape = m.get("baseline_mape_pct")
    mape_val = f"{float(cv_mape):.1f}%" if cv_mape is not None else (f"{float(base_mape):.1f}%" if base_mape is not None else "—")
    mape_sub = (
        f"Boxleiter Baseline: {float(base_mape):.1f}%"
        if cv_mape is not None and base_mape is not None
        else "Out-of-Fold Anchor Error"
    )

    cv_rmsle = m.get("cv_rmsle")
    base_rmsle = m.get("baseline_rmsle")
    rmsle_val = f"{float(cv_rmsle):.3f}" if cv_rmsle is not None else (f"{float(base_rmsle):.3f}" if base_rmsle is not None else "—")
    rmsle_sub = (
        f"Baseline RMSLE: {float(base_rmsle):.3f}"
        if cv_rmsle is not None and base_rmsle is not None
        else "Log-Scale Error"
    )

    cv_mae = m.get("cv_mae")
    base_mae = m.get("baseline_mae")
    mae_raw = cv_mae if cv_mae is not None else base_mae
    mae_val = format_compact(float(mae_raw)) if mae_raw is not None else "—"
    mae_sub = f"Excluded Outliers: {excluded}" if excluded > 0 else "Zero Target Leakage"

    html_block = f"""
    <div class="sp-kpi-grid">
        <div class="sp-kpi-card sp-kpi-card-blue">
            <div class="sp-kpi-header">
                <span class="sp-kpi-title">Calibration Engine</span>
                <span class="sp-kpi-year">{"Active CV" if is_calibrated else "Fallback"}</span>
            </div>
            <div class="sp-kpi-body">
                <div class="sp-kpi-value" style="font-size:1.45rem;">{html.escape(mode_label)}</div>
            </div>
            <div class="sp-kpi-footer">
                <span class="sp-kpi-delta">✓ {n_anchors} Anchors</span>
                <span class="sp-kpi-sub">{html.escape(mode_sub)}</span>
            </div>
        </div>

        <div class="sp-kpi-card">
            <div class="sp-kpi-header">
                <span class="sp-kpi-title">{"CV Out-of-Fold MAPE" if is_calibrated else "Anchor MAPE"}</span>
                <span class="sp-kpi-year">Accuracy</span>
            </div>
            <div class="sp-kpi-body">
                <div class="sp-kpi-value">{mape_val}</div>
            </div>
            <div class="sp-kpi-footer">
                <span class="sp-kpi-delta">{"↓ Out-of-Fold" if is_calibrated else "Baseline"}</span>
                <span class="sp-kpi-sub">{html.escape(mape_sub)}</span>
            </div>
        </div>

        <div class="sp-kpi-card">
            <div class="sp-kpi-header">
                <span class="sp-kpi-title">{"CV Out-of-Fold RMSLE" if is_calibrated else "Anchor RMSLE"}</span>
                <span class="sp-kpi-year">Log Error</span>
            </div>
            <div class="sp-kpi-body">
                <div class="sp-kpi-value">{rmsle_val}</div>
            </div>
            <div class="sp-kpi-footer">
                <span class="sp-kpi-delta">● Scale Invariant</span>
                <span class="sp-kpi-sub">{html.escape(rmsle_sub)}</span>
            </div>
        </div>

        <div class="sp-kpi-card">
            <div class="sp-kpi-header">
                <span class="sp-kpi-title">{"CV Mean Abs. Error" if is_calibrated else "Anchor MAE"}</span>
                <span class="sp-kpi-year">Owners</span>
            </div>
            <div class="sp-kpi-body">
                <div class="sp-kpi-value">{mae_val}</div>
            </div>
            <div class="sp-kpi-footer">
                <span class="sp-kpi-delta">✓ Unbiased</span>
                <span class="sp-kpi-sub">{html.escape(mae_sub)}</span>
            </div>
        </div>
    </div>
    """
    st.markdown(_clean_html(html_block), unsafe_allow_html=True)


def _build_svg_donut_card(
    title: str,
    center_label: str,
    center_value: str,
    segments: list[tuple[str, int, str]],
) -> str:
    """Build a Pepper-CRM style Bento Donut Card with centered total and dot-indicator legend."""
    total = sum(max(val, 0) for _, val, _ in segments) or 1
    r = 40.0
    circumference = 2.0 * math.pi * r
    offset = 0.0
    circles_svg = [
        f'<circle cx="54" cy="54" r="{r}" fill="transparent" stroke="#F1F5F9" stroke-width="12" />'
    ]
    for _, count, color in segments:
        if count <= 0:
            continue
        frac = count / total
        dash = max(frac * circumference - 2.5, 1.0)
        gap = circumference - dash
        circles_svg.append(
            f'<circle cx="54" cy="54" r="{r}" fill="transparent" stroke="{color}" '
            f'stroke-width="12" stroke-dasharray="{dash:.2f} {gap:.2f}" '
            f'stroke-dashoffset="{-offset:.2f}" stroke-linecap="butt" '
            f'transform="rotate(-90 54 54)" />'
        )
        offset += frac * circumference

    legend_items = []
    for label, count, color in segments:
        legend_items.append(
            f'<div class="sp-legend-item">'
            f'<div class="sp-legend-top" title="{html.escape(label)}">'
            f'<span class="sp-legend-dot" style="background:{color};"></span>{html.escape(label)}</div>'
            f'<div class="sp-legend-num">{count:02d}</div>'
            f"</div>"
        )

    return f"""
    <div class="sp-bento-card">
        <div class="sp-bento-card-title">{html.escape(title)}</div>
        <div class="sp-donut-wrap">
            <div class="sp-donut-svg-box">
                <svg width="108" height="108" viewBox="0 0 108 108">
                    {''.join(circles_svg)}
                </svg>
                <div class="sp-donut-center">
                    <span class="sp-donut-center-lbl">{html.escape(center_label)}</span>
                    <span class="sp-donut-center-num">{html.escape(center_value)}</span>
                </div>
            </div>
            <div class="sp-donut-legend">
                {''.join(legend_items)}
            </div>
        </div>
    </div>
    """


def render_bento_summary_and_donuts(
    median_paid_owners: int,
    median_paid_price: float,
    avg_review_score: float,
    sentiment_segments: list[tuple[str, int, str]],
    quadrant_segments: list[tuple[str, int, str]],
    price_segments: list[tuple[str, int, str]],
) -> None:
    """Render Pepper CRM 4-card Summary + 3 Donut Ring Bento Row."""
    sent_total = sum(c for _, c, _ in sentiment_segments)
    quad_total = sum(c for _, c, _ in quadrant_segments)
    price_total = sum(c for _, c, _ in price_segments)

    summary_card = f"""
    <div class="sp-bento-card">
        <div class="sp-bento-card-title">Catalog Benchmarks</div>
        <div class="sp-summary-list">
            <div class="sp-summary-item">
                <div class="sp-summary-icon" style="background:#FFF7ED; color:#F97316; border:1px solid #FED7AA;">📦</div>
                <div>
                    <div class="sp-summary-label">Median Paid Sales (P50)</div>
                    <div class="sp-summary-val">{format_compact(median_paid_owners)} copies</div>
                </div>
            </div>
            <div class="sp-summary-item">
                <div class="sp-summary-icon" style="background:#FDF2F8; color:#EC4899; border:1px solid #FBCFE8;">🏷️</div>
                <div>
                    <div class="sp-summary-label">Median Launch Price (Paid)</div>
                    <div class="sp-summary-val">${median_paid_price:.2f} USD</div>
                </div>
            </div>
            <div class="sp-summary-item">
                <div class="sp-summary-icon" style="background:#ECFDF5; color:#10B981; border:1px solid #A7F3D0;">⭐</div>
                <div>
                    <div class="sp-summary-label">Catalog Mean Review Score</div>
                    <div class="sp-summary-val">{avg_review_score:.1f}% Positive</div>
                </div>
            </div>
        </div>
    </div>
    """

    donut_sentiment = _build_svg_donut_card(
        title="Review Score Tiers",
        center_label="Total",
        center_value=str(sent_total),
        segments=sentiment_segments,
    )
    donut_quadrants = _build_svg_donut_card(
        title="Subgenre Quadrants",
        center_label="Subgenres",
        center_value=str(quad_total),
        segments=quadrant_segments,
    )
    donut_pricing = _build_svg_donut_card(
        title="Price Tier Split",
        center_label="Catalog",
        center_value=str(price_total),
        segments=price_segments,
    )

    row_html = f"""
    <div class="sp-bento-row4">
        {summary_card}
        {donut_sentiment}
        {donut_quadrants}
        {donut_pricing}
    </div>
    """
    st.markdown(_clean_html(row_html), unsafe_allow_html=True)


def render_dark_cohort_card(
    title: str,
    subtitle: str,
    bars: list[tuple[str, float, str]],
) -> None:
    """Render RelationHub-style Dark Charcoal Progress Card with dynamic column count."""
    if not bars:
        return
    display_bars = bars[:6]
    n_cols = len(display_bars)
    max_val = max((v for _, v, _ in display_bars), default=1.0) or 1.0
    max_idx = max(range(n_cols), key=lambda i: display_bars[i][1])

    cols_html = []
    labels_html = []
    for idx, (label, val, callout_text) in enumerate(display_bars):
        pct_h = int(max(16.0, (val / max_val) * 100.0))
        is_active = idx == max_idx
        active_cls = "active" if is_active else ""
        callout = (
            f'<div class="sp-bar-callout">{html.escape(callout_text)}</div>'
            if is_active
            else ""
        )
        cols_html.append(
            f'<div class="sp-bar-col">'
            f"{callout}"
            f'<div class="sp-bar-fill {active_cls}" style="height:{pct_h}%;"></div>'
            f"</div>"
        )
        labels_html.append(
            f'<div style="color:{"#D9F938" if is_active else "#94A3B8"}">{html.escape(label)}</div>'
        )

    grid_style = f"grid-template-columns: repeat({n_cols}, 1fr);"
    card_html = f"""
    <div class="sp-dark-card">
        <div class="sp-dark-card-top">
            <div>
                <div class="sp-dark-card-title">{html.escape(title)}</div>
                <div class="sp-dark-card-sub">{html.escape(subtitle)}</div>
            </div>
            <span class="sp-dark-badge">↑ Top Cohort</span>
        </div>
        <div class="sp-bar-columns" style="{grid_style}">
            {''.join(cols_html)}
        </div>
        <div class="sp-bar-labels" style="{grid_style}">
            {''.join(labels_html)}
        </div>
    </div>
    """
    st.markdown(_clean_html(card_html), unsafe_allow_html=True)


def render_milestone_spotlight_grid(spotlight_rows: list[dict[str, Any]]) -> None:
    """Render Bento cards with Steam header artwork and verified sales milestone badges."""
    if not spotlight_rows:
        return
    cards_html = []
    for item in spotlight_rows[:8]:
        app_id = int(item["app_id"])
        name = html.escape(str(item["name"]))
        ms_val = int(item["extracted_sales_milestone"])
        kind = str(item.get("extracted_milestone_kind") or "copies_sold")
        title_str = html.escape(str(item.get("title") or ""))
        date_str = str(item.get("published_at") or "")[:10]
        banner_url = (
            f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/"
            f"{app_id}/header.jpg"
        )

        if kind == "dlc_milestone":
            pill_cls = "sp-pill sp-pill-purple"
            pill_txt = "DLC Expansion"
        elif kind == "copies_sold":
            pill_cls = "sp-pill sp-pill-emerald"
            pill_txt = "Copies Sold"
        else:
            pill_cls = "sp-pill sp-pill-blue"
            pill_txt = "Players Reached"

        cards_html.append(
            f"""
            <div class="sp-ms-card">
                <div class="sp-ms-banner" style="background-image: url('{banner_url}');">
                    <div class="sp-ms-banner-content">
                        <span class="sp-ms-gamename" title="{name}">{name}</span>
                        <span class="{pill_cls}">{pill_txt}</span>
                    </div>
                </div>
                <div class="sp-ms-body">
                    <div>
                        <div class="sp-ms-number">{ms_val:,}</div>
                        <div class="sp-ms-post" title="{title_str}">📢 "{title_str}"</div>
                    </div>
                    <div class="sp-ms-meta">
                        <span>AppID #{app_id}</span>
                        <span>📅 {date_str}</span>
                    </div>
                </div>
            </div>
            """
        )

    grid_html = f'<div class="sp-ms-grid">{"".join(cards_html)}</div>'
    st.markdown(_clean_html(grid_html), unsafe_allow_html=True)


def render_saas_games_table(
    rows: list[dict[str, Any]],
    table_title: str = "Steam Top Sellers & Hybrid Revenue Leaderboard",
) -> None:
    """Render a Pepper-CRM & RelationHub style rich SaaS HTML table with fallback Steam thumbnails."""
    tr_list: list[str] = []
    for idx, r in enumerate(rows):
        app_id = int(r["app_id"])
        rank = r.get("top_seller_rank")
        if rank:
            rank_str = f"#{rank}"
        elif str(r.get("data_source") or "") == "broad_sample":
            rank_str = "Sample"
        else:
            rank_str = "Bench"
        raw_name = str(r.get("name") or "Unknown")
        name = html.escape(raw_name)
        dev = html.escape(str(r.get("developer") or r.get("publisher") or "Steam Studio")[:26])
        year = r.get("release_year") or "—"
        is_free = bool(r.get("is_free"))
        price_val = float(r.get("price_usd") or 0.0)
        price_str = "Free" if is_free or price_val <= 0 else f"${price_val:.2f}"

        score = float(r.get("review_score_pct") or 0.0)
        reviews = int(r.get("total_reviews") or 0)
        ccu = int(r.get("current_ccu") or 0)
        owners_p50 = int(r.get("estimated_owners_p50") or 0)
        milestone = r.get("confirmed_milestone_owners")
        net_rev = float(r.get("net_revenue_usd") or 0.0)

        if milestone:
            stage_pill = (
                f'<span class="sp-pill sp-pill-emerald">✓ Verified ({format_compact(milestone)})</span>'
            )
        elif is_free:
            stage_pill = '<span class="sp-pill sp-pill-purple">F2P Telemetry</span>'
        elif owners_p50 >= 2_000_000:
            stage_pill = '<span class="sp-pill sp-pill-blue">Blockbuster ML</span>'
        else:
            stage_pill = '<span class="sp-pill sp-pill-amber">Residual ML</span>'

        if score >= 85:
            flag_html = f'<span class="sp-flag-circle sp-flag-top" title="{score:.1f}% Positive">★</span>'
        elif score >= 70:
            flag_html = f'<span class="sp-flag-circle sp-flag-good" title="{score:.1f}% Positive">✓</span>'
        else:
            flag_html = f'<span class="sp-flag-circle sp-flag-mid" title="{score:.1f}% Positive">!</span>'

        raw_tags = [t.strip() for t in str(r.get("top_tags") or "").split(",") if t.strip()][:2]
        tag_pills = " ".join(
            f'<span class="sp-pill sp-pill-slate">{html.escape(t)}</span>' for t in raw_tags
        )

        thumb_html = _steam_thumb_html(app_id, raw_name, width=62, height=30)
        row_cls = "sp-row-featured" if idx < 3 else ""

        tr_list.append(
            f"""
            <tr class="{row_cls}">
                <td style="font-weight:700; color:#64748B; white-space:nowrap;">{rank_str}</td>
                <td>
                    <div class="sp-game-cell">
                        {thumb_html}
                        <div>
                            <div class="sp-game-name">{name}</div>
                            <div class="sp-game-sub">{dev} • {year}</div>
                        </div>
                    </div>
                </td>
                <td>{stage_pill}</td>
                <td>
                    <div style="display:flex; align-items:center; gap:8px; white-space:nowrap;">
                        {flag_html}
                        <div>
                            <div style="font-weight:700; color:#0F172A;">{score:.1f}%</div>
                            <div style="font-size:0.71rem; color:#64748B;">{format_compact(reviews)} revs</div>
                        </div>
                    </div>
                </td>
                <td><div style="display:flex; gap:5px; flex-wrap:nowrap;">{tag_pills}</div></td>
                <td style="text-align:right; font-weight:700; white-space:nowrap;">{price_str}</td>
                <td style="text-align:right; color:#2563EB; font-weight:700; white-space:nowrap;">{ccu:,}</td>
                <td style="text-align:right;" class="sp-num-bold">{owners_p50:,}</td>
                <td style="text-align:right;" class="sp-num-rev">${net_rev:,.0f}</td>
            </tr>
            """
        )

    table_html = f"""
    <div class="sp-table-card">
        <div class="sp-table-toolbar">
            <div class="sp-table-title">
                <span>{html.escape(table_title)}</span>
                <span class="sp-table-count">{len(rows)} Games</span>
            </div>
            <div style="font-size:0.75rem; color:#64748B; font-weight:600;">
                Steam Capsule Art • Hybrid P50 Sales • Net Developer Revenue
            </div>
        </div>
        <div class="sp-table-scroll">
            <table class="sp-saas-table">
                <thead>
                    <tr>
                        <th>Rank</th>
                        <th>Game &amp; Studio</th>
                        <th>Calibration Stage</th>
                        <th>Sentiment</th>
                        <th>Core Mechanics</th>
                        <th style="text-align:right;">Price</th>
                        <th style="text-align:right;">Live CCU</th>
                        <th style="text-align:right;">Est. Sales (P50)</th>
                        <th style="text-align:right;">Est. Net Revenue</th>
                    </tr>
                </thead>
                <tbody>
                    {''.join(tr_list)}
                </tbody>
            </table>
        </div>
    </div>
    """
    st.markdown(_clean_html(table_html), unsafe_allow_html=True)


def render_milestone_feed_list(rows: list[dict[str, Any]], limit: int = 12) -> None:
    """Render RelationHub 'Leads list' / Event Dashboard 'Recent Sells' style announcement feed."""
    if not rows:
        return
    items_html: list[str] = []
    for idx, r in enumerate(rows[:limit]):
        app_id = int(r["app_id"])
        raw_name = str(r.get("name") or "Steam Title")
        name = html.escape(raw_name)
        title = html.escape(str(r.get("title") or "")[:72])
        date_str = str(r.get("published_at") or "")[:10]
        kind = str(r.get("extracted_milestone_kind") or "copies_sold")
        ms_val = int(r.get("extracted_sales_milestone") or 0)
        thumb_html = _steam_thumb_html(app_id, raw_name, width=48, height=28)

        if kind == "dlc_milestone":
            badge_label = "DLC Expansion"
        elif kind == "copies_sold":
            badge_label = "Copies Sold"
        else:
            badge_label = "Players Reached"

        if idx == 0:
            row_style = (
                "background: linear-gradient(90deg, #1868DB 0%, #2563EB 100%); "
                "color: #FFFFFF; border-radius: 12px; padding: 11px 14px; margin-bottom: 6px; "
                "display: flex; align-items: center; justify-content: space-between; gap: 12px;"
            )
            name_color = "#FFFFFF"
            sub_color = "rgba(255,255,255,0.82)"
            badge_html = f'<span class="sp-pill" style="background:rgba(255,255,255,0.22); color:#FFF;">{badge_label}</span>'
            val_color = "#FFFFFF"
        else:
            row_style = (
                "background: #FFFFFF; border-bottom: 1px solid #F1F5F9; "
                "padding: 10px 12px; display: flex; align-items: center; "
                "justify-content: space-between; gap: 12px;"
            )
            name_color = "#0F172A"
            sub_color = "#64748B"
            badge_html = f'<span class="sp-pill sp-pill-dark">{badge_label}</span>'
            val_color = "#0F172A"

        items_html.append(
            f"""
            <div style="{row_style}">
                <div style="display:flex; align-items:center; gap:10px; min-width:0; flex:1;">
                    {thumb_html}
                    <div style="min-width:0; flex:1;">
                        <div style="font-weight:700; font-size:0.84rem; color:{name_color}; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">{name}</div>
                        <div style="font-size:0.73rem; color:{sub_color}; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">"{title}"</div>
                    </div>
                </div>
                <div style="display:flex; align-items:center; gap:10px; flex-shrink:0;">
                    <span style="font-size:0.73rem; color:{sub_color}; font-weight:600; white-space:nowrap;">{date_str}</span>
                    {badge_html}
                    <span style="font-weight:800; font-size:0.92rem; color:{val_color}; font-variant-numeric:tabular-nums; white-space:nowrap; min-width:86px; text-align:right;">
                        {ms_val:,}
                    </span>
                </div>
            </div>
            """
        )

    block_html = f"""
    <div class="sp-bento-card" style="height:100%;">
        <div class="sp-bento-card-title">
            <span>Verified Celebratory Feed</span>
            <span style="background:#D9F938; color:#141619; font-size:0.71rem; font-weight:800; padding:4px 10px; border-radius:8px; white-space:nowrap;">
                Official ISteamNews
            </span>
        </div>
        <div style="max-height:430px; overflow-y:auto; padding-right:4px;">
            {''.join(items_html)}
        </div>
    </div>
    """
    st.markdown(_clean_html(block_html), unsafe_allow_html=True)


def render_single_game_hero_card(g_row: dict[str, Any]) -> None:
    """Render a responsive RelationHub 'Balance' + Steam Banner Hero Card for the Game Inspector."""
    app_id = int(g_row["app_id"])
    raw_name = str(g_row.get("name") or "Unknown")
    name = html.escape(raw_name)
    dev = html.escape(str(g_row.get("developer") or "Unknown Studio"))
    pub = html.escape(str(g_row.get("publisher") or dev))
    year = g_row.get("release_year") or "N/A"
    price = float(g_row.get("price_usd") or 0.0)
    is_free = bool(g_row.get("is_free"))
    price_str = "Free-to-Play" if is_free or price <= 0 else f"${price:.2f} USD"

    p10 = int(g_row.get("estimated_owners_p10") or 0)
    p50 = int(g_row.get("estimated_owners_p50") or 0)
    p90 = int(g_row.get("estimated_owners_p90") or 0)
    gross = float(g_row.get("gross_revenue_usd") or 0.0)
    net = float(g_row.get("net_revenue_usd") or 0.0)
    deductions = max(0.0, gross - net)
    ccu = int(g_row.get("current_ccu") or 0)
    reviews = int(g_row.get("total_reviews") or 0)
    score = float(g_row.get("review_score_pct") or 0.0)
    milestone = g_row.get("confirmed_milestone_owners")
    headline = html.escape(
        str(g_row.get("milestone_headline") or "Calibrated via Reviews + CCU + Playtime")
    )

    banner_url = (
        f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/"
        f"{app_id}/header.jpg"
    )
    raw_tags = [t.strip() for t in str(g_row.get("top_tags") or "").split(",") if t.strip()][:5]
    tag_pills = " ".join(
        f'<span class="sp-pill sp-pill-slate">{html.escape(t)}</span>' for t in raw_tags
    )

    ms_badge = (
        f'<span class="sp-pill sp-pill-emerald">✓ Verified: {int(milestone):,}</span>'
        if milestone
        else '<span class="sp-pill sp-pill-blue">Hybrid ML + Boxleiter</span>'
    )

    if gross > 0 and not is_free:
        vat_refunds = max(0.0, gross * (1.0 - REFUND_AND_VAT_FACTOR))
        valve_cut = max(0.0, gross - net - vat_refunds)
        net_pct = round((net / gross) * 100.0, 1)
        valve_pct = round((valve_cut / gross) * 100.0, 1)
        vat_pct = round(max(0.0, 100.0 - net_pct - valve_pct), 1)
        seg_bar_html = (
            f'<div class="sp-seg-bar">'
            f'<div class="sp-seg-item" style="width:{net_pct}%; background:#818CF8;" '
            f'title="Net Developer Revenue ({net_pct:.1f}%)"></div>'
            f'<div class="sp-seg-item" style="width:{valve_pct}%; background:#2DD4BF;" '
            f'title="Valve Tiered Platform Cut ({valve_pct:.1f}%)"></div>'
            f'<div class="sp-seg-item" style="width:{vat_pct}%; background:#D9F938;" '
            f'title="VAT &amp; Refunds ({vat_pct:.1f}%)"></div>'
            f"</div>"
        )
    else:
        seg_bar_html = ""

    hero_html = f"""
    <div class="sp-hero-grid">
        <div class="sp-bento-card" style="flex-direction:row; gap:16px; align-items:center;">
            <img src="{banner_url}" alt="{name}" onerror="this.style.display='none'" style="width:185px; height:88px; border-radius:12px; object-fit:cover; border:1px solid #E2E8F0; flex-shrink:0;" />
            <div style="min-width:0; flex:1;">
                <div style="display:flex; align-items:center; flex-wrap:wrap; gap:6px; margin-bottom:5px;">
                    <span class="sp-pill sp-pill-dark">AppID #{app_id}</span>
                    {ms_badge}
                </div>
                <div style="font-size:1.18rem; font-weight:800; color:#0F172A; line-height:1.2;">{name}</div>
                <div style="font-size:0.78rem; color:#64748B; margin:4px 0 9px 0;">
                    {dev} • Published by {pub} • Released {year} • <b>{price_str}</b>
                </div>
                <div style="display:flex; flex-wrap:wrap; gap:5px;">{tag_pills}</div>
            </div>
        </div>

        <div class="sp-bento-card">
            <div class="sp-bento-card-title">
                <span>Revenue &amp; Telemetry Breakdown</span>
                <span style="font-size:0.72rem; color:#64748B; font-weight:600;">P10 / P50 / P90 Interval</span>
            </div>
            <div style="display:grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap:12px;">
                <div style="border-right:1px dashed #E2E8F0; padding-right:8px;">
                    <div style="font-size:1.08rem; font-weight:800; color:#0F172A; font-variant-numeric:tabular-nums;">{format_compact(p50)}</div>
                    <div style="font-size:0.72rem; color:#64748B;">Estimated Owners</div>
                    <div style="font-size:0.71rem; color:#10B981; font-weight:700; margin-top:3px;">
                        {format_compact(p10)} – {format_compact(p90)}
                    </div>
                </div>
                <div style="border-right:1px dashed #E2E8F0; padding-right:8px;">
                    <div style="font-size:1.08rem; font-weight:800; color:#059669; font-variant-numeric:tabular-nums;">{format_compact(net, "$")}</div>
                    <div style="font-size:0.72rem; color:#64748B;">Net Studio Revenue</div>
                    <div style="font-size:0.71rem; color:#64748B; font-weight:600; margin-top:3px;">
                        Gross {format_compact(gross, "$")} (-{format_compact(deductions, "$")})
                    </div>
                </div>
                <div>
                    <div style="font-size:1.08rem; font-weight:800; color:#2563EB; font-variant-numeric:tabular-nums;">{ccu:,} CCU</div>
                    <div style="font-size:0.72rem; color:#64748B;">{format_compact(reviews)} Reviews ({score:.1f}%)</div>
                    <div style="font-size:0.71rem; color:#475569; font-weight:600; margin-top:3px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;" title="{headline}">
                        📢 {headline}
                    </div>
                </div>
            </div>
            {seg_bar_html}
        </div>
    </div>
    """
    st.markdown(_clean_html(hero_html), unsafe_allow_html=True)


def apply_executive_plotly_theme(
    fig: go.Figure,
    height: int = 420,
    show_legend_bottom: bool = False,
) -> go.Figure:
    """Style Plotly charts with generous margins, automargin axes, and zero title/legend collisions."""
    legend_cfg = (
        {
            "orientation": "h",
            "yanchor": "top",
            "y": -0.20,
            "xanchor": "center",
            "x": 0.5,
            "font": {"size": 11, "color": "#475569"},
        }
        if show_legend_bottom
        else {
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.01,
            "xanchor": "right",
            "x": 1.0,
            "font": {"size": 11, "color": "#475569"},
        }
    )

    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font={
            "family": "Plus Jakarta Sans, Inter, sans-serif",
            "color": "#1E293B",
            "size": 12,
        },
        title={
            "font": {
                "family": "Plus Jakarta Sans, Inter, sans-serif",
                "color": "#0F172A",
                "size": 14,
            },
            "x": 0.0,
            "xanchor": "left",
            "y": 0.97,
            "yanchor": "top",
        },
        height=height,
        margin={
            "l": 16,
            "r": 20,
            "t": 58 if show_legend_bottom else 76,
            "b": 56 if show_legend_bottom else 32,
        },
        legend=legend_cfg,
        hoverlabel={
            "bgcolor": "#141619",
            "font_size": 12,
            "font_family": "Plus Jakarta Sans, sans-serif",
            "font_color": "#F8FAFC",
        },
        xaxis={
            "automargin": True,
            "gridcolor": "#F1F5F9",
            "linecolor": "#E2E8F0",
            "zerolinecolor": "#E2E8F0",
        },
        yaxis={
            "automargin": True,
            "gridcolor": "#F1F5F9",
            "linecolor": "#E2E8F0",
            "zerolinecolor": "#E2E8F0",
        },
    )
    return fig


def render_ccu_velocity_card(
    velocity_rows: list[dict[str, Any]],
    max_snapshots: int = 1,
) -> None:
    """Render an Executive Bento card summarizing historical CCU velocity (7d / 30d momentum)."""
    if not velocity_rows:
        return

    multi_sync = max_snapshots >= 2
    badge_txt = f"{max_snapshots} Syncs • 7d / 30d" if multi_sync else "1 Sync Baseline"
    badge_bg = "#D9F938" if multi_sync else "#F1F5F9"
    badge_fg = "#141619" if multi_sync else "#475569"

    notice_html = ""
    if not multi_sync:
        notice_html = (
            '<div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:10px; '
            'padding:9px 12px; font-size:0.75rem; color:#475569; margin-bottom:10px;">'
            "Single CCU snapshot captured per title. Subsequent <b>Sync Steam Telemetry</b> runs "
            "automatically unlock 7-day &amp; 30-day velocity trends."
            "</div>"
        )

    items_html: list[str] = []
    for r in velocity_rows[:7]:
        app_id = int(r["app_id"])
        raw_name = str(r.get("name") or f"App #{app_id}")
        name = html.escape(raw_name)
        latest_ccu = int(r.get("latest_ccu") or 0)
        snaps = int(r.get("snapshots_count") or 1)
        m7 = r.get("momentum_7d_pct")
        m30 = r.get("momentum_30d_pct")
        m_prev = r.get("momentum_prev_pct")
        vel = r.get("ccu_velocity_per_day")

        primary_pct = m7 if m7 is not None else (m30 if m30 is not None else m_prev)
        window_lbl = "7d" if m7 is not None else ("30d" if m30 is not None else "prev")

        if primary_pct is not None:
            pct_f = float(primary_pct)
            pill_cls = "sp-pill sp-pill-emerald" if pct_f >= 0 else "sp-pill sp-pill-rose"
            pill_html = f'<span class="{pill_cls}">{window_lbl} {pct_f:+.1f}%</span>'
        else:
            pill_html = f'<span class="sp-pill sp-pill-slate">{snaps} snap</span>'

        if m30 is not None and m7 is not None:
            sub_txt = f"30d: {float(m30):+.1f}% • {float(vel or 0.0):+,.0f}/d"
        elif vel is not None:
            sub_txt = f"Velocity: {float(vel):+,.1f} CCU/d • {snaps} snaps"
        else:
            peak_snap = int(r.get("peak_snapshot_ccu") or latest_ccu)
            sub_txt = f"Peak Snapshot: {peak_snap:,} CCU"

        thumb_html = _steam_thumb_html(app_id, raw_name, width=46, height=26)
        items_html.append(
            f"""
            <div style="display:flex; align-items:center; justify-content:space-between; gap:10px; padding:8px 4px; border-bottom:1px solid #F1F5F9;">
                <div style="display:flex; align-items:center; gap:9px; min-width:0; flex:1;">
                    {thumb_html}
                    <div style="min-width:0;">
                        <div style="font-weight:700; font-size:0.82rem; color:#0F172A; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">{name}</div>
                        <div style="font-size:0.70rem; color:#64748B;">{html.escape(sub_txt)}</div>
                    </div>
                </div>
                <div style="display:flex; align-items:center; gap:8px; flex-shrink:0;">
                    <span style="font-weight:800; font-size:0.84rem; color:#0F172A; font-variant-numeric:tabular-nums;">{latest_ccu:,}</span>
                    {pill_html}
                </div>
            </div>
            """
        )

    card_html = f"""
    <div class="sp-bento-card" style="height:100%;">
        <div class="sp-bento-card-title">
            <span>⚡ Live CCU Velocity</span>
            <span style="background:{badge_bg}; color:{badge_fg}; font-size:0.70rem; font-weight:800; padding:4px 10px; border-radius:8px; white-space:nowrap;">
                {html.escape(badge_txt)}
            </span>
        </div>
        {notice_html}
        <div style="max-height:330px; overflow-y:auto;">
            {''.join(items_html)}
        </div>
    </div>
    """
    st.markdown(_clean_html(card_html), unsafe_allow_html=True)


def render_yearly_momentum_strip(momentum_rows: list[dict[str, Any]]) -> None:
    """Render an Executive Bento strip contrasting Rising vs. Declining subgenres across release years."""
    if not momentum_rows:
        return

    rising = [r for r in momentum_rows if r.get("trend_direction") == "Rising"][:3]
    declining = sorted(
        [r for r in momentum_rows if r.get("trend_direction") == "Declining"],
        key=lambda r: float(r.get("momentum_score") or 0.0),
    )[:3]

    def _build_column(title: str, items: list[dict[str, Any]], is_rising: bool) -> str:
        pill_cls = "sp-pill sp-pill-emerald" if is_rising else "sp-pill sp-pill-rose"
        accent = "#10B981" if is_rising else "#EF4444"
        if not items:
            body = '<div style="font-size:0.78rem; color:#64748B;">No subgenres currently meet this threshold.</div>'
        else:
            rows_html = []
            for r in items:
                tag = html.escape(str(r["tag"]))
                span = f"{int(r['first_year'])}–{int(r['latest_year'])}"
                rev_delta = float(r.get("revenue_change_pct") or 0.0)
                sup_delta = float(r.get("supply_change_pct") or 0.0)
                med_recent = format_compact(float(r.get("recent_median_net_rev_usd") or 0.0), "$")
                arrow = "↑" if rev_delta >= 0 else "↓"
                rows_html.append(
                    f"""
                    <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; padding:7px 0; border-bottom:1px solid #F1F5F9;">
                        <div style="min-width:0;">
                            <div style="font-weight:700; font-size:0.83rem; color:#0F172A;">{tag}</div>
                            <div style="font-size:0.70rem; color:#64748B;">{span} • Recent Med. Net {med_recent} • Supply {sup_delta:+.0f}%</div>
                        </div>
                        <span class="{pill_cls}">{arrow} {rev_delta:+.1f}% Rev</span>
                    </div>
                    """
                )
            body = "".join(rows_html)

        return f"""
        <div class="sp-bento-card" style="border-top:3px solid {accent};">
            <div class="sp-bento-card-title" style="margin-bottom:8px;">
                <span>{html.escape(title)}</span>
                <span class="{pill_cls}">{len(items)} Highlighted</span>
            </div>
            {body}
        </div>
        """

    html_block = f"""
    <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap:16px; margin-bottom:16px;">
        {_build_column("📈 Rising Subgenres (Release-Year Momentum)", rising, True)}
        {_build_column("📉 Cooling / Declining Subgenres", declining, False)}
    </div>
    """
    st.markdown(_clean_html(html_block), unsafe_allow_html=True)

