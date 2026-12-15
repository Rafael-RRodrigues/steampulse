"""Unit tests for modularized dashboard components (CSS, Jinja2 templates, cards, tables, charts)."""

from __future__ import annotations

import tomllib
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import plotly.graph_objects as go
import polars as pl

from steampulse.dashboard import components
from steampulse.dashboard.components import (
    LOGO_ICON_PATH,
    LOGO_PATH,
    THEME_CSS_PATH,
    apply_executive_plotly_theme,
    build_calibration_comparison_chart,
    build_ccu_baseline_chart,
    build_ccu_history_chart,
    build_price_distribution_chart,
    build_quadrant_bubble_chart,
    build_simulator_projection_chart,
    build_single_game_ccu_chart,
    build_synergy_chart,
    build_top_subgenres_chart,
    build_yearly_trajectory_chart,
    get_jinja_env,
    inject_custom_css,
    load_theme_css,
    render_bento_summary_and_donuts,
    render_dark_cohort_card,
    render_milestone_feed_list,
    render_milestone_spotlight_grid,
    render_plotly_card,
    render_saas_games_table,
    render_simulator_projection_kpis,
    render_sparkline_kpi_row,
    render_top_header,
)
from steampulse.dashboard.components.cards import (
    render_single_game_hero_card,
    render_yearly_momentum_strip,
)
from steampulse.dashboard.components.tables import render_saas_games_table as tables_render_table


def test_external_css_theme_and_injection_preserves_bento_palette() -> None:
    assert THEME_CSS_PATH.is_file()
    assert LOGO_PATH.is_file()
    assert LOGO_ICON_PATH.is_file()

    css_text = load_theme_css()
    assert "#F4F7FB" in css_text
    assert "#141619" in css_text
    assert "#D9F938" in css_text

    # Fragile Streamlit internal DOM CSS selectors must remain absent
    for fragile_selector in (
        '[class*="css"]',
        ".block-container",
        "stMainBlockContainer",
        "stAppDeployButton",
        'div[role="radiogroup"]',
        'label[data-baseweb="radio"]',
        "stNumberInputStepDown",
        "stNumberInputStepUp",
        "stNumberInputContainer",
        'div[data-testid="stPlotlyChart"]',
        'div[data-testid="stSelectbox"]',
        'button[kind="primary"]',
    ):
        assert fragile_selector not in css_text

    logo_svg = LOGO_PATH.read_text(encoding="utf-8")
    icon_svg = LOGO_ICON_PATH.read_text(encoding="utf-8")
    assert "#D9F938" in logo_svg and "#141619" in logo_svg
    assert "#D9F938" in icon_svg and "#141619" in icon_svg

    # Verify native Streamlit config preserves Executive SaaS Bento palette
    config_path = Path(__file__).resolve().parents[1] / ".streamlit" / "config.toml"
    cfg = tomllib.loads(config_path.read_text(encoding="utf-8"))
    assert cfg["theme"]["backgroundColor"] == "#F4F7FB"
    assert cfg["theme"]["sidebar"]["backgroundColor"] == "#141619"
    assert cfg["theme"]["sidebar"]["primaryColor"] == "#D9F938"
    assert cfg["client"]["toolbarMode"] == "minimal"
    assert "showSidebarNavigation" not in cfg["client"]

    rendered: list[str] = []
    with patch("steampulse.dashboard.components.st.markdown", side_effect=lambda h, **_: rendered.append(h)):
        inject_custom_css()

    assert len(rendered) == 1
    assert rendered[0].startswith("<style>")
    assert rendered[0].endswith("</style>")
    # No line may start with 4 spaces (prevents Streamlit Markdown code block rendering)
    assert all(not line.startswith("    ") for line in rendered[0].splitlines())


def test_modular_component_package_structure_and_loc_budget() -> None:
    pkg_dir = Path(components.__file__).resolve().parent
    assert not (pkg_dir.parent / "components.py").exists()
    for fname in ("__init__.py", "_common.py", "cards.py", "tables.py", "charts.py"):
        fpath = pkg_dir / fname
        assert fpath.is_file()
        assert len(fpath.read_text(encoding="utf-8").splitlines()) <= 400

    env = get_jinja_env()
    assert callable(env.autoescape) or env.autoescape is True


