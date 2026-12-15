"""DuckDB analytical database manager integrated with Polars DataFrames."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import duckdb
import polars as pl

from steampulse.config import DEFAULT_DB_PATH, current_year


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
                    is_dlc BOOLEAN DEFAULT FALSE,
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
                    last_seen_run_id VARCHAR,
                    in_latest_top_sellers BOOLEAN DEFAULT FALSE,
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

                CREATE TABLE IF NOT EXISTS collection_runs (
                    run_id VARCHAR PRIMARY KEY,
                    started_at TIMESTAMP NOT NULL,
                    completed_at TIMESTAMP NOT NULL,
                    scope VARCHAR NOT NULL,
                    games_count INTEGER DEFAULT 0,
                    status VARCHAR NOT NULL
                );

                CREATE TABLE IF NOT EXISTS calibration_metrics (
                    metric_id VARCHAR PRIMARY KEY,
                    status VARCHAR NOT NULL,
                    model_name VARCHAR NOT NULL,
                    n_anchors INTEGER NOT NULL,
                    min_anchors_required INTEGER NOT NULL,
                    cv_folds INTEGER NOT NULL,
                    cv_mae DOUBLE,
                    cv_mape_pct DOUBLE,
                    cv_rmsle DOUBLE,
                    baseline_mae DOUBLE,
                    baseline_mape_pct DOUBLE,
                    baseline_rmsle DOUBLE,
                    excluded_outliers INTEGER DEFAULT 0,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            # Ensure newer columns exist when migrating an older DB file
            conn.execute(
                "ALTER TABLE sales_estimates ADD COLUMN IF NOT EXISTS milestone_headline VARCHAR;"
            )
            conn.execute(
                "ALTER TABLE games ADD COLUMN IF NOT EXISTS is_dlc BOOLEAN DEFAULT FALSE;"
            )
            conn.execute(
                "ALTER TABLE games ADD COLUMN IF NOT EXISTS last_seen_run_id VARCHAR;"
            )
            conn.execute(
                "ALTER TABLE games ADD COLUMN IF NOT EXISTS in_latest_top_sellers BOOLEAN DEFAULT FALSE;"
            )

    def reset_catalog(self) -> None:
        """Explicitly clear catalog tables when a caller requests a clean wipe."""
        with self.connect() as conn:
            conn.execute("BEGIN TRANSACTION;")
            try:
                conn.execute("DELETE FROM sales_estimates;")
                conn.execute("DELETE FROM dev_announcements;")
                conn.execute("DELETE FROM game_tags;")
                conn.execute("DELETE FROM games;")
                conn.execute("DELETE FROM calibration_metrics;")
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise

    @staticmethod
    def _build_game_rows(
        games: list[dict[str, Any]],
        now: datetime,
        run_id: str | None = None,
    ) -> list[tuple[Any, ...]]:
        default_yr = current_year()
        rows: list[tuple[Any, ...]] = []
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
            rank_int = int(rank_val) if rank_val is not None else None
            in_top = bool(g.get("in_latest_top_sellers", rank_int is not None))
            rows.append(
                (
                    int(g["app_id"]),
                    str(g["name"]),
                    rank_int,
                    str(g.get("developer") or "Unknown"),
                    str(g.get("publisher") or "Unknown"),
                    str(g.get("release_date") or "Unknown"),
                    int(g.get("release_year") or default_yr),
                    float(g.get("price_usd") or 0.0),
                    int(g.get("discount_pct") or 0),
                    bool(g.get("is_free", False)),
                    bool(g.get("is_dlc", False)),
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
                    run_id or g.get("last_seen_run_id"),
                    in_top,
                    now,
                )
            )
        return rows

    @staticmethod
    def _build_tag_rows(tag_records: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
        return [
            (
                int(r["app_id"]),
                str(r["tag"]).strip(),
                int(r.get("votes") or 1),
                float(r.get("tag_share") or 0.0),
            )
            for r in tag_records
            if str(r.get("tag", "")).strip()
        ]

    @staticmethod
    def _build_announcement_rows(announcements: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
        return [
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

    @staticmethod
    def _build_estimate_rows(
        estimates: list[dict[str, Any]], now: datetime
    ) -> list[tuple[Any, ...]]:
        return [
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

    def sync_catalog_snapshot(
        self,
        games: list[dict[str, Any]],
        tag_records: list[dict[str, Any]],
        announcements: list[dict[str, Any]],
        *,
        estimates: list[dict[str, Any]] | None = None,
        scope: str = "top_sellers",
        clear_previous_ranks: bool = True,
        run_id: str | None = None,
        started_at: datetime | None = None,
    ) -> dict[str, Any]:
        """
        Atomically persist a catalog collection snapshot without deleting custom-tracked apps.
        Clears stale top_seller_rank flags on older rows, refreshes tags for synced app_ids,
        upserts games/announcements/CCU (and optional sales estimates), and logs the run
        in `collection_runs` inside a single DuckDB transaction.
        """
        now = datetime.now(UTC).replace(tzinfo=None)
        eff_run_id = run_id or uuid4().hex[:12]
        eff_started = started_at or now

        game_rows = self._build_game_rows(games, now=now, run_id=eff_run_id)
        tag_rows = self._build_tag_rows(tag_records)
        ann_rows = self._build_announcement_rows(announcements)
        est_rows = self._build_estimate_rows(estimates, now=now) if estimates else []
        synced_app_ids = sorted({r[0] for r in game_rows})

        with self.connect() as conn:
            conn.execute("BEGIN TRANSACTION;")
            try:
                if clear_previous_ranks:
                    conn.execute(
                        "UPDATE games SET top_seller_rank = NULL, in_latest_top_sellers = FALSE;"
                    )

                if game_rows:
                    conn.executemany(
                        """
                        INSERT OR REPLACE INTO games (
                            app_id, name, top_seller_rank, developer, publisher,
                            release_date, release_year, price_usd, discount_pct, is_free, is_dlc,
                            positive_reviews, negative_reviews, total_reviews, review_score_pct,
                            current_ccu, peak_ccu, average_playtime_forever, median_playtime_forever,
                            platforms, genres, data_source, last_seen_run_id,
                            in_latest_top_sellers, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        game_rows,
                    )
                    snapshots = [(r[0], now, r[15]) for r in game_rows if r[15] >= 0]
                    if snapshots:
                        conn.executemany(
                            "INSERT OR REPLACE INTO ccu_snapshots (app_id, captured_at, ccu) VALUES (?, ?, ?)",
                            snapshots,
                        )

                if synced_app_ids:
                    placeholders = ", ".join(["?"] * len(synced_app_ids))
                    conn.execute(
                        f"DELETE FROM game_tags WHERE app_id IN ({placeholders});",
                        synced_app_ids,
                    )
                    if tag_rows:
                        conn.executemany(
                            """
                            INSERT OR REPLACE INTO game_tags (app_id, tag, votes, tag_share)
                            VALUES (?, ?, ?, ?)
                            """,
                            tag_rows,
                        )

                if ann_rows:
                    conn.executemany(
                        """
                        INSERT OR REPLACE INTO dev_announcements (
                            gid, app_id, title, contents, published_at, feedlabel,
                            announcement_type, extracted_sales_milestone, extracted_milestone_kind
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        ann_rows,
                    )

                if est_rows:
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
                        est_rows,
                    )

                conn.execute(
                    """
                    INSERT OR REPLACE INTO collection_runs (
                        run_id, started_at, completed_at, scope, games_count, status
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    [eff_run_id, eff_started, now, scope, len(game_rows), "completed"],
                )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise

        return {
            "run_id": eff_run_id,
            "games_stored": len(game_rows),
            "tags_stored": len(tag_rows),
            "announcements_stored": len(ann_rows),
            "estimates_stored": len(est_rows),
        }

    def upsert_games(self, games: list[dict[str, Any]]) -> int:
        """Insert or update game metadata records and record a CCU snapshot."""
        if not games:
            return 0

        now = datetime.now(UTC).replace(tzinfo=None)
        rows = self._build_game_rows(games, now=now)

        with self.connect() as conn:
            conn.execute("BEGIN TRANSACTION;")
            try:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO games (
                        app_id, name, top_seller_rank, developer, publisher,
                        release_date, release_year, price_usd, discount_pct, is_free, is_dlc,
                        positive_reviews, negative_reviews, total_reviews, review_score_pct,
                        current_ccu, peak_ccu, average_playtime_forever, median_playtime_forever,
                        platforms, genres, data_source, last_seen_run_id,
                        in_latest_top_sellers, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    rows,
                )
                snapshots = [(r[0], now, r[15]) for r in rows if r[15] >= 0]
                if snapshots:
                    conn.executemany(
                        "INSERT OR REPLACE INTO ccu_snapshots (app_id, captured_at, ccu) VALUES (?, ?, ?)",
                        snapshots,
                    )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
        return len(rows)

    def upsert_tags(self, tag_records: list[dict[str, Any]]) -> int:
        """Insert or replace tag associations for games."""
        if not tag_records:
            return 0
        rows = self._build_tag_rows(tag_records)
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
        rows = self._build_announcement_rows(announcements)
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
        now = datetime.now(UTC).replace(tzinfo=None)
        rows = self._build_estimate_rows(estimates, now=now)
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

    def upsert_calibration_metrics(
        self, metrics: Mapping[str, Any], *, metric_id: str | None = None
    ) -> None:
        """Persist cross-validated calibration diagnostic metrics."""
        if not metrics:
            return
        now = datetime.now(UTC).replace(tzinfo=None)
        eff_id = metric_id or uuid4().hex[:12]
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO calibration_metrics (
                    metric_id, status, model_name, n_anchors, min_anchors_required,
                    cv_folds, cv_mae, cv_mape_pct, cv_rmsle,
                    baseline_mae, baseline_mape_pct, baseline_rmsle,
                    excluded_outliers, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    eff_id,
                    str(metrics.get("status") or "fallback_dynamic_boxleiter"),
                    str(metrics.get("model_name") or "Dynamic Boxleiter"),
                    int(metrics.get("n_anchors") or 0),
                    int(metrics.get("min_anchors_required") or 10),
                    int(metrics.get("cv_folds") or 0),
                    metrics.get("cv_mae"),
                    metrics.get("cv_mape_pct"),
                    metrics.get("cv_rmsle"),
                    metrics.get("baseline_mae"),
                    metrics.get("baseline_mape_pct"),
                    metrics.get("baseline_rmsle"),
                    int(metrics.get("excluded_outliers") or 0),
                    now,
                ],
            )

    def fetch_latest_calibration_metrics(self) -> dict[str, Any] | None:
        """Return the latest persisted calibration metrics record, if available."""
        with self.connect(read_only=True) as conn:
            df = cast(
                pl.DataFrame,
                conn.sql(
                    "SELECT * FROM calibration_metrics ORDER BY updated_at DESC LIMIT 1"
                ).pl(),
            )
        if df.is_empty():
            return None
        row: dict[str, Any] = df.to_dicts()[0]
        if isinstance(row.get("updated_at"), datetime):
            row["updated_at"] = row["updated_at"].strftime("%Y-%m-%d %H:%M UTC")
        return row

    def fetch_collection_runs_df(self) -> pl.DataFrame:
        """Return historical collection run metadata ordered newest first."""
        with self.connect(read_only=True) as conn:
            return cast(
                pl.DataFrame,
                conn.sql("SELECT * FROM collection_runs ORDER BY completed_at DESC").pl(),
            )

    def fetch_games_df(self) -> pl.DataFrame:
        """Return all games ordered by Top Seller rank and review count."""
        with self.connect(read_only=True) as conn:
            return cast(
                pl.DataFrame,
                conn.sql(
                    "SELECT * FROM games ORDER BY COALESCE(top_seller_rank, 9999) ASC, total_reviews DESC"
                ).pl(),
            )

    def fetch_tags_df(self) -> pl.DataFrame:
        """Return all game-tag associations as a Polars DataFrame."""
        with self.connect(read_only=True) as conn:
            return cast(pl.DataFrame, conn.sql("SELECT * FROM game_tags").pl())

    def fetch_announcements_df(self) -> pl.DataFrame:
        """Return all developer announcements as a Polars DataFrame."""
        with self.connect(read_only=True) as conn:
            return cast(
                pl.DataFrame,
                conn.sql("SELECT * FROM dev_announcements ORDER BY published_at DESC").pl(),
            )

    def fetch_enriched_games_df(self) -> pl.DataFrame:
        """Return games joined with their sales/revenue estimates and aggregated tags."""
        with self.connect(read_only=True) as conn:
            return cast(
                pl.DataFrame,
                conn.sql(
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
                ).pl(),
            )

    def insert_ccu_snapshots(
        self, snapshots: list[tuple[int, datetime, int]]
    ) -> int:
        """Atomically insert or replace explicit (app_id, captured_at, ccu) snapshots."""
        if not snapshots:
            return 0
        cleaned = [
            (
                int(app_id),
                ts.replace(tzinfo=None) if ts.tzinfo is not None else ts,
                max(int(ccu), 0),
            )
            for app_id, ts, ccu in snapshots
        ]
        with self.connect() as conn:
            conn.execute("BEGIN TRANSACTION;")
            try:
                conn.executemany(
                    "INSERT OR REPLACE INTO ccu_snapshots (app_id, captured_at, ccu) VALUES (?, ?, ?)",
                    cleaned,
                )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
        return len(cleaned)

    def fetch_ccu_snapshots_df(
        self,
        app_id: int | None = None,
        days: int | None = None,
    ) -> pl.DataFrame:
        """Return historical CCU snapshots joined with game names, ordered chronologically."""
        clauses: list[str] = []
        params: list[Any] = []
        if app_id is not None:
            clauses.append("c.app_id = ?")
            params.append(int(app_id))
        if days is not None and days > 0:
            cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=int(days))
            clauses.append("c.captured_at >= ?")
            params.append(cutoff)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"""
            SELECT
                c.app_id,
                COALESCE(g.name, 'App ' || CAST(c.app_id AS VARCHAR)) AS name,
                c.captured_at,
                c.ccu
            FROM ccu_snapshots c
            LEFT JOIN games g ON c.app_id = g.app_id
            {where_sql}
            ORDER BY c.captured_at ASC, c.app_id ASC
        """
        with self.connect(read_only=True) as conn:
            return cast(pl.DataFrame, conn.sql(query, params=params).pl())

    def fetch_ccu_velocity_df(
        self,
        reference_time: datetime | None = None,
        min_snapshots: int = 1,
    ) -> pl.DataFrame:
        """
        Compute per-game CCU historical statistics, 7-day & 30-day momentum,
        and daily CCU velocity from persisted `ccu_snapshots`.
        """
        params: list[Any] = []
        upper_filter = ""
        if reference_time is not None:
            ref_ts = (
                reference_time.replace(tzinfo=None)
                if reference_time.tzinfo is not None
                else reference_time
            )
            upper_filter = "WHERE c.captured_at <= ?"
            params.append(ref_ts)

        params.append(max(int(min_snapshots), 1))
        query = f"""
            WITH ranked AS (
                SELECT
                    c.app_id,
                    c.captured_at,
                    c.ccu,
                    COUNT(*) OVER (PARTITION BY c.app_id) AS snapshots_count,
                    MIN(c.captured_at) OVER (PARTITION BY c.app_id) AS first_captured_at,
                    MAX(c.captured_at) OVER (PARTITION BY c.app_id) AS latest_captured_at,
                    MAX(c.ccu) OVER (PARTITION BY c.app_id) AS peak_snapshot_ccu,
                    AVG(c.ccu) OVER (PARTITION BY c.app_id) AS avg_snapshot_ccu,
                    ROW_NUMBER() OVER (PARTITION BY c.app_id ORDER BY c.captured_at DESC) AS rn_desc
                FROM ccu_snapshots c
                {upper_filter}
            ),
            base AS (
                SELECT
                    app_id,
                    MAX(CASE WHEN rn_desc = 1 THEN ccu END) AS latest_ccu,
                    MAX(CASE WHEN rn_desc = 2 THEN ccu END) AS previous_ccu,
                    MAX(CASE WHEN rn_desc = 2 THEN captured_at END) AS previous_captured_at,
                    MAX(snapshots_count) AS snapshots_count,
                    MAX(first_captured_at) AS first_captured_at,
                    MAX(latest_captured_at) AS latest_captured_at,
                    MAX(peak_snapshot_ccu) AS peak_snapshot_ccu,
                    ROUND(MAX(avg_snapshot_ccu), 1) AS avg_snapshot_ccu
                FROM ranked
                GROUP BY app_id
            ),
            win7 AS (
                SELECT
                    app_id,
                    ccu AS baseline_7d_ccu,
                    captured_at AS baseline_7d_at,
                    ROW_NUMBER() OVER (PARTITION BY app_id ORDER BY captured_at ASC) AS rn
                FROM ranked
                WHERE captured_at < latest_captured_at
                  AND captured_at >= latest_captured_at - INTERVAL '7 days 12 hours'
            ),
            win30 AS (
                SELECT
                    app_id,
                    ccu AS baseline_30d_ccu,
                    captured_at AS baseline_30d_at,
                    ROW_NUMBER() OVER (PARTITION BY app_id ORDER BY captured_at ASC) AS rn
                FROM ranked
                WHERE captured_at < latest_captured_at
                  AND captured_at >= latest_captured_at - INTERVAL '30 days 12 hours'
            )
            SELECT
                b.app_id,
                COALESCE(g.name, 'App ' || CAST(b.app_id AS VARCHAR)) AS name,
                g.top_seller_rank,
                COALESCE(g.data_source, 'unknown') AS data_source,
                b.snapshots_count,
                b.first_captured_at,
                b.latest_captured_at,
                b.latest_ccu,
                b.previous_ccu,
                b.peak_snapshot_ccu,
                b.avg_snapshot_ccu,
                (b.latest_ccu - b.previous_ccu) AS delta_prev,
                ROUND(
                    ((b.latest_ccu - b.previous_ccu) * 100.0) / NULLIF(b.previous_ccu, 0),
                    2
                ) AS momentum_prev_pct,
                w7.baseline_7d_ccu,
                (b.latest_ccu - w7.baseline_7d_ccu) AS delta_7d,
                ROUND(
                    ((b.latest_ccu - w7.baseline_7d_ccu) * 100.0) / NULLIF(w7.baseline_7d_ccu, 0),
                    2
                ) AS momentum_7d_pct,
                w30.baseline_30d_ccu,
                (b.latest_ccu - w30.baseline_30d_ccu) AS delta_30d,
                ROUND(
                    ((b.latest_ccu - w30.baseline_30d_ccu) * 100.0) / NULLIF(w30.baseline_30d_ccu, 0),
                    2
                ) AS momentum_30d_pct,
                ROUND(
                    (b.latest_ccu - COALESCE(w7.baseline_7d_ccu, w30.baseline_30d_ccu, b.previous_ccu))
                    / GREATEST(
                        date_diff(
                            'second',
                            COALESCE(w7.baseline_7d_at, w30.baseline_30d_at, b.previous_captured_at),
                            b.latest_captured_at
                        ) / 86400.0,
                        1.0 / 24.0
                    ),
                    1
                ) AS ccu_velocity_per_day
            FROM base b
            LEFT JOIN games g ON b.app_id = g.app_id
            LEFT JOIN win7 w7 ON b.app_id = w7.app_id AND w7.rn = 1
            LEFT JOIN win30 w30 ON b.app_id = w30.app_id AND w30.rn = 1
            WHERE b.snapshots_count >= ?
            ORDER BY b.snapshots_count DESC,
                     ABS(COALESCE(b.latest_ccu - w7.baseline_7d_ccu, b.latest_ccu - w30.baseline_30d_ccu, b.latest_ccu - b.previous_ccu, 0)) DESC,
                     b.latest_ccu DESC
        """
        with self.connect(read_only=True) as conn:
            return cast(pl.DataFrame, conn.sql(query, params=params).pl())

