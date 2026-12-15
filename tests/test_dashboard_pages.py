"""Unit and integration tests for modular dashboard pages, state context, and app shell."""

from __future__ import annotations

import html
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import polars as pl
import pytest
from streamlit.testing.v1 import AppTest

from steampulse.dashboard import app as dashboard_app
from steampulse.dashboard import pages, state
from steampulse.dashboard.pages import (
    PAGE_CATALOG,
    PAGE_MILESTONES,
    PAGE_OPTIONS,
    PAGE_OVERVIEW,
    PAGE_RADAR,
    PAGE_RENDERERS,
    PAGE_SIMULATOR,
)
from steampulse.dashboard.pages.catalog import filter_and_sort_catalog
from steampulse.dashboard.pages.milestones import select_milestone_spotlight_rows
from steampulse.dashboard.pages.overview import deduplicate_milestone_feed
from steampulse.dashboard.state import (
    build_dashboard_context,
    clear_dashboard_caches,
    compute_donut_segments,
    get_db,
)
from steampulse.dashboard.static_exporter import _seed_demo_catalog
from steampulse.storage.db import SteamPulseDB


@pytest.fixture(autouse=True)
def _reset_streamlit_caches() -> Iterator[None]:
    get_db.clear()
    clear_dashboard_caches()
    yield
    get_db.clear()
    clear_dashboard_caches()


def test_modular_dashboard_pages_structure_and_loc_budget() -> None:
    app_path = Path(dashboard_app.__file__).resolve()
    state_path = Path(state.__file__).resolve()
    pages_dir = Path(pages.__file__).resolve().parent

    assert len(app_path.read_text(encoding="utf-8").splitlines()) <= 400
    assert len(state_path.read_text(encoding="utf-8").splitlines()) <= 400

    expected_modules = (
        "__init__.py",
        "overview.py",
        "milestones.py",
        "catalog.py",
        "radar.py",
        "simulator.py",
    )
    for mod_name in expected_modules:
        mod_path = pages_dir / mod_name
        assert mod_path.is_file()
        assert len(mod_path.read_text(encoding="utf-8").splitlines()) <= 400

    assert set(PAGE_OPTIONS) == set(PAGE_RENDERERS.keys())
    assert len(PAGE_OPTIONS) == 5
    assert "spotlight_targets" not in app_path.read_text(encoding="utf-8")
    assert "spotlight_targets" not in (pages_dir / "milestones.py").read_text(encoding="utf-8")


def test_build_dashboard_context_empty_and_populated(tmp_path: Path) -> None:
    empty_db = SteamPulseDB(db_path=tmp_path / "empty.duckdb")
    assert build_dashboard_context(empty_db) is None

    pop_db = SteamPulseDB(db_path=tmp_path / "pop.duckdb")
    _seed_demo_catalog(pop_db)
    ctx = build_dashboard_context(pop_db)
    assert ctx is not None
    assert ctx.games_df.height >= 10
    assert ctx.paid_games_df.height + ctx.f2p_count == ctx.games_df.height
    assert ctx.total_ccu > 0
    assert ctx.total_owners > 0
    assert ctx.total_net_rev > 0
    assert ctx.milestone_games_count >= 1
    assert not ctx.milestone_anns.is_empty()

    sent_segs, quad_segs, price_segs = compute_donut_segments(ctx.games_df, pl.DataFrame())
    assert sum(c for _, c, _ in sent_segs) == ctx.games_df.height
    assert all(c == 0 for _, c, _ in quad_segs)
    assert sum(c for _, c, _ in price_segs) == ctx.games_df.height


def test_dynamic_milestone_spotlight_and_feed_deduplication() -> None:
    assert select_milestone_spotlight_rows(pl.DataFrame(), limit=8) == []
    assert deduplicate_milestone_feed(pl.DataFrame()) == []

    ms_df = pl.DataFrame(
        {
            "app_id": [101, 101, 202, 303, 404, 505],
            "name": ["Hit A", "Hit A", "Hit B", "Hit C", "Hit D", "Zero Null"],
            "extracted_sales_milestone": [5_000_000, 10_000_000, 2_000_000, 8_000_000, 2_000_000, None],
            "extracted_milestone_kind": [
                "copies_sold",
                "copies_sold",
                "players_reached",
                "copies_sold",
                "dlc_milestone",
                "copies_sold",
            ],
            "title": ["5M", "10M", "2M", "8M", "2M DLC", "No milestone"],
            "published_at": [
                datetime(2025, 1, 1),
                datetime(2025, 6, 1),
                datetime(2025, 2, 1),
                datetime(2025, 4, 1),
                datetime(2025, 5, 1),
                datetime(2025, 3, 1),
            ],
        }
    )

    spotlight = select_milestone_spotlight_rows(ms_df, limit=3)
    assert [r["app_id"] for r in spotlight] == [101, 303, 404]
    assert spotlight[0]["extracted_sales_milestone"] == 10_000_000
    assert select_milestone_spotlight_rows(ms_df, limit=0) == []

    dup_feed = pl.DataFrame(
        {
            "app_id": [101, 101, 101, 202],
            "extracted_sales_milestone": [10_000_000, 10_000_000, 5_000_000, None],
            "title": ["10M Post A", "10M Post B", "5M Post", "Null Post"],
        }
    )
    deduped = deduplicate_milestone_feed(dup_feed)
    assert len(deduped) == 2
    assert [(r["app_id"], r["extracted_sales_milestone"]) for r in deduped] == [
        (101, 10_000_000),
        (101, 5_000_000),
    ]