def test_cards_rendering_and_jinja_autoescaping() -> None:
    rendered: list[str] = []
    with patch("steampulse.dashboard.components.st.markdown", side_effect=lambda h, **_: rendered.append(h)):
        render_top_header(
            title="Executive <script>alert(1)</script>",
            subtitle="Market & Revenue Intelligence",
            total_games=100,
            milestone_posts=14,
            total_ccu=250_000,
        )
        render_sparkline_kpi_row(
            total_net_rev=1_250_000_000.0,
            total_owners=45_000_000,
            total_ccu=250_000,
            milestone_games_count=12,
            total_anns=640,
            paid_count=85,
            f2p_count=15,
            reference_year=2027,
        )
        render_simulator_projection_kpis(
            {
                "comparable_count": 18,
                "owners_p25": 25_000,
                "owners_p50": 110_000,
                "owners_p75": 350_000,
                "owners_p90": 900_000,
                "net_revenue_p25_usd": 310_000.0,
                "net_revenue_p50_usd": 1_450_000.0,
                "net_revenue_p75_usd": 4_200_000.0,
                "net_revenue_p90_usd": 11_000_000.0,
            }
        )
        render_bento_summary_and_donuts(
            median_paid_owners=180_000,
            median_paid_price=24.99,
            avg_review_score=87.4,
            sentiment_segments=[("90–100%", 40, "#10B981"), ("80–89%", 35, "#3B82F6")],
            quadrant_segments=[("Blue Ocean", 8, "#10B981"), ("Red Ocean", 4, "#EF4444")],
            price_segments=[("AAA ($50+)", 20, "#2563EB"), ("Indie (<$15)", 30, "#F59E0B")],
        )
        render_dark_cohort_card(
            title="Velocity <Tier>",
            subtitle="Median studio net",
            bars=[("Indie <$15", 200_000.0, "$200K"), ("AA $30–49", 2_500_000.0, "$2.5M")],
        )
        render_dark_cohort_card("Empty", "None", [])
        render_single_game_hero_card(
            {
                "app_id": 1245620,
                "name": "ELDEN <script>xss</script>",
                "developer": "FromSoftware & Co",
                "release_year": 2022,
                "price_usd": 59.99,
                "is_free": False,
                "gross_revenue_usd": 50_000_000.0,
                "net_revenue_usd": 32_500_000.0,
                "estimated_owners_p10": 1_000_000,
                "estimated_owners_p50": 2_000_000,
                "estimated_owners_p90": 3_000_000,
                "current_ccu": 40_000,
                "total_reviews": 500_000,
                "review_score_pct": 92.5,
                "top_tags": "Action RPG, Souls-like",
            }
        )
        render_yearly_momentum_strip(
            [
                {
                    "tag": "Roguelike",
                    "trend_direction": "Rising",
                    "first_year": 2022,
                    "latest_year": 2025,
                    "recent_median_net_rev_usd": 2_000_000.0,
                    "revenue_change_pct": 42.0,
                    "supply_change_pct": 15.0,
                    "momentum_score": 30.0,
                }
            ]
        )

    assert len(rendered) == 7
    assert "<script>alert(1)</script>" not in rendered[0]
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered[0]
    assert "2027" in rendered[1]
    assert "$1.25B" in rendered[1]
    assert "18 Comparable Titles" in rendered[2]
    assert "Catalog Benchmarks" in rendered[3]
    assert "sp-bar-callout" in rendered[4]
    assert "$2.5M" in rendered[4]
    assert "<script>xss</script>" not in rendered[5]
    assert "FromSoftware &amp; Co" in rendered[5]
    assert "No subgenres currently meet this threshold." in rendered[6]


