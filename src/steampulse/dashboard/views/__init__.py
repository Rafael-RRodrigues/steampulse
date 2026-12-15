"""Modular view modules and native st.navigation page registry for SteamPulse."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from steampulse.dashboard.state import DashboardContext
from steampulse.dashboard.views.catalog import render as render_catalog_view
from steampulse.dashboard.views.milestones import render as render_milestones_view
from steampulse.dashboard.views.overview import render as render_overview_view
from steampulse.dashboard.views.radar import render as render_radar_view
from steampulse.dashboard.views.simulator import render as render_simulator_view

PAGE_OVERVIEW = "🏠 Executive Overview"
PAGE_MILESTONES = "🏆 Verified Milestones"
PAGE_CATALOG = "📊 Catalog & Inspector"
PAGE_RADAR = "🧭 Subgenre & Synergy Radar"
PAGE_SIMULATOR = "🧪 Concept Simulator"


@dataclass(frozen=True)
class PageSpec:
    """Declarative metadata for registering a modular view with st.navigation."""

    label: str
    title: str
    icon: str
    script_path: str
    url_path: str
    renderer: Callable[[DashboardContext], None]
    default: bool = False


PAGE_SPECS: tuple[PageSpec, ...] = (
    PageSpec(
        label=PAGE_OVERVIEW,
        title="Executive Overview",
        icon="🏠",
        script_path="views/overview.py",
        url_path="overview",
        renderer=render_overview_view,
        default=True,
    ),
    PageSpec(
        label=PAGE_MILESTONES,
        title="Verified Milestones",
        icon="🏆",
        script_path="views/milestones.py",
        url_path="milestones",
        renderer=render_milestones_view,
    ),
    PageSpec(
        label=PAGE_CATALOG,
        title="Catalog & Inspector",
        icon="📊",
        script_path="views/catalog.py",
        url_path="catalog",
        renderer=render_catalog_view,
    ),
    PageSpec(
        label=PAGE_RADAR,
        title="Subgenre & Synergy Radar",
        icon="🧭",
        script_path="views/radar.py",
        url_path="radar",
        renderer=render_radar_view,
    ),
    PageSpec(
        label=PAGE_SIMULATOR,
        title="Concept Simulator",
        icon="🧪",
        script_path="views/simulator.py",
        url_path="simulator",
        renderer=render_simulator_view,
    ),
)

PAGE_OPTIONS: tuple[str, ...] = tuple(spec.label for spec in PAGE_SPECS)

PageRenderer = Callable[[DashboardContext], None]

PAGE_RENDERERS: dict[str, PageRenderer] = {spec.label: spec.renderer for spec in PAGE_SPECS}

__all__ = [
    "PAGE_CATALOG",
    "PAGE_MILESTONES",
    "PAGE_OPTIONS",
    "PAGE_OVERVIEW",
    "PAGE_RADAR",
    "PAGE_RENDERERS",
    "PAGE_SIMULATOR",
    "PAGE_SPECS",
    "PageRenderer",
    "PageSpec",
    "render_catalog_view",
    "render_milestones_view",
    "render_overview_view",
    "render_radar_view",
    "render_simulator_view",
]
