"""DuckDB analytical database manager integrated with Polars DataFrames."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import polars as pl

from steampulse.config import DEFAULT_DB_PATH


class SteamPulseDB:
    """Local DuckDB storage manager for game metadata, tags, dev announcements, CCU, and sales estimates."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def connect(self, read_only: bool = False) -> duckdb.DuckDBPyConnection:
        """Open a connection to the DuckDB database file."""
        return duckdb.connect(str(self.db_path), read_only=read_only)

    def _init_schema(self) -> None:
        """Initialize analytical tables if they do not exist."""
        with self.connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS games (
                    app_id INTEGER PRIMARY KEY,
                    name VARCHAR NOT NULL,
                    top_seller_rank INTEGER,
                    developer VARCHAR,
                    publisher VARCHAR,
                    release_date VARCHAR,
                    release_year INTEGER,
                    price_usd DOUBLE DEFAULT 0.0,
                    discount_pct INTEGER DEFAULT 0,
                    is_free BOOLEAN DEFAULT FALSE,
                    positive_reviews INTEGER DEFAULT 0,
                    negative_reviews INTEGER DEFAULT 0,
                    total_reviews INTEGER DEFAULT 0,
                    review_score_pct DOUBLE DEFAULT 0.0,
                    current_ccu INTEGER DEFAULT 0,
                    peak_ccu INTEGER DEFAULT 0,
                    average_playtime_forever INTEGER DEFAULT 0,
                    median_playtime_forever INTEGER DEFAULT 0,
                    platforms VARCHAR DEFAULT 'Windows',
                    genres VARCHAR DEFAULT '',
                    data_source VARCHAR DEFAULT 'steam_top_sellers',
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS game_tags (
                    app_id INTEGER NOT NULL,
                    tag VARCHAR NOT NULL,
                    votes INTEGER DEFAULT 0,
                    tag_share DOUBLE DEFAULT 0.0,
                    PRIMARY KEY (app_id, tag)
                );

                CREATE TABLE IF NOT EXISTS dev_announcements (
                    gid VARCHAR PRIMARY KEY,
                    app_id INTEGER NOT NULL,
                    title VARCHAR NOT NULL,
                    contents VARCHAR,
                    published_at TIMESTAMP,
                    feedlabel VARCHAR,
                    announcement_type VARCHAR DEFAULT 'general',
                    extracted_sales_milestone BIGINT,
                    extracted_milestone_kind VARCHAR
                );

                CREATE TABLE IF NOT EXISTS ccu_snapshots (
                    app_id INTEGER NOT NULL,
                    captured_at TIMESTAMP NOT NULL,
                    ccu INTEGER NOT NULL,
                    PRIMARY KEY (app_id, captured_at)
                );

                CREATE TABLE IF NOT EXISTS sales_estimates (
                    app_id INTEGER PRIMARY KEY,
                    estimated_owners_p10 BIGINT NOT NULL,
                    estimated_owners_p50 BIGINT NOT NULL,
                    estimated_owners_p90 BIGINT NOT NULL,
                    effective_multiplier DOUBLE NOT NULL,
                    gross_revenue_usd DOUBLE NOT NULL,
                    net_revenue_usd DOUBLE NOT NULL,
                    confirmed_milestone_owners BIGINT,
                    milestone_headline VARCHAR,
                    dev_update_count INTEGER DEFAULT 0,
                    dev_activity_score DOUBLE DEFAULT 0.0,
                    estimation_method VARCHAR NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            # Ensure milestone_headline column exists if migrating an older DB file
            conn.execute(
                "ALTER TABLE sales_estimates ADD COLUMN IF NOT EXISTS milestone_headline VARCHAR;"
            )

    def reset_catalog(self) -> None:
        """Clear existing records prior to a fresh full-catalog collection."""
        with self.connect() as conn:
            conn.execute("DELETE FROM sales_estimates;")
            conn.execute("DELETE FROM dev_announcements;")
            conn.execute("DELETE FROM game_tags;")
            conn.execute("DELETE FROM games;")

    def upsert_games(self, games: list[dict[str, Any]]) -> int:
        """Insert or update game metadata records and record a CCU snapshot."""
        if not games:
            return 0

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        rows = []
        for g in games:
            pos = int(g.get("positive_reviews", 0) or 0)
            neg = int(g.get("negative_reviews", 0) or 0)
            tot = int(g.get("total_reviews", pos + neg) or (pos + neg))
            score = (
                float(g["review_score_pct"])
                if g.get("review_score_pct") is not None and tot == 0
                else (round((pos / tot) * 100.0, 2) if tot > 0 else 0.0)
            )
            rank_val = g.get("top_seller_rank")
            rows.append(
                (
                    int(g["app_id"]),
                    str(g["name"]),
                    int(rank_val) if rank_val is not None else None,
                    str(g.get("developer") or "Unknown"),
                    str(g.get("publisher") or "Unknown"),
                    str(g.get("release_date") or "Unknown"),
                    int(g.get("release_year") or 2025),
                    float(g.get("price_usd") or 0.0),
                    int(g.get("discount_pct") or 0),
                    bool(g.get("is_free", False)),
                    pos,
                    neg,
                    tot,
                    score,
                    int(g.get("current_ccu") or 0),
                    int(g.get("peak_ccu") or g.get("current_ccu") or 0),
                    int(g.get("average_playtime_forever") or 0),
                    int(g.get("median_playtime_forever") or 0),
                    str(g.get("platforms") or "Windows"),
                    str(g.get("genres") or ""),
                    str(g.get("data_source") or "steam_top_sellers"),
                    now,
                )
            )

        with self.connect() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO games (
                    app_id, name, top_seller_rank, developer, publisher,
                    release_date, release_year, price_usd, discount_pct, is_free,
                    positive_reviews, negative_reviews, total_reviews, review_score_pct,
                    current_ccu, peak_ccu, average_playtime_forever, median_playtime_forever,
                    platforms, genres, data_source, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            snapshots = [(r[0], now, r[14]) for r in rows if r[14] >= 0]
            if snapshots:
                conn.executemany(
                    "INSERT OR REPLACE INTO ccu_snapshots (app_id, captured_at, ccu) VALUES (?, ?, ?)",
                    snapshots,
                )
        return len(rows)

    def upsert_tags(self, tag_records: list[dict[str, Any]]) -> int:
        """Insert or replace tag associations for games."""
        if not tag_records:
            return 0
        rows = [
            (
                int(r["app_id"]),
                str(r["tag"]).strip(),
                int(r.get("votes") or 1),
                float(r.get("tag_share") or 0.0),
            )
            for r in tag_records
            if str(r.get("tag", "")).strip()
        ]
        with self.connect() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO game_tags (app_id, tag, votes, tag_share)
                VALUES (?, ?, ?, ?)
                """,
                rows,
            )
        return len(rows)

    def upsert_announcements(self, announcements: list[dict[str, Any]]) -> int:
        """Insert or replace developer announcements and extracted sales milestones."""
        if not announcements:
            return 0
        rows = [
            (
                str(a["gid"]),
                int(a["app_id"]),
                str(a.get("title") or ""),
                str(a.get("contents") or ""),
                a.get("published_at"),
                str(a.get("feedlabel") or "Community Announcements"),
                str(a.get("announcement_type") or "general"),
                a.get("extracted_sales_milestone"),
                a.get("extracted_milestone_kind"),
            )
            for a in announcements
        ]
        with self.connect() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO dev_announcements (
                    gid, app_id, title, contents, published_at, feedlabel,
                    announcement_type, extracted_sales_milestone, extracted_milestone_kind
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
        return len(rows)

    def upsert_sales_estimates(self, estimates: list[dict[str, Any]]) -> int:
        """Persist calculated owner and revenue estimates."""
        if not estimates:
            return 0
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        rows = [
            (
                int(e["app_id"]),
                int(e["estimated_owners_p10"]),
                int(e["estimated_owners_p50"]),
                int(e["estimated_owners_p90"]),
                float(e["effective_multiplier"]),
                float(e["gross_revenue_usd"]),
                float(e["net_revenue_usd"]),
                e.get("confirmed_milestone_owners"),
                e.get("milestone_headline"),
                int(e.get("dev_update_count") or 0),
                float(e.get("dev_activity_score") or 0.0),
                str(e.get("estimation_method") or "hybrid_boxleiter_ml"),
                now,
            )
            for e in estimates
        ]
        with self.connect() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO sales_estimates (
                    app_id, estimated_owners_p10, estimated_owners_p50, estimated_owners_p90,
                    effective_multiplier, gross_revenue_usd, net_revenue_usd,
                    confirmed_milestone_owners, milestone_headline,
                    dev_update_count, dev_activity_score,
                    estimation_method, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
        return len(rows)

    def fetch_games_df(self) -> pl.DataFrame:
        """Return all games ordered by Top Seller rank and review count."""
        with self.connect(read_only=True) as conn:
            return conn.sql(
                "SELECT * FROM games ORDER BY COALESCE(top_seller_rank, 9999) ASC, total_reviews DESC"
            ).pl()

    def fetch_tags_df(self) -> pl.DataFrame:
        """Return all game-tag associations as a Polars DataFrame."""
        with self.connect(read_only=True) as conn:
            return conn.sql("SELECT * FROM game_tags").pl()

    def fetch_announcements_df(self) -> pl.DataFrame:
        """Return all developer announcements as a Polars DataFrame."""
        with self.connect(read_only=True) as conn:
            return conn.sql(
                "SELECT * FROM dev_announcements ORDER BY published_at DESC"
            ).pl()

    def fetch_enriched_games_df(self) -> pl.DataFrame:
        """Return games joined with their sales/revenue estimates and aggregated tags."""
        with self.connect(read_only=True) as conn:
            return conn.sql(
                """
                WITH tag_agg AS (
                    SELECT
                        app_id,
                        STRING_AGG(tag, ', ' ORDER BY votes DESC) AS top_tags
                    FROM game_tags
                    GROUP BY app_id
                )
                SELECT
                    g.*,
                    COALESCE(t.top_tags, g.genres) AS top_tags,
                    s.estimated_owners_p10,
                    s.estimated_owners_p50,
                    s.estimated_owners_p90,
                    s.effective_multiplier,
                    s.gross_revenue_usd,
                    s.net_revenue_usd,
                    s.confirmed_milestone_owners,
                    s.milestone_headline,
                    COALESCE(s.dev_update_count, 0) AS dev_update_count,
                    COALESCE(s.dev_activity_score, 0.0) AS dev_activity_score,
                    COALESCE(s.estimation_method, 'pending') AS estimation_method
                FROM games g
                LEFT JOIN tag_agg t ON g.app_id = t.app_id
                LEFT JOIN sales_estimates s ON g.app_id = s.app_id
                ORDER BY COALESCE(g.top_seller_rank, 9999) ASC,
                         COALESCE(s.estimated_owners_p50, g.total_reviews * 30) DESC
                """
            ).pl()
