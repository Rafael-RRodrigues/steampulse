"""Unit and integration tests for SteamPulse analytics, NLP milestone extraction, and DuckDB storage."""

from __future__ import annotations

from pathlib import Path

from steampulse.analytics.milestone_extractor import (
    analyze_announcement,
    extract_milestone_from_text,
    summarize_dev_activity,
)
from steampulse.analytics.sales_estimator import HybridSalesEstimator
from steampulse.analytics.trend_analyzer import MarketTrendAnalyzer
from steampulse.storage.db import SteamPulseDB


def test_extract_milestone_from_text() -> None:
    val1, kind1 = extract_milestone_from_text(
        "Thank you everyone! We have officially sold over 1.5 million copies worldwide!"
    )
    assert val1 == 1_500_000
    assert kind1 == "copies_sold"

    val2, kind2 = extract_milestone_from_text(
        "Celebrating 500,000 copies sold on Steam this week!"
    )
    assert val2 == 500_000
    assert kind2 == "copies_sold"

    val3, kind3 = extract_milestone_from_text(
        "We just reached 2M players across the globe in our latest update."
    )
    assert val3 == 2_000_000
    assert kind3 == "players_reached"

    # Elden Ring celebratory lore-noun post
    val_er, kind_er = extract_milestone_from_text(
        "30 Million Tarnished",
        "Dearest Tarnished, we are profoundly thankful for your lasting devotion.",
    )
    assert val_er == 30_000_000
    assert kind_er == "players_reached"

    # Shadow of the Erdtree DLC milestone post
    val_dlc, kind_dlc = extract_milestone_from_text(
        "5 Million Tarnished in the Realm of Shadow",
        "To the many who tread the path left by Kindly Miquella, we extend our heartfelt gratitude.",
    )
    assert val_dlc == 5_000_000
    assert kind_dlc == "dlc_milestone"

    # Elden Ring Nightreign milestone post
    val_nr, kind_nr = extract_milestone_from_text(
        "ELDEN RING NIGHTREIGN - 3.5 million Nightfarers",
        "On the dawn of the fifth day, 3.5 million Nightfarers took up arms against the Night. Thank you for your support.",
    )
    assert val_nr == 3_500_000
    assert kind_nr == "players_reached"

    # Ignore tiny in-game numbers
    val_none, _ = extract_milestone_from_text("Fixed a bug where 50 copies of an item dropped.")
    assert val_none is None


def test_analyze_announcement_and_dev_summary() -> None:
    anns = [
        analyze_announcement(
            {
                "gid": "1",
                "app_id": 100,
                "title": "Celebrating 1 Million Copies Sold + Major Update 2.0!",
                "contents": "We surpassed 1 million copies sold!",
            }
        ),
        analyze_announcement(
            {
                "gid": "2",
                "app_id": 100,
                "title": "Hotfix Patch v2.0.1",
                "contents": "Bug fixes and balance tweaks.",
            }
        ),
    ]
    assert anns[0]["announcement_type"] == "milestone"
    assert anns[0]["extracted_sales_milestone"] == 1_000_000
    assert anns[1]["announcement_type"] == "patch"

    summary = summarize_dev_activity(anns)
    assert summary["confirmed_milestone_owners"] == 1_000_000
    assert summary["dev_update_count"] == 2
    assert summary["dev_activity_score"] > 20.0


