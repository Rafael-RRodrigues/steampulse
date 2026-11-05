"""Executive SaaS UI/UX components, SVG charts, and Bento cards for SteamPulse."""

from __future__ import annotations

import html
import math
from typing import Any

import plotly.graph_objects as go
import streamlit as st


def _clean_html(raw: str) -> str:
    """Collapse indentation so Streamlit Markdown never treats HTML lines as code blocks."""
    return "\n".join(line.strip() for line in raw.splitlines() if line.strip())


def format_compact(num: float | int | None, prefix: str = "") -> str:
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


def inject_custom_css() -> None:
    """Inject modern SaaS Bento UI/UX stylesheet inspired by RelationHub, Pepper & Event Dashboards."""
    css = """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@500;600;700;800&family=JetBrains+Mono:wght@500;600&display=swap');

    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
        color: #0F172A;
    }

    /* Main App Canvas */
    .stApp {
        background-color: #F4F7FB !important;
    }
    .block-container {
        padding-top: 1.4rem !important;
        padding-bottom: 2.5rem !important;
        max-width: 1480px !important;
    }

    /* Hide default Streamlit chrome clutter */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header[data-testid="stHeader"] {
        background: rgba(244, 247, 251, 0.85) !important;
        backdrop-filter: blur(8px);
    }

    /* =========================================================================
       DARK CHARCOAL SIDEBAR (Inspired by RelationHub & Pepper CRM)
       ========================================================================= */
    section[data-testid="stSidebar"] {
        background-color: #141619 !important;
        border-right: 1px solid #23272F !important;
    }
    section[data-testid="stSidebar"] * {
        color: #E2E8F0 !important;
    }
    section[data-testid="stSidebar"] .stCaption,
    section[data-testid="stSidebar"] small {
        color: #94A3B8 !important;
    }
    section[data-testid="stSidebar"] hr {
        border-color: rgba(148, 163, 184, 0.16) !important;
    }

    /* Sidebar Radio Navigation styled like sleek SaaS menu items with Lime Active Pill */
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
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:hover {
        background: rgba(217, 249, 56, 0.10) !important;
        border-color: rgba(217, 249, 56, 0.35) !important;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] > label[data-checked="true"],
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:checked) {
        background: rgba(217, 249, 56, 0.16) !important;
        border: 1px solid #D9F938 !important;
        box-shadow: 0 0 18px rgba(217, 249, 56, 0.12) !important;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:checked) p {
        color: #D9F938 !important;
        font-weight: 700 !important;
    }

    /* Sidebar Inputs & Buttons */
    section[data-testid="stSidebar"] input {
        background-color: #1E2229 !important;
        color: #F8FAFC !important;
        border: 1px solid #2E3440 !important;
        border-radius: 8px !important;
    }
    section[data-testid="stSidebar"] button[kind="primary"] {
        background: linear-gradient(135deg, #D9F938 0%, #B8E619 100%) !important;
        color: #141619 !important;
        border: none !important;
        font-weight: 700 !important;
        border-radius: 10px !important;
    }
    section[data-testid="stSidebar"] button[kind="primary"] * {
        color: #141619 !important;
        font-weight: 700 !important;
    }
    section[data-testid="stSidebar"] button[kind="secondary"] {
        background: #1E2229 !important;
        border: 1px solid #333A48 !important;
        border-radius: 10px !important;
    }

    /* =========================================================================
       TOP EXECUTIVE HEADER BAR
       ========================================================================= */
    .sp-topbar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 16px;
        padding: 18px 24px;
        margin-bottom: 20px;
        box-shadow: 0 4px 20px -4px rgba(15, 23, 42, 0.04);
    }
    .sp-topbar-left {
        display: flex;
        align-items: center;
        gap: 16px;
    }
    .sp-logo-badge {
        width: 46px;
        height: 46px;
        border-radius: 12px;
        background: #141619;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.35rem;
        box-shadow: 0 4px 12px rgba(20, 22, 25, 0.18);
        border: 2px solid #D9F938;
    }
    .sp-topbar-title {
        font-size: 1.45rem;
        font-weight: 800;
        color: #0F172A;
        letter-spacing: -0.025em;
        margin: 0;
        line-height: 1.2;
    }
    .sp-topbar-sub {
        font-size: 0.84rem;
        color: #64748B;
        font-weight: 500;
        margin-top: 3px;
    }
    .sp-topbar-right {
        display: flex;
        align-items: center;
        gap: 12px;
        flex-wrap: wrap;
    }
    .sp-live-pill {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        background: #F0FDF4;
        border: 1px solid #BBF7D0;
        color: #15803D;
        font-size: 0.78rem;
        font-weight: 700;
        padding: 7px 14px;
        border-radius: 999px;
    }
    .sp-live-dot {
        width: 8px;
        height: 8px;
        background: #22C55E;
        border-radius: 50%;
        box-shadow: 0 0 0 3px rgba(34, 197, 94, 0.25);
    }
    .sp-dark-pill {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        background: #141619;
        color: #F8FAFC;
        font-size: 0.78rem;
        font-weight: 600;
        padding: 8px 16px;
        border-radius: 10px;
    }

    /* =========================================================================
       ROW 1: HERO SPARKLINE KPI CARDS (Image 1 & Image 3)
       ========================================================================= */
    .sp-kpi-grid {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 16px;
        margin-bottom: 18px;
    }
    @media (max-width: 1100px) {
        .sp-kpi-grid { grid-template-columns: repeat(2, 1fr); }
    }
    .sp-kpi-card {
        position: relative;
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 16px;
        padding: 20px 22px 18px 22px;
        overflow: hidden;
        box-shadow: 0 4px 20px -4px rgba(15, 23, 42, 0.04);
        transition: transform 0.18s ease, box-shadow 0.18s ease;
        min-height: 168px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }
    .sp-kpi-card:hover {
        transform: translateY(-2px);
        box-shadow: 0 10px 26px -6px rgba(15, 23, 42, 0.09);
    }
    .sp-kpi-card-blue {
        background: linear-gradient(135deg, #1868DB 0%, #2563EB 55%, #1D4ED8 100%);
        border: 1px solid #1D4ED8;
        color: #FFFFFF;
        box-shadow: 0 10px 25px -5px rgba(37, 99, 235, 0.35);
    }
    .sp-kpi-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        z-index: 2;
    }
    .sp-kpi-title {
        font-size: 0.84rem;
        font-weight: 700;
        color: #334155;
        letter-spacing: -0.01em;
    }
    .sp-kpi-card-blue .sp-kpi-title {
        color: rgba(255, 255, 255, 0.88);
        text-transform: uppercase;
        letter-spacing: 0.04em;
        font-size: 0.76rem;
    }
    .sp-kpi-year {
        font-size: 0.75rem;
        font-weight: 600;
        color: #94A3B8;
        background: #F8FAFC;
        padding: 3px 9px;
        border-radius: 6px;
        border: 1px solid #E2E8F0;
    }
    .sp-kpi-card-blue .sp-kpi-year {
        background: rgba(255, 255, 255, 0.16);
        color: #FFFFFF;
        border-color: rgba(255, 255, 255, 0.25);
    }
    .sp-kpi-body {
        z-index: 2;
        margin: 10px 0 8px 0;
        text-align: center;
    }
    .sp-kpi-card-blue .sp-kpi-body {
        text-align: left;
    }
    .sp-kpi-value {
        font-size: 2.25rem;
        font-weight: 800;
        color: #0F172A;
        letter-spacing: -0.03em;
        line-height: 1.1;
    }
    .sp-kpi-card-blue .sp-kpi-value {
        color: #FFFFFF;
    }
    .sp-kpi-footer {
        z-index: 2;
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 8px;
        font-size: 0.78rem;
    }
    .sp-kpi-card-blue .sp-kpi-footer {
        justify-content: flex-start;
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
        font-size: 0.75rem;
    }
    .sp-kpi-card-blue .sp-kpi-delta {
        background: rgba(255, 255, 255, 0.2);
        color: #FFFFFF;
    }
    .sp-kpi-sub {
        color: #64748B;
        font-weight: 500;
        font-size: 0.76rem;
    }
    .sp-kpi-card-blue .sp-kpi-sub {
        color: rgba(255, 255, 255, 0.82);
    }
    .sp-kpi-spark {
        position: absolute;
        bottom: 0;
        left: 0;
        width: 100%;
        height: 76px;
        z-index: 1;
        pointer-events: none;
        opacity: 0.85;
    }

    /* =========================================================================
       ROW 2: PEPPER CRM SUMMARY + 3 DONUT RING CARDS (Image 4)
       ========================================================================= */
    .sp-bento-row4 {
        display: grid;
        grid-template-columns: 1.05fr 1fr 1fr 1fr;
        gap: 16px;
        margin-bottom: 22px;
    }
    @media (max-width: 1200px) {
        .sp-bento-row4 { grid-template-columns: repeat(2, 1fr); }
    }
    .sp-bento-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 16px;
        padding: 18px 20px;
        box-shadow: 0 4px 20px -4px rgba(15, 23, 42, 0.04);
    }
    .sp-bento-card-title {
        font-size: 0.95rem;
        font-weight: 700;
        color: #0F172A;
        margin-bottom: 14px;
        display: flex;
        align-items: center;
        justify-content: space-between;
    }
    .sp-summary-list {
        display: flex;
        flex-direction: column;
        gap: 12px;
    }
    .sp-summary-item {
        display: flex;
        align-items: center;
        gap: 12px;
    }
    .sp-summary-icon {
        width: 38px;
        height: 38px;
        border-radius: 50%;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1rem;
        flex-shrink: 0;
        font-weight: 700;
    }
    .sp-summary-label {
        font-size: 0.76rem;
        color: #64748B;
        font-weight: 500;
        line-height: 1.2;
    }
    .sp-summary-val {
        font-size: 1.08rem;
        font-weight: 800;
        color: #0F172A;
        line-height: 1.25;
    }

    /* Donut Layout inside Bento Card */
    .sp-donut-wrap {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
    }
    .sp-donut-svg-box {
        position: relative;
        width: 112px;
        height: 112px;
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
        font-size: 0.68rem;
        color: #64748B;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.03em;
    }
    .sp-donut-center-num {
        font-size: 1.2rem;
        font-weight: 800;
        color: #0F172A;
        line-height: 1.1;
    }
    .sp-donut-legend {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 8px 12px;
        flex: 1;
    }
    .sp-legend-item {
        display: flex;
        flex-direction: column;
    }
    .sp-legend-top {
        display: flex;
        align-items: center;
        gap: 6px;
        font-size: 0.72rem;
        color: #64748B;
        font-weight: 500;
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
        font-size: 0.92rem;
        font-weight: 800;
        color: #0F172A;
        padding-left: 13px;
        line-height: 1.2;
    }

    /* =========================================================================
       DARK RELATIONHUB FEATURE CARD (Image 2 - "Projects progress" style)
       ========================================================================= */
    .sp-dark-card {
        background: #141619;
        border: 1px solid #262A33;
        border-radius: 18px;
        padding: 22px 24px;
        color: #F8FAFC;
        box-shadow: 0 12px 28px -6px rgba(15, 23, 42, 0.18);
        height: 100%;
    }
    .sp-dark-card-top {
        display: flex;
        align-items: flex-start;
        justify-content: space-between;
        margin-bottom: 18px;
    }
    .sp-dark-card-title {
        font-size: 1.08rem;
        font-weight: 700;
        color: #FFFFFF;
    }
    .sp-dark-card-sub {
        font-size: 0.82rem;
        color: #94A3B8;
        margin-top: 2px;
    }
    .sp-dark-badge {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        background: #FFFFFF;
        color: #0F172A;
        font-size: 0.74rem;
        font-weight: 800;
        padding: 4px 10px;
        border-radius: 999px;
    }
    .sp-bar-columns {
        display: grid;
        grid-template-columns: repeat(6, 1fr);
        gap: 12px;
        align-items: end;
        height: 170px;
        padding-top: 28px;
        border-bottom: 1px solid rgba(148, 163, 184, 0.15);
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
        max-width: 48px;
        border-radius: 10px 10px 4px 4px;
        background: #272B33;
        transition: height 0.3s ease;
    }
    .sp-bar-fill.active {
        background: repeating-linear-gradient(
            -45deg,
            #D9F938,
            #D9F938 6px,
            #C5E824 6px,
            #C5E824 12px
        );
        box-shadow: 0 0 20px rgba(217, 249, 56, 0.28);
    }
    .sp-bar-callout {
        position: absolute;
        top: -28px;
        background: #FFFFFF;
        color: #0F172A;
        font-size: 0.70rem;
        font-weight: 800;
        padding: 3px 8px;
        border-radius: 6px;
        white-space: nowrap;
        box-shadow: 0 4px 10px rgba(0, 0, 0, 0.25);
    }
    .sp-bar-labels {
        display: grid;
        grid-template-columns: repeat(6, 1fr);
        gap: 12px;
        margin-top: 10px;
        text-align: center;
        font-size: 0.74rem;
        color: #94A3B8;
        font-weight: 600;
    }

    /* =========================================================================
       RICH SAAS LEADERBOARD TABLE & MILESTONE LIST (Image 2 & Image 4)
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
        padding: 16px 22px;
        border-bottom: 1px solid #F1F5F9;
        background: #FFFFFF;
    }
    .sp-table-title {
        font-size: 1.02rem;
        font-weight: 700;
        color: #0F172A;
        display: flex;
        align-items: center;
        gap: 10px;
    }
    .sp-table-count {
        background: #EFF6FF;
        color: #2563EB;
        font-size: 0.74rem;
        font-weight: 700;
        padding: 3px 9px;
        border-radius: 999px;
    }
    .sp-table-scroll {
        overflow-x: auto;
        max-height: 580px;
        overflow-y: auto;
    }
    table.sp-saas-table {
        width: 100%;
        border-collapse: collapse;
        font-size: 0.85rem;
    }
    table.sp-saas-table thead th {
        position: sticky;
        top: 0;
        background: #F8FAFC;
        color: #64748B;
        font-size: 0.72rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        padding: 12px 16px;
        text-align: left;
        border-bottom: 1px solid #E2E8F0;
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
        background: linear-gradient(90deg, rgba(37, 99, 235, 0.06) 0%, rgba(255, 255, 255, 0) 100%);
    }
    table.sp-saas-table td {
        padding: 12px 16px;
        vertical-align: middle;
        color: #1E293B;
    }
    .sp-game-cell {
        display: flex;
        align-items: center;
        gap: 12px;
        min-width: 230px;
    }
    .sp-game-thumb {
        width: 68px;
        height: 32px;
        border-radius: 6px;
        object-fit: cover;
        background: #0F172A;
        border: 1px solid #E2E8F0;
        flex-shrink: 0;
    }
    .sp-game-name {
        font-weight: 700;
        color: #0F172A;
        font-size: 0.87rem;
        line-height: 1.2;
    }
    .sp-game-sub {
        font-size: 0.73rem;
        color: #64748B;
        margin-top: 2px;
    }

    /* Colored Status & Stage Pills (Pepper CRM & RelationHub style) */
    .sp-pill {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        padding: 4px 10px;
        border-radius: 999px;
        font-size: 0.72rem;
        font-weight: 700;
        white-space: nowrap;
    }
    .sp-pill-emerald { background: #DCFCE7; color: #15803D; }
    .sp-pill-blue    { background: #DBEAFE; color: #1D4ED8; }
    .sp-pill-purple  { background: #F3E8FF; color: #7E22CE; }
    .sp-pill-amber   { background: #FEF3C7; color: #B45309; }
    .sp-pill-rose    { background: #FFE4E6; color: #BE123C; }
    .sp-pill-dark    { background: #18181B; color: #F8FAFC; border-radius: 6px; }
    .sp-pill-slate   { background: #F1F5F9; color: #475569; }

    /* Priority / Sentiment Flag Circle (Pepper CRM style) */
    .sp-flag-circle {
        width: 28px;
        height: 28px;
        border-radius: 50%;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        font-size: 0.78rem;
        font-weight: 700;
    }
    .sp-flag-top { background: #ECFDF5; border: 1.5px solid #10B981; color: #059669; }
    .sp-flag-good { background: #EFF6FF; border: 1.5px solid #3B82F6; color: #2563EB; }
    .sp-flag-mid { background: #FFFBEB; border: 1.5px solid #F59E0B; color: #D97706; }

    /* Tabular numbers */
    .sp-num-bold {
        font-family: 'Plus Jakarta Sans', sans-serif;
        font-weight: 800;
        color: #0F172A;
        font-variant-numeric: tabular-nums;
    }
    .sp-num-rev {
        font-family: 'Plus Jakarta Sans', sans-serif;
        font-weight: 800;
        color: #059669;
        font-variant-numeric: tabular-nums;
    }

    /* =========================================================================
       MILESTONE SPOTLIGHT BENTO CARDS (With Steam Banner Art)
       ========================================================================= */
    .sp-ms-grid {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 16px;
        margin-bottom: 20px;
    }
    @media (max-width: 1150px) {
        .sp-ms-grid { grid-template-columns: repeat(2, 1fr); }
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
        background: linear-gradient(180deg, rgba(15,23,42,0.12) 0%, rgba(15,23,42,0.86) 100%);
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
        font-size: 0.86rem;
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
        font-size: 1.65rem;
        font-weight: 800;
        color: #0F172A;
        letter-spacing: -0.03em;
        line-height: 1.1;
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

    /* Multi-segment horizontal balance bar (RelationHub bottom-right style) */
    .sp-seg-bar {
        display: flex;
        gap: 6px;
        height: 12px;
        width: 100%;
        margin-top: 12px;
    }
    .sp-seg-item {
        height: 100%;
        border-radius: 4px;
    }
    </style>
    """
    st.markdown(_clean_html(css), unsafe_allow_html=True)


