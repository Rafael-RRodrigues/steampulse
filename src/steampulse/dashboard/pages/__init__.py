"""Modular page views and navigation registry for the SteamPulse dashboard."""

from __future__ import annotations

from collections.abc import Callable

from steampulse.dashboard.pages.catalog import render as render_catalog_page
from steampulse.dashboard.pages.milestones import render as render_milestones_page
from steampulse.dashboard.pages.overview import render as render_overview_page
from steampulse.dashboard.pages.radar import render as render_radar_page
from steampulse.dashboard.pages.simulator import render as render_simulator_page
from steampulse.dashboard.state import DashboardContext

PAGE_OVERVIEW = "🏠 Executive Overview"
PAGE_MILESTONES = "🏆 Verified Milestones"
PAGE_CATALOG = "📊 Catalog & Inspector"
PAGE_RADAR = "🧭 Subgenre & Synergy Radar"
PAGE_SIMULATOR = "🧪 Concept Simulator"

PAGE_OPTIONS: tuple[str, ...] = (
    PAGE_OVERVIEW,
    PAGE_MILESTONES,
    PAGE_CATALOG,
    PAGE_RADAR,
    PAGE_SIMULATOR,
)

PageRenderer = Callable[[DashboardContext], None]

PAGE_RENDERERS: dict[str, PageRenderer] = {
    PAGE_OVERVIEW: render_overview_page,
    PAGE_MILESTONES: render_milestones_page,
    PAGE_CATALOG: render_catalog_page,
    PAGE_RADAR: render_radar_page,
    PAGE_SIMULATOR: render_simulator_page,
}

__all__ = [
    "PAGE_CATALOG",
    "PAGE_MILESTONES",
    "PAGE_OPTIONS",
    "PAGE_OVERVIEW",
    "PAGE_RADAR",
    "PAGE_RENDERERS",
    "PAGE_SIMULATOR",
    "PageRenderer",
    "render_catalog_page",
    "render_milestones_page",
    "render_overview_page",
    "render_radar_page",
    "render_simulator_page",
]
