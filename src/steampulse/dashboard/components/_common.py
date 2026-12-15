"""Shared formatting, CSS injection, SVG geometry, and autoescaped Jinja2 helpers."""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
from typing import Any

import streamlit as st
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

DASHBOARD_DIR = Path(__file__).resolve().parents[1]
ASSETS_DIR = DASHBOARD_DIR / "assets"
TEMPLATES_DIR = DASHBOARD_DIR / "templates"
THEME_CSS_PATH = ASSETS_DIR / "theme.css"
LOGO_PATH = ASSETS_DIR / "logo.svg"
LOGO_ICON_PATH = ASSETS_DIR / "logo_icon.svg"


def _clean_html(raw: str) -> str:
    """Collapse indentation so Streamlit Markdown never treats HTML lines as code blocks."""
    return "\n".join(line.strip() for line in raw.splitlines() if line.strip())


@lru_cache(maxsize=1)
def load_theme_css() -> str:
    """Load the external Executive SaaS Bento stylesheet once per process."""
    return THEME_CSS_PATH.read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def get_jinja_env() -> Environment:
    """Build a cached Jinja2 Environment with strict HTML/XML autoescaping."""
    return Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(
            enabled_extensions=("html", "xml"),
            default_for_string=True,
            default=True,
        ),
        trim_blocks=True,
        lstrip_blocks=True,
    )


def render_template(template_name: str, **context: Any) -> str:
    """Render a Jinja2 HTML template with autoescaping and collapse indentation."""
    template = get_jinja_env().get_template(template_name)
    return _clean_html(template.render(**context))


def render_markdown_template(template_name: str, **context: Any) -> None:
    """Render an autoescaped Jinja2 HTML template into Streamlit markdown."""
    st.markdown(render_template(template_name, **context), unsafe_allow_html=True)


def inject_custom_css() -> None:
    """Inject modern SaaS Bento UI/UX stylesheet with full-width layout and high-contrast controls."""
    css_block = f"<style>\n{load_theme_css()}\n</style>"
    st.markdown(_clean_html(css_block), unsafe_allow_html=True)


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
    parts = raw_bracket.split(". ", 1)
    return parts[1][:12] if len(parts) > 1 else raw_bracket[:12]


def steam_thumb_parts(app_id: int, name: str) -> tuple[str, str]:
    """Return monogram fallback initials and Steam CDN capsule URL for an AppID."""
    initials = "".join(w[0] for w in name.split()[:2] if w).upper() or "SP"
    cdn_url = (
        f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/"
        f"{int(app_id)}/capsule_sm_120.jpg"
    )
    return initials, cdn_url


def _steam_thumb_html(app_id: int, name: str, width: int = 64, height: int = 32) -> Markup:
    """Render a Steam capsule thumbnail with graceful monogram fallback if ORB/CDN blocks it."""
    initials, cdn_url = steam_thumb_parts(app_id, name)
    return Markup(
        render_template(
            "steam_thumb.html",
            initials=initials,
            cdn_url=cdn_url,
            name=name,
            width=width,
            height=height,
        )
    )


def _svg_sparkline(points: list[float], stroke: str, fill_rgba: str) -> Markup:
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
    return Markup(
        render_template(
            "sparkline.html",
            width=int(w),
            height=int(h),
            path_d=path_d,
            area_d=area_d,
            stroke=stroke,
            fill_rgba=fill_rgba,
        )
    )


def _prepare_donut_context(
    title: str,
    center_label: str,
    center_value: str,
    segments: list[tuple[str, int, str]],
) -> dict[str, Any]:
    """Compute SVG arc geometry and legend entries for a Bento Donut Card."""
    total = sum(max(val, 0) for _, val, _ in segments) or 1
    r = 40.0
    circumference = 2.0 * math.pi * r
    offset = 0.0
    arcs: list[dict[str, str]] = []
    for _, count, color in segments:
        if count <= 0:
            continue
        frac = count / total
        dash = max(frac * circumference - 2.5, 1.0)
        gap = circumference - dash
        arcs.append(
            {
                "color": color,
                "dash": f"{dash:.2f}",
                "gap": f"{gap:.2f}",
                "offset": f"{-offset:.2f}",
            }
        )
        offset += frac * circumference

    return {
        "title": title,
        "center_label": center_label,
        "center_value": center_value,
        "radius": r,
        "arcs": arcs,
        "legend": [
            {"label": label, "color": color, "count_str": f"{count:02d}"}
            for label, count, color in segments
        ],
    }