def _svg_sparkline(points: list[float], stroke: str, fill_rgba: str) -> str:
    """Build a smooth SVG area sparkline matching Image 1 & Image 3."""
    if not points or len(points) < 2:
        points = [15, 28, 24, 42, 38, 65, 85]
    lo, hi = min(points), max(points)
    span = max(hi - lo, 1e-6)
    w, h = 320.0, 72.0
    coords: list[tuple[float, float]] = []
    for idx, val in enumerate(points):
        x = (idx / (len(points) - 1)) * w
        norm = (val - lo) / span
        y = h - (norm * 50.0 + 8.0)
        coords.append((x, y))

    # Build smooth cubic bezier path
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
        f'<path d="{path_d}" fill="none" stroke="{stroke}" stroke-width="2.4" stroke-linecap="round" />'
        f"</svg>"
    )


def render_top_header(
    title: str,
    subtitle: str,
    total_games: int,
    milestone_posts: int,
    total_ccu: int,
) -> None:
    """Render the executive top navigation bar (inspired by RelationHub & Pepper CRM)."""
    html_block = f"""
    <div class="sp-topbar">
        <div class="sp-topbar-left">
            <div class="sp-logo-badge">⚡</div>
            <div>
                <h1 class="sp-topbar-title">{html.escape(title)}</h1>
                <div class="sp-topbar-sub">{html.escape(subtitle)}</div>
            </div>
        </div>
        <div class="sp-topbar-right">
            <div class="sp-live-pill">
                <span class="sp-live-dot"></span>
                Live Steam Telemetry • {format_compact(total_ccu)} Active CCU
            </div>
            <div class="sp-dark-pill">
                🏆 {milestone_posts} Verified Milestone Posts • {total_games} Tracked Titles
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
    """Render 4 Hero KPI Cards with embedded SVG area sparklines (Image 1 & Image 3 style)."""
    svg_rev = _svg_sparkline(
        [12, 18, 25, 31, 45, 62, 88, 100],
        stroke="#2563EB",
        fill_rgba="rgba(37, 99, 235, 0.11)",
    )
    svg_sales = _svg_sparkline(
        [10, 22, 19, 36, 48, 54, 79, 95],
        stroke="#0EA5E9",
        fill_rgba="rgba(14, 165, 233, 0.11)",
    )
    svg_ccu = _svg_sparkline(
        [35, 28, 46, 40, 68, 55, 82, 76],
        stroke="#10B981",
        fill_rgba="rgba(16, 185, 129, 0.11)",
    )
    svg_blue = _svg_sparkline(
        [18, 35, 24, 52, 41, 74, 62, 92],
        stroke="rgba(255, 255, 255, 0.92)",
        fill_rgba="rgba(255, 255, 255, 0.16)",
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
                <span class="sp-kpi-title">Verified Ground-Truth Anchors</span>
                <span class="sp-kpi-year">ISteamNews</span>
            </div>
            <div class="sp-kpi-body">
                <div class="sp-kpi-value">{milestone_games_count} Titles</div>
            </div>
            <div class="sp-kpi-footer">
                <span class="sp-kpi-delta">✓ {total_anns:,} Posts Scanned</span>
                <span class="sp-kpi-sub">Official Dev Milestones</span>
            </div>
            {svg_blue}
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
    r = 42.0
    circumference = 2.0 * math.pi * r
    offset = 0.0
    circles_svg = [
        f'<circle cx="56" cy="56" r="{r}" fill="transparent" stroke="#F1F5F9" stroke-width="13" />'
    ]
    for _, count, color in segments:
        if count <= 0:
            continue
        frac = count / total
        dash = max(frac * circumference - 2.5, 1.0)
        gap = circumference - dash
        circles_svg.append(
            f'<circle cx="56" cy="56" r="{r}" fill="transparent" stroke="{color}" '
            f'stroke-width="13" stroke-dasharray="{dash:.2f} {gap:.2f}" '
            f'stroke-dashoffset="{-offset:.2f}" stroke-linecap="butt" '
            f'transform="rotate(-90 56 56)" />'
        )
        offset += frac * circumference

    legend_items = []
    for label, count, color in segments:
        legend_items.append(
            f'<div class="sp-legend-item">'
            f'<div class="sp-legend-top"><span class="sp-legend-dot" style="background:{color};"></span>{html.escape(label)}</div>'
            f'<div class="sp-legend-num">{count:02d}</div>'
            f"</div>"
        )

    return f"""
    <div class="sp-bento-card">
        <div class="sp-bento-card-title">{html.escape(title)}</div>
        <div class="sp-donut-wrap">
            <div class="sp-donut-svg-box">
                <svg width="112" height="112" viewBox="0 0 112 112">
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
    """Render Pepper CRM (Image 4) 4-column Summary + 3 Donut Ring Bento Row."""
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
                    <div class="sp-summary-label">Median Paid Game Sales (P50)</div>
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
    """Render RelationHub-style Dark Charcoal Progress Card with striped lime highlight bar."""
    if not bars:
        return
    max_val = max((v for _, v, _ in bars), default=1.0) or 1.0
    max_idx = max(range(len(bars)), key=lambda i: bars[i][1])

    cols_html = []
    labels_html = []
    for idx, (label, val, callout_text) in enumerate(bars[:6]):
        pct_h = int(max(18.0, (val / max_val) * 100.0))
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

    card_html = f"""
    <div class="sp-dark-card">
        <div class="sp-dark-card-top">
            <div>
                <div class="sp-dark-card-title">{html.escape(title)}</div>
                <div class="sp-dark-card-sub">{html.escape(subtitle)}</div>
            </div>
            <span class="sp-dark-badge">↑ Top Cohort</span>
        </div>
        <div class="sp-bar-columns">
            {''.join(cols_html)}
        </div>
        <div class="sp-bar-labels">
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
        banner_url = f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{app_id}/header.jpg"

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
                        <span class="sp-ms-gamename">{name}</span>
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
    """Render a Pepper-CRM & RelationHub style rich SaaS HTML table with Steam thumbnails & pills."""
    tr_list: list[str] = []
    for idx, r in enumerate(rows):
        app_id = int(r["app_id"])
        rank = r.get("top_seller_rank")
        rank_str = f"#{rank}" if rank else "Bench"
        name = html.escape(str(r.get("name") or "Unknown"))
        dev = html.escape(str(r.get("developer") or r.get("publisher") or "Steam Studio")[:28])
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

        # Method / Stage Pill (Pepper CRM style)
        if milestone:
            stage_pill = f'<span class="sp-pill sp-pill-emerald">✓ Verified ({format_compact(milestone)})</span>'
        elif is_free:
            stage_pill = '<span class="sp-pill sp-pill-purple">F2P Telemetry</span>'
        elif owners_p50 >= 2_000_000:
            stage_pill = '<span class="sp-pill sp-pill-blue">Blockbuster ML</span>'
        else:
            stage_pill = '<span class="sp-pill sp-pill-amber">Boxleiter + RF</span>'

        # Sentiment Flag Circle
        if score >= 85:
            flag_html = f'<span class="sp-flag-circle sp-flag-top" title="{score:.1f}% Positive">★</span>'
        elif score >= 70:
            flag_html = f'<span class="sp-flag-circle sp-flag-good" title="{score:.1f}% Positive">✓</span>'
        else:
            flag_html = f'<span class="sp-flag-circle sp-flag-mid" title="{score:.1f}% Positive">!</span>'

        # First 2 core tags as dark RelationHub pills
        raw_tags = [t.strip() for t in str(r.get("top_tags") or "").split(",") if t.strip()][:2]
        tag_pills = " ".join(
            f'<span class="sp-pill sp-pill-slate">{html.escape(t)}</span>' for t in raw_tags
        )

        thumb_url = f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{app_id}/capsule_sm_120.jpg"
        row_cls = "sp-row-featured" if idx < 3 else ""

        tr_list.append(
            f"""
            <tr class="{row_cls}">
                <td style="font-weight:700; color:#64748B; width:56px;">{rank_str}</td>
                <td>
                    <div class="sp-game-cell">
                        <img class="sp-game-thumb" src="{thumb_url}" alt="{name}" loading="lazy" />
                        <div>
                            <div class="sp-game-name">{name}</div>
                            <div class="sp-game-sub">{dev} • {year}</div>
                        </div>
                    </div>
                </td>
                <td>{stage_pill}</td>
                <td>
                    <div style="display:flex; align-items:center; gap:8px;">
                        {flag_html}
                        <div>
                            <div style="font-weight:700; color:#0F172A;">{score:.1f}%</div>
                            <div style="font-size:0.71rem; color:#64748B;">{format_compact(reviews)} revs</div>
                        </div>
                    </div>
                </td>
                <td>{tag_pills}</td>
                <td style="text-align:right; font-weight:700;">{price_str}</td>
                <td style="text-align:right; color:#2563EB; font-weight:700;">{ccu:,}</td>
                <td style="text-align:right;" class="sp-num-bold">{owners_p50:,}</td>
                <td style="text-align:right;" class="sp-num-rev">${net_rev:,.0f}</td>
            </tr>
            """
        )

    table_html = f"""
    <div class="sp-table-card">
        <div class="sp-table-toolbar">
            <div class="sp-table-title">
                {html.escape(table_title)}
                <span class="sp-table-count">{len(rows)} Games</span>
            </div>
            <div style="font-size:0.76rem; color:#64748B; font-weight:600;">
                Showing Steam Capsule Art • Hybrid P50 Estimates • Net Developer Revenue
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