def test_tables_and_feeds_rendering_and_xss_protection() -> None:
    assert tables_render_table is render_saas_games_table
    rendered: list[str] = []
    rows = [
        {
            "app_id": 1245620,
            "top_seller_rank": 1,
            "name": 'Hit <img src=x onerror="bad()">',
            "developer": "Studio A",
            "release_year": 2025,
            "is_free": False,
            "price_usd": 59.99,
            "review_score_pct": 92.0,
            "total_reviews": 120_000,
            "current_ccu": 45_000,
            "estimated_owners_p50": 5_000_000,
            "confirmed_milestone_owners": 5_000_000,
            "net_revenue_usd": 120_000_000.0,
            "top_tags": "Action RPG, Souls-like",
        },
        {
            "app_id": 730,
            "data_source": "broad_sample",
            "name": "Free Shooter",
            "developer": "Valve",
            "release_year": 2023,
            "is_free": True,
            "price_usd": 0.0,
            "review_score_pct": 76.0,
            "total_reviews": 500_000,
            "current_ccu": 800_000,
            "estimated_owners_p50": 20_000_000,
            "net_revenue_usd": 0.0,
            "top_tags": "FPS, Competitive",
        },
        {
            "app_id": 999,
            "name": "Bench Title",
            "developer": "Indie",
            "release_year": 2024,
            "is_free": False,
            "price_usd": 19.99,
            "review_score_pct": 62.0,
            "total_reviews": 2_500,
            "current_ccu": 250,
            "estimated_owners_p50": 90_000,
            "net_revenue_usd": 950_000.0,
            "top_tags": "Indie",
        },
        {
            "app_id": 1000,
            "name": "Blockbuster Unverified",
            "developer": "Big Studio",
            "release_year": 2024,
            "is_free": False,
            "price_usd": 39.99,
            "review_score_pct": 88.0,
            "total_reviews": 80_000,
            "current_ccu": 12_000,
            "estimated_owners_p50": 2_500_000,
            "net_revenue_usd": 45_000_000.0,
            "top_tags": "RPG",
        },
    ]
    spotlight = [
        {
            "app_id": 1,
            "name": "Game One",
            "extracted_sales_milestone": 1_000_000,
            "extracted_milestone_kind": "copies_sold",
            "title": "1M Copies!",
            "published_at": "2026-01-10",
        },
        {
            "app_id": 2,
            "name": "DLC Two",
            "extracted_sales_milestone": 500_000,
            "extracted_milestone_kind": "dlc_milestone",
            "title": "DLC Hit!",
            "published_at": "2026-02-15",
        },
        {
            "app_id": 3,
            "name": "Players Three",
            "extracted_sales_milestone": 2_000_000,
            "extracted_milestone_kind": "players_reached",
            "title": "2M Players!",
            "published_at": "2026-03-01",
        },
    ]

    with patch("steampulse.dashboard.components.st.markdown", side_effect=lambda h, **_: rendered.append(h)):
        render_saas_games_table(rows, table_title="Leaderboard <Test>")
        render_milestone_spotlight_grid([])
        render_milestone_spotlight_grid(spotlight)
        render_milestone_feed_list([])
        render_milestone_feed_list(spotlight, limit=3)

    assert len(rendered) == 3
    table_html, grid_html, feed_html = rendered
    assert "Leaderboard &lt;Test&gt;" in table_html
    assert '<img src=x onerror="bad()">' not in table_html
    assert "Sample" in table_html and "Bench" in table_html
    assert "F2P Telemetry" in table_html
    assert "Blockbuster ML" in table_html
    assert "Residual ML" in table_html
    assert "DLC Expansion" in grid_html and "Copies Sold" in grid_html and "Players Reached" in grid_html
    assert "linear-gradient(90deg, #1868DB" in feed_html
    assert "sp-pill-dark" in feed_html