def test_end_to_end_db_estimator_and_trends(tmp_path: Path) -> None:
    db_file = tmp_path / "test_steampulse.duckdb"
    db = SteamPulseDB(db_path=db_file)

    sample_games = [
        {
            "app_id": i,
            "name": f"Sample Game {i}",
            "top_seller_rank": i,
            "developer": "Dev Studio",
            "publisher": "Pub Studio",
            "release_date": "Oct 2025",
            "release_year": 2025 if i % 2 == 0 else 2024,
            "price_usd": 24.99 if i % 3 != 0 else 14.99,
            "discount_pct": 0,
            "is_free": False,
            "positive_reviews": 4500 * i,
            "negative_reviews": 500 * i,
            "total_reviews": 5000 * i,
            "review_score_pct": 90.0,
            "current_ccu": 1200 * i,
            "peak_ccu": 2500 * i,
            "average_playtime_forever": 900,
            "median_playtime_forever": 650,
            "platforms": "Windows, Linux",
            "genres": "Action, Roguelike",
        }
        for i in range(1, 9)
    ]
    assert db.upsert_games(sample_games) == 8

    tag_rows = []
    for i in range(1, 9):
        tag_rows.append({"app_id": i, "tag": "Action", "votes": 200, "tag_share": 0.4})
        tag_rows.append({"app_id": i, "tag": "Roguelike", "votes": 150, "tag_share": 0.3})
        if i <= 5:
            tag_rows.append({"app_id": i, "tag": "Deckbuilding", "votes": 120, "tag_share": 0.3})
    assert db.upsert_tags(tag_rows) > 0

    estimator = HybridSalesEstimator()
    games_df = db.fetch_games_df()
    anns_df = db.fetch_announcements_df()
    estimates = estimator.estimate_catalog(games_df, anns_df)
    assert len(estimates) == 8
    db.upsert_sales_estimates(estimates)

    enriched_df = db.fetch_enriched_games_df()
    tags_df = db.fetch_tags_df()
    assert enriched_df.height == 8
    assert (enriched_df["estimated_owners_p50"] > enriched_df["total_reviews"]).all()

    analyzer = MarketTrendAnalyzer()
    trends_df = analyzer.analyze_tag_trends(enriched_df, tags_df, min_games=3)
    assert not trends_df.is_empty()
    assert "blue_ocean_score" in trends_df.columns
    assert "market_quadrant" in trends_df.columns

    synergy_df = analyzer.analyze_tag_synergies(enriched_df, tags_df, min_pair_count=3)
    assert not synergy_df.is_empty()
    assert "synergy_lift" in synergy_df.columns

    sim = analyzer.simulate_new_game(
        enriched_df,
        tags_df,
        selected_tags=["Action", "Deckbuilding"],
        price_usd=19.99,
    )
    assert sim["owners_p50"] > 0
    assert sim["net_revenue_p50_usd"] > 0

    brackets_df = analyzer.analyze_price_brackets(enriched_df)
    assert not brackets_df.is_empty()
    assert "price_bracket" in brackets_df.columns


def test_dashboard_ui_components() -> None:
    from steampulse.dashboard.components import (
        _build_svg_donut_card,
        _short_price_tier_label,
        _steam_thumb_html,
        _svg_sparkline,
        format_compact,
    )

    assert format_compact(2_500_000_000, "$") == "$2.50B"
    assert format_compact(30_000_000) == "30.00M"
    assert format_compact(500_000) == "500.0K"

    assert _short_price_tier_label("1. Free-to-Play ($0)") == "F2P ($0)"
    assert _short_price_tier_label("4. AA Tier ($30–$49.99)") == "AA $30–49"
    assert _short_price_tier_label("5. AAA Full Price ($50+)") == "AAA $50+"

    thumb_html = _steam_thumb_html(1245620, "ELDEN RING")
    assert "onerror=" in thumb_html
    assert "ER" in thumb_html

    spark_svg = _svg_sparkline([10, 25, 40, 80], "#2563EB", "rgba(37,99,235,0.1)")
    assert "<svg" in spark_svg
    assert 'stroke="#2563EB"' in spark_svg

    donut_html = _build_svg_donut_card(
        title="Score",
        center_label="Total",
        center_value="54",
        segments=[("Score 80-100", 18, "#10B981"), ("Score 50-79", 12, "#F59E0B")],
    )
    assert "sp-donut-svg-box" in donut_html
    assert "54" in donut_html