def apply_executive_plotly_theme(fig: go.Figure, height: int = 420) -> go.Figure:
    """Style Plotly charts to match the crisp light SaaS cards in Image 1 & Image 3."""
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(
            family="Plus Jakarta Sans, Inter, sans-serif",
            color="#1E293B",
            size=12,
        ),
        title_font=dict(
            family="Plus Jakarta Sans, Inter, sans-serif",
            color="#0F172A",
            size=15,
        ),
        height=height,
        margin=dict(l=16, r=16, t=48, b=20),
        hoverlabel=dict(
            bgcolor="#141619",
            font_size=12,
            font_family="Plus Jakarta Sans, sans-serif",
            font_color="#F8FAFC",
        ),
        xaxis=dict(
            gridcolor="#F1F5F9",
            linecolor="#E2E8F0",
            zerolinecolor="#E2E8F0",
        ),
        yaxis=dict(
            gridcolor="#F1F5F9",
            linecolor="#E2E8F0",
            zerolinecolor="#E2E8F0",
        ),
    )
    return fig


def render_milestone_feed_list(rows: list[dict[str, Any]], limit: int = 12) -> None:
    """Render RelationHub 'Leads list' / Event Dashboard 'Recent Sells' style announcement feed."""
    if not rows:
        return
    items_html: list[str] = []
    for idx, r in enumerate(rows[:limit]):
        app_id = int(r["app_id"])
        name = html.escape(str(r.get("name") or "Steam Title"))
        title = html.escape(str(r.get("title") or "")[:78])
        date_str = str(r.get("published_at") or "")[:10]
        kind = str(r.get("extracted_milestone_kind") or "copies_sold")
        ms_val = int(r.get("extracted_sales_milestone") or 0)
        thumb_url = f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{app_id}/capsule_sm_120.jpg"

        if kind == "dlc_milestone":
            badge_label = "DLC Expansion"
        elif kind == "copies_sold":
            badge_label = "Copies Sold"
        else:
            badge_label = "Players Reached"

        # Highlight the #1 milestone row in electric blue like Image 3 ("Recent Sells")
        if idx == 0:
            row_style = (
                "background: linear-gradient(90deg, #1868DB 0%, #2563EB 100%); "
                "color: #FFFFFF; border-radius: 12px; padding: 12px 16px; margin-bottom: 8px; "
                "display: grid; grid-template-columns: 2.2fr 0.9fr 0.9fr 1fr; align-items: center; gap: 12px;"
            )
            name_color = "#FFFFFF"
            sub_color = "rgba(255,255,255,0.82)"
            badge_html = f'<span class="sp-pill" style="background:rgba(255,255,255,0.2); color:#FFF;">{badge_label}</span>'
            val_color = "#FFFFFF"
        else:
            row_style = (
                "background: #FFFFFF; border-bottom: 1px solid #F1F5F9; "
                "padding: 11px 14px; display: grid; grid-template-columns: 2.2fr 0.9fr 0.9fr 1fr; "
                "align-items: center; gap: 12px;"
            )
            name_color = "#0F172A"
            sub_color = "#64748B"
            badge_html = f'<span class="sp-pill sp-pill-dark">{badge_label}</span>'
            val_color = "#0F172A"

        items_html.append(
            f"""
            <div style="{row_style}">
                <div style="display:flex; align-items:center; gap:12px; min-width:0;">
                    <img src="{thumb_url}" alt="{name}" style="width:52px; height:32px; border-radius:8px; object-fit:cover; flex-shrink:0; border:1px solid rgba(255,255,255,0.25);" />
                    <div style="min-width:0;">
                        <div style="font-weight:700; font-size:0.86rem; color:{name_color}; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">{name}</div>
                        <div style="font-size:0.74rem; color:{sub_color}; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">"{title}"</div>
                    </div>
                </div>
                <div style="font-size:0.75rem; color:{sub_color}; font-weight:600;">{date_str}</div>
                <div>{badge_html}</div>
                <div style="text-align:right; font-weight:800; font-size:0.95rem; color:{val_color}; font-variant-numeric:tabular-nums;">
                    {ms_val:,}
                </div>
            </div>
            """
        )

    block_html = f"""
    <div class="sp-bento-card" style="height:100%;">
        <div class="sp-bento-card-title">
            <span>Verified Celebratory Feed</span>
            <span style="background:#D9F938; color:#141619; font-size:0.72rem; font-weight:800; padding:4px 10px; border-radius:8px;">
                Latest Official Posts ▾
            </span>
        </div>
        <div style="max-height:455px; overflow-y:auto; padding-right:4px;">
            {''.join(items_html)}
        </div>
    </div>
    """
    st.markdown(_clean_html(block_html), unsafe_allow_html=True)