def test_catalog_filter_and_sort_helpers() -> None:
    games_df = pl.DataFrame(
        {
            "app_id": [1, 2, 3],
            "name": ["Elden Ring", "Balatro", "Marvel Rivals"],
            "developer": ["FromSoftware", "LocalThunk", "NetEase"],
            "top_tags": ["Action RPG, Souls-like", "Roguelike, Deckbuilding", "Hero Shooter, PvP"],
            "is_free": [False, False, True],
            "price_usd": [59.99, 14.99, 0.0],
            "net_revenue_usd": [80_000_000.0, 25_000_000.0, 0.0],
            "estimated_owners_p50": [30_000_000, 5_000_000, 40_000_000],
            "current_ccu": [48_000, 19_000, 150_000],
            "top_seller_rank": [1, 3, 2],
            "total_reviews": [765_000, 138_000, 250_000],
        }
    )

    paid = filter_and_sort_catalog(games_df, pricing_filter="Paid Only", sort_by_opt="Net Revenue ($)")
    assert paid["app_id"].to_list() == [1, 2]

    f2p = filter_and_sort_catalog(games_df, pricing_filter="Free-to-Play")
    assert f2p["app_id"].to_list() == [3]

    by_dev = filter_and_sort_catalog(games_df, search_query="localthunk")
    assert by_dev["app_id"].to_list() == [2]

    by_tag = filter_and_sort_catalog(games_df, search_query="souls-like")
    assert by_tag["app_id"].to_list() == [1]

    by_rank = filter_and_sort_catalog(games_df, sort_by_opt="Top Seller Rank")
    assert by_rank["app_id"].to_list() == [1, 3, 2]


def test_dashboard_app_shell_empty_and_multipage_navigation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app_file = str(Path(dashboard_app.__file__).resolve())

    empty_db_path = tmp_path / "app_empty.duckdb"
    monkeypatch.setenv("STEAMPULSE_DB_PATH", str(empty_db_path))
    get_db.clear()
    clear_dashboard_caches()

    at_empty = AppTest.from_file(app_file).run(timeout=30)
    assert not at_empty.exception
    assert any("Database is empty" in w.value for w in at_empty.warning)

    pop_db_path = tmp_path / "app_populated.duckdb"
    pop_db = SteamPulseDB(db_path=pop_db_path)
    _seed_demo_catalog(pop_db)
    monkeypatch.setenv("STEAMPULSE_DB_PATH", str(pop_db_path))
    get_db.clear()
    clear_dashboard_caches()

    at = AppTest.from_file(app_file).run(timeout=30)
    assert not at.exception
    assert len(at.sidebar.radio) == 1
    assert list(at.sidebar.radio[0].options) == list(PAGE_OPTIONS)

    for page_name in (
        PAGE_OVERVIEW,
        PAGE_MILESTONES,
        PAGE_CATALOG,
        PAGE_RADAR,
        PAGE_SIMULATOR,
    ):
        at = at.sidebar.radio[0].set_value(page_name).run(timeout=30)
        assert not at.exception, f"Page {page_name} raised exception: {at.exception}"
        expected_title = html.escape(page_name.split(" ", 1)[1])
        assert any(expected_title in m.value for m in at.markdown)

    # Verify Catalog Raw Grid mode also renders cleanly
    at = at.sidebar.radio[0].set_value(PAGE_CATALOG).run(timeout=30)
    view_select = next(sb for sb in at.selectbox if sb.label.endswith("View Mode"))
    at = view_select.set_value("Raw Grid").run(timeout=30)
    assert not at.exception
    assert len(at.dataframe) >= 1

    # Verify Radar toggle interaction and Simulator cohort switch render cleanly
    at = at.sidebar.radio[0].set_value(PAGE_RADAR).run(timeout=30)
    assert not at.exception
    assert len(at.toggle) == 1
    at = at.toggle[0].set_value(False).run(timeout=30)
    assert not at.exception

    at = at.sidebar.radio[0].set_value(PAGE_SIMULATOR).run(timeout=30)
    assert not at.exception
    cohort_select = next(sb for sb in at.selectbox if sb.label == "Comparison Cohort")
    at = cohort_select.set_value("Top-Seller Cohort Only").run(timeout=30)
    assert not at.exception
    assert any("Top-Seller Cohort" in m.value for m in at.markdown)