def test_plotly_theme_and_reusable_chart_builders() -> None:
    fig_base = apply_executive_plotly_theme(go.Figure(), height=400, show_legend_bottom=False)
    assert fig_base.layout.height == 400
    assert fig_base.layout.paper_bgcolor == "#FFFFFF"

    paid_df = pl.DataFrame({"price_usd": [9.99, 19.99, 29.99, 59.99]})
    fig_price = build_price_distribution_chart(paid_df)
    assert len(fig_price.data) == 1

    trends_df = pl.DataFrame(
        {
            "tag": ["Roguelike", "Deckbuilding", "Souls-like"],
            "game_count": [12, 6, 8],
            "median_owners": [450_000, 620_000, 900_000],
            "median_net_revenue_usd": [3_200_000.0, 4_500_000.0, 12_000_000.0],
            "market_quadrant": [
                "Red Ocean (Crowded)",
                "Blue Ocean (High Opportunity)",
                "Consolidated Blockbuster",
            ],
        }
    )
    assert build_top_subgenres_chart(trends_df, limit=3, show_legend=True).layout.showlegend is not False
    assert build_top_subgenres_chart(trends_df, limit=3, show_legend=False).layout.showlegend is False
    assert len(build_quadrant_bubble_chart(trends_df).data) >= 1

    snaps_df = pl.DataFrame(
        {
            "app_id": [101, 101, 102, 102],
            "name": ["Hit A", "Hit A", "Hit B", "Hit B"],
            "captured_at": [
                datetime(2026, 12, 1),
                datetime(2026, 12, 8),
                datetime(2026, 12, 1),
                datetime(2026, 12, 8),
            ],
            "ccu": [1200, 1800, 900, 750],
        }
    )
    vel_df = pl.DataFrame({"app_id": [101, 102], "name": ["Hit A", "Hit B"], "latest_ccu": [1800, 750]})
    assert len(build_ccu_history_chart(snaps_df, [101, 102]).data) == 2
    assert len(build_ccu_baseline_chart(vel_df, limit=5).data) == 1

    single_ccu = build_single_game_ccu_chart(
        snaps_df.filter(pl.col("app_id") == 101),
        "Hit A",
        velocity_row={"momentum_7d_pct": 50.0, "momentum_30d_pct": 80.0, "ccu_velocity_per_day": 85.7},
    )
    assert "7d: +50.0%" in str(single_ccu.layout.title.text)

    cal_df = pl.DataFrame(
        {
            "name": ["Very Long Game Title Exceeding Twenty Nine Characters"],
            "confirmed_milestone_owners": [1_500_000],
            "estimated_owners_p50": [1_420_000],
        }
    )
    fig_cal = build_calibration_comparison_chart(cal_df)
    assert len(fig_cal.data) == 2
    assert fig_cal.layout.xaxis.type == "log"

    syn_df = pl.DataFrame(
        {
            "pair_label": ["Roguelike + Deckbuilding"],
            "synergy_lift": [1.85],
            "pair_median_net_revenue_usd": [3_500_000.0],
            "co_occurrence_count": [6],
            "pair_median_owners": [450_000],
            "top_example_games": ["Balatro, Slay the Spire"],
        }
    )
    assert len(build_synergy_chart(syn_df).data) == 1

    yearly_df = pl.DataFrame(
        {
            "tag": ["Roguelike", "Roguelike"],
            "release_year": [2024, 2025],
            "median_net_revenue_usd": [1_200_000.0, 2_100_000.0],
            "hit_rate_100k_pct": [65.0, 75.0],
            "releases_count": [10, 14],
        }
    )
    assert build_yearly_trajectory_chart(yearly_df, ["Roguelike"], "median_net_revenue_usd", "Med Net").layout.yaxis.tickprefix == "$"
    assert build_yearly_trajectory_chart(yearly_df, ["Roguelike"], "hit_rate_100k_pct", "Hit %").layout.yaxis.ticksuffix == "%"

    fig_sim = build_simulator_projection_chart(
        {
            "cohort_label": "Stratified Steam Catalog",
            "comparable_count": 25,
            "net_revenue_p25_usd": 100_000.0,
            "net_revenue_p50_usd": 450_000.0,
            "net_revenue_p75_usd": 1_200_000.0,
            "net_revenue_p90_usd": 4_000_000.0,
        }
    )
    assert "25 Titles" in str(fig_sim.layout.title.text)

    mock_container = MagicMock()
    with (
        patch("steampulse.dashboard.components.charts.st.container", return_value=mock_container) as cnt_mock,
        patch("steampulse.dashboard.components.charts.st.plotly_chart") as chart_mock,
    ):
        render_plotly_card(fig_sim, config={"displayModeBar": False})
    cnt_mock.assert_called_once_with(border=True)
    mock_container.__enter__.assert_called_once()
    chart_mock.assert_called_once_with(fig_sim, use_container_width=True, config={"displayModeBar": False})


def test_component_edge_cases_and_formatting() -> None:
    from steampulse.dashboard.components import (
        _short_price_tier_label,
        _svg_sparkline,
        format_compact,
        render_ccu_velocity_card,
        render_simulator_cohort_banner,
    )

    assert format_compact(None) == "—"
    assert format_compact(420.0, "$") == "$420"
    assert _short_price_tier_label("2. Budget Indie (<$15)") == "Indie <$15"
    assert _short_price_tier_label("3. Mid-Tier ($15–$29.99)") == "Mid $15–29"
    assert _short_price_tier_label("9. Custom Ultra Tier") == "Custom Ultra"
    assert "<svg" in _svg_sparkline([10.0], "#2563EB", "rgba(37,99,235,0.1)")

    rendered: list[str] = []
    with patch("steampulse.dashboard.components.st.markdown", side_effect=lambda h, **_: rendered.append(h)):
        render_simulator_cohort_banner({})
        render_simulator_cohort_banner(
            {
                "cohort_label": "Demo Cohort",
                "survivorship_bias_risk": "moderate",
                "cohort_disclaimer": "Demo disclaimer",
                "comparable_count": 5,
                "catalog_total_count": 10,
                "cohort_breakdown": {"top_sellers": 3, "benchmarks": 1, "broad_sample": 0, "demo_snapshot": 1},
            }
        )
        render_ccu_velocity_card([])
        render_ccu_velocity_card(
            [
                {
                    "app_id": 55,
                    "name": "Prev Delta App",
                    "latest_ccu": 900,
                    "snapshots_count": 2,
                    "momentum_7d_pct": None,
                    "momentum_30d_pct": None,
                    "momentum_prev_pct": 10.0,
                    "ccu_velocity_per_day": 50.0,
                }
            ],
            max_snapshots=2,
        )
        render_yearly_momentum_strip([])

    assert len(rendered) == 2
    assert "Moderate Bias Risk" in rendered[0]
    assert "1 Demo" in rendered[0]
    assert "Velocity: +50.0 CCU/d" in rendered[1]