def render_single_game_hero_card(g_row: dict[str, Any]) -> None:
    """Render a RelationHub 'Balance' + Steam Banner Hero Card for the Game Inspector."""
    app_id = int(g_row["app_id"])
    name = html.escape(str(g_row.get("name") or "Unknown"))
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
    headline = html.escape(str(g_row.get("milestone_headline") or "Calibrated via Reviews + CCU + Playtime"))

    banner_url = f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{app_id}/header.jpg"
    raw_tags = [t.strip() for t in str(g_row.get("top_tags") or "").split(",") if t.strip()][:5]
    tag_pills = " ".join(
        f'<span class="sp-pill sp-pill-slate">{html.escape(t)}</span>' for t in raw_tags
    )

    ms_badge = (
        f'<span class="sp-pill sp-pill-emerald">✓ Confirmed Milestone: {int(milestone):,}</span>'
        if milestone
        else '<span class="sp-pill sp-pill-blue">Hybrid ML + Boxleiter Estimate</span>'
    )

    hero_html = f"""
    <div style="display:grid; grid-template-columns: 1.1fr 1.4fr; gap:16px; margin-bottom:18px;">
        <div class="sp-bento-card" style="display:flex; gap:18px; align-items:center;">
            <img src="{banner_url}" alt="{name}" style="width:210px; height:98px; border-radius:12px; object-fit:cover; border:1px solid #E2E8F0; flex-shrink:0;" />
            <div style="min-width:0;">
                <div style="display:flex; align-items:center; gap:8px; margin-bottom:4px;">
                    <span class="sp-pill sp-pill-dark">AppID #{app_id}</span>
                    {ms_badge}
                </div>
                <div style="font-size:1.25rem; font-weight:800; color:#0F172A; line-height:1.2;">{name}</div>
                <div style="font-size:0.80rem; color:#64748B; margin:4px 0 10px 0;">
                    {dev} • Published by {pub} • Released {year} • <b>{price_str}</b>
                </div>
                <div style="display:flex; flex-wrap:wrap; gap:6px;">{tag_pills}</div>
            </div>
        </div>

        <div class="sp-bento-card">
            <div class="sp-bento-card-title">
                <span>Revenue &amp; Telemetry Breakdown</span>
                <span style="font-size:0.74rem; color:#64748B; font-weight:600;">P10 / P50 / P90 Confidence Interval</span>
            </div>
            <div style="display:grid; grid-template-columns: repeat(3, 1fr); gap:14px;">
                <div style="border-right:1px dashed #E2E8F0; padding-right:10px;">
                    <div style="font-size:1.15rem; font-weight:800; color:#0F172A;">{p50:,}</div>
                    <div style="font-size:0.74rem; color:#64748B;">Estimated Owners (P50)</div>
                    <div style="font-size:0.72rem; color:#10B981; font-weight:700; margin-top:4px;">
                        Range: {format_compact(p10)} – {format_compact(p90)}
                    </div>
                </div>
                <div style="border-right:1px dashed #E2E8F0; padding-right:10px;">
                    <div style="font-size:1.15rem; font-weight:800; color:#059669;">{format_compact(net, "$")}</div>
                    <div style="font-size:0.74rem; color:#64748B;">Net Studio Revenue</div>
                    <div style="font-size:0.72rem; color:#64748B; font-weight:600; margin-top:4px;">
                        Gross: {format_compact(gross, "$")} (-{format_compact(deductions, "$")})
                    </div>
                </div>
                <div>
                    <div style="font-size:1.15rem; font-weight:800; color:#2563EB;">{ccu:,} CCU</div>
                    <div style="font-size:0.74rem; color:#64748B;">{reviews:,} Global Reviews ({score:.1f}%)</div>
                    <div style="font-size:0.72rem; color:#475569; font-weight:600; margin-top:4px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;" title="{headline}">
                        📢 {headline}
                    </div>
                </div>
            </div>
            <div class="sp-seg-bar">
                <div class="sp-seg-item" style="width:48%; background:#818CF8;" title="Net Developer Revenue"></div>
                <div class="sp-seg-item" style="width:30%; background:#2DD4BF;" title="Valve 30% Platform Cut"></div>
                <div class="sp-seg-item" style="width:22%; background:#D9F938;" title="VAT, Regional Pricing &amp; Refunds"></div>
            </div>
        </div>
    </div>
    """
    st.markdown(_clean_html(hero_html), unsafe_allow_html=True)

