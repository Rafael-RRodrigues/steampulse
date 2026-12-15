# SteamPulse — Complete Engineering Review & Software Engineering Plan

> **Audit Scope:** Full static, architectural, data/ML, reliability, UI, and DevOps review of `Rafael-RRodrigues/steampulse` (~5,541 LOC across `src/`, `tests/`, and `.streamlit/`).  
> **Review Date:** December 2026

---

## Executive Summary & Master Checklist (Page 1)

**SteamPulse** is an impressive, functional end-to-end Python vertical slice (`Asyncio` + `DuckDB` + `Polars` + `scikit-learn` + `Typer` + `Streamlit` + `Plotly`). It has a clear domain model, creative NLP milestone extraction, and a polished visual design. To graduate from an advanced prototype into a production-grade market intelligence system, it needs targeted fixes for correctness bugs, data durability, ML statistical rigor, UI modularization, and automated QA/CI.

### Health Scorecard

| Dimension | Rating | Key Takeaway |
| :--- | :---: | :--- |
| **Product Vision & Domain Modeling** | 🟢 Strong | Clear pipeline from Steam/SteamSpy ingestion to hybrid sales estimation and Blue Ocean quadrants. |
| **Correctness & Edge Cases** | 🟡 Moderate | Active UI key-mismatch bug in Concept Simulator; hardcoded `2026` dates; non-marginal Valve revenue tiers. |
| **Data Durability & Concurrency** | 🔴 High Risk | `reset_catalog()` wipes all games/custom AppIDs on sync across non-atomic connections; uncached DB reads in UI. |
| **ML & Statistical Rigor** | 🔴 High Risk | In-sample RandomForest fitting on heuristic labels (target circularity) + severe top-seller survivorship bias. |
| **Collector Reliability & Observability** | 🔴 High Risk | Zero retries/backoff, blind `except Exception` swallowing errors, fragile regex HTML parsing, zero logging. |
| **Frontend & Code Maintainability** | 🟡 Moderate | `components.py` (1,807 LOC) and `app.py` (869 LOC) are monolithic; brittle Streamlit internal DOM CSS selectors. |
| **Testing, Packaging & CI/CD** | 🔴 High Risk | 4 test functions (202 LOC) for ~5.3k LOC; no lockfile or upper bounds; 48 `ruff` issues; no GitHub Actions CI. |

### Master Prioritized Engineering Checklist

- [x] **Phase 0 — Critical Bugs & Data Safety (P0)**
  - [x] Fix Concept Simulator key mismatch (`top_comparables` vs `top_comparable_games` in `dashboard/app.py:855`) so comparable releases actually render.
  - [x] Replace destructive `reset_catalog()` wipe with atomic upsert + soft-staleness/run-id tracking so custom AppIDs and history survive syncs.
  - [x] Replace hardcoded `2026` / `2025` year constants with dynamic `datetime.now(UTC).year` (injectable for deterministic tests).
  - [x] Implement true **marginal** Valve platform revenue tiers (30% ≤ \$10M, 25% \$10M–\$50M, 20% > \$50M) and dynamic revenue-bar widths in the Game Inspector.
  - [x] Persist `is_dlc` in DuckDB instead of brittle title substring matching (`"erdtree"`, `"dlc"`, `"expansion"`).
- [x] **Phase 1 — Collector Resilience & Observability (P1)**
  - [x] Add structured `logging` across collectors, remove blind `except Exception` swallows, and track per-run health metrics (`retries`, `steamspy_misses`, `ccu_misses`, `review_histogram_misses`).
  - [x] Add HTTP retry with exponential backoff + jitter (`collectors/http_utils.py`) respecting `429 Retry-After` and SteamSpy's ~1 req/sec `AsyncRateLimiter`.
  - [x] Replace regex HTML splitting in `SteamAPIClient.fetch_top_sellers()` with a structured `HTMLParser` (`_SteamSearchResultParser`).
  - [x] Narrow Cyrillic/language filtering in `ISteamNews` to a proportional threshold (>25%) so multilingual English patch notes aren't dropped.
- [x] **Phase 2 — Data Modeling, ML Calibration & Bias Control (P1)**
  - [x] Fix ML target circularity & leakage: train only on verified milestone ground-truths (or residual multiplier calibration) with k-fold cross-validation and logged MAE/MAPE/RMSLE metrics.
  - [x] Address Top-Seller survivorship bias in `simulate_new_game()` by sampling a broader stratified Steam catalog (or explicitly labeling "Top-Seller Cohort" vs "All-Steam" baselines).
  - [x] Surface unused persisted assets: wire `ccu_snapshots` historical charts and `analyze_yearly_trends()` into CLI and Dashboard.
  - [x] Wrap DuckDB writes in single atomic transactions, add schema migrations, and add `@st.cache_data` (with explicit invalidation on sync) in Streamlit.
- [x] **Phase 3 — Modularization & UI Architecture (P2)**
  - [x] Split `dashboard/components.py` (1,807 LOC) into external `assets/theme.css`, `charts.py`, `cards.py`, and `tables.py`.
  - [x] Split `dashboard/app.py` (869 LOC) into per-page modules (`pages/overview.py`, `milestones.py`, `catalog.py`, `radar.py`, `simulator.py`).
  - [x] Replace fragile Streamlit internal DOM CSS hacks where native Streamlit APIs (`st.navigation`, `st.metric`, `st.dataframe` column config) suffice.
  - [x] Remove `steampulse commit-and-push` from `cli.py`.
- [ ] **Phase 4 — Testing, Dependency Pinning & CI/CD (P1–P2)**
  - [x] Pin compatible version ranges in `pyproject.toml`, add `mypy` to `[project.optional-dependencies].dev`, configure `[tool.mypy]`, resolve all `src/` type errors (PEP 561 `py.typed`), and enforce `mypy src` in `.github/workflows/ci.yml`.
  - [ ] Generate and commit universal `uv.lock` lockfile via `uv lock` (requires online PyPI index access).
  - [x] Configure `[tool.ruff]`, resolve all 48 existing `ruff` findings, and enforce zero lint errors in CI.
  - [x] Expand `pytest` suite with mocked HTTP collector tests (`tests/test_collectors.py`), CLI `CliRunner` tests (`tests/test_cli.py`), and static exporter tests (`tests/test_static_exporter.py`).
  - [x] Add Streamlit `AppTest` smoke tests for dashboard pages (`tests/test_dashboard_pages.py` & `tests/test_dashboard_apptest.py`).
  - [x] Add GitHub Actions workflow (`.github/workflows/ci.yml`) running `ruff`, `mypy`, and `pytest` with coverage reporting on every push (`main`, `development`) and PR.

---

## Part 1 — Complete Technical Review

### 1. Correctness & Logic Bugs

1. **Silent Key Mismatch Hides Comparable Games (`src/steampulse/dashboard/app.py:855` vs `src/steampulse/analytics/trend_analyzer.py:537`)**
   - `MarketTrendAnalyzer.simulate_new_game()` returns `"top_comparable_games"`, but `dashboard/app.py` reads `sim_res.get("top_comparables")`.
   - **Impact:** The *"Closest Comparable Steam Releases"* table on the Concept Simulator page silently evaluates to falsy and never renders.

2. **Non-Marginal Valve Revenue Tiers & Hardcoded Inspector Breakdown (`src/steampulse/analytics/sales_estimator.py:192-199`, `src/steampulse/dashboard/components.py:1728-1730`)**
   - Valve's tiered cut is progressive: 30% on the first \$10M, 25% on \$10M–\$50M, and 20% above \$50M.
   - `compute_revenues()` currently applies a flat `0.26` (> \$10M) or `0.22` (> \$50M) cut to the *entire* post-VAT revenue, introducing artificial revenue jumps at the thresholds.
   - In `render_single_game_hero_card()`, the segmented breakdown bar hardcodes `48% / 30% / 22%` widths regardless of the game's actual net ratio (and displays it even for Free-to-Play titles with \$0 gross/net revenue).

3. **Hardcoded Calendar Years (`2025` / `2026`)**
   - `sales_estimator.py:180` (`2026 - release_year`), `trend_analyzer.py:156` (`release_year >= 2025`), `trend_analyzer.py:481-486` (`release_year=2026`), `steam_api.py:38,116-117,355,367` (`default_year=2026`), and `db.py:139` (`2025`).
   - **Impact:** Starting in 2027, age-discount realization, fallback release years, and "recent supply share" metrics silently drift.

4. **Brittle DLC Detection (`src/steampulse/analytics/sales_estimator.py:221`)**
   - `SteamAPIClient.fetch_app_store_details()` already retrieves `app_type == "dlc"` (`steam_api.py:359`), yet `pipeline.py:83` discards `is_dlc` before saving to DuckDB. `sales_estimator.py:221` then guesses DLC status via `"erdtree" in name_lower or "expansion" in name_lower or "dlc" in name_lower`.
   - **Impact:** Misclassifies DLCs without those words and falsely flags base games whose titles contain `"expansion"` or `"dlc"`.

5. **CLI `commit-and-push` Scope & Auditability Issues (`src/steampulse/cli.py:289-330`)**
   - Hardcodes `git add src/ tests/ README.md`, silently omitting changes in `pyproject.toml`, `.streamlit/`, `.github/`, or `docs/`.
   - Forges historical `GIT_AUTHOR_DATE` / `GIT_COMMITTER_DATE` with random offsets and sleeps 5–25 seconds, which breaks chronological git history and audit trails.

---

### 2. Data Durability, Storage & Concurrency (`src/steampulse/storage/db.py`, `collectors/pipeline.py`)

1. **Destructive Full-Catalog Wipe (`pipeline.py:253`, `db.py:106-112`)**
   - `collect_top_sellers()` calls `self.db.reset_catalog()`, deleting every row in `games`, `game_tags`, `dev_announcements`, and `sales_estimates`.
   - **Impact:**
     - Custom AppIDs added via `collect_single_app()` are wiped on the next Top Sellers sync.
     - Five separate DuckDB connections/transactions are opened (`reset_catalog` + 4 upserts); any failure mid-pipeline leaves a corrupted or empty database.
     - `ccu_snapshots` is not cleared, creating orphaned rows with no foreign-key integrity.

2. **DuckDB Locking & Uncached Streamlit Reads (`db.py:23-25`, `dashboard/app.py:46-51`)**
   - Every Streamlit widget interaction triggers a full script rerun that executes 3 separate `duckdb.connect(read_only=True)` queries plus `analyze_tag_trends()` with zero caching (`@st.cache_data`).
   - Triggering a write sync while another tab/process holds a read connection risks DuckDB file-lock conflicts.

3. **Unused Persisted Data**
   - `ccu_snapshots` is populated on every `upsert_games()` call (`db.py:171-176`), and `MarketTrendAnalyzer.analyze_yearly_trends()` (`trend_analyzer.py:250-284`) is fully implemented, yet neither is exposed in the CLI or Dashboard.

---

### 3. Data Science, ML & Statistical Methodology (`src/steampulse/analytics/`)

1. **In-Sample Overfitting & Target Circularity (`sales_estimator.py:122-160, 245-270`)**
   - `fit_calibration_model()` trains a 100-tree `RandomForestRegressor` on the exact catalog it immediately predicts on.
   - For ~85–90% of rows (games without confirmed milestones), the training label `y` is literally `heuristic_owners_p50`, which is a deterministic function of the input features `X`. The forest mostly memorizes the Boxleiter heuristic with minor distortion from ~8–15 weighted milestone games, and reports zero out-of-sample validation error.
   - Furthermore, the model is refitted from scratch on every `analyze` and `collect_single_app` call without versioning or diagnostics.

2. **Severe Survivorship Bias in the Concept Simulator (`trend_analyzer.py:418-538`)**
   - The underlying DuckDB catalog contains *only* Steam's Top 100 Sellers plus mega-hit benchmark titles (*Elden Ring*, *Palworld*, *Balatro*, *Black Myth: Wukong*).
   - Estimating a hypothetical new indie game's P25/P50/P75/P90 sales from this cohort yields heavily inflated projections unless either (a) the dataset is broadened with a stratified sample across Steam's long tail, or (b) the UI explicitly frames outputs as **"Top-Seller Cohort Benchmarks"** rather than general Steam launch expectations.

3. **Hardcoded Heuristic Modifiers in Simulator & Milestone Extraction**
   - `simulate_new_game()` applies ad-hoc linear multipliers (`quality_mult`, `update_mult`, `price_elasticity`) without empirical calibration.
   - `milestone_extractor.py` is thoughtfully guarded with disqualifiers and lore nouns, but relies on fixed English patterns and manually curated DLC names (`_DLC_MARKER_RE`). It should be backed by a regression corpus of real Steam news posts (both positive and tricky negative cases).

---

### 4. Collector Reliability, Rate Limiting & Observability (`src/steampulse/collectors/`)

1. **Silent Failure Swallowing & Zero Logging**
   - There are 7 broad `except Exception:` blocks (`steam_api.py:66,157,223,237,326,369`, `steamspy_api.py:70`) returning empty dicts/lists/`0` with no `logging` anywhere in `src/steampulse/`.
   - Network timeouts, HTTP `429 Too Many Requests`, or Steam markup changes silently corrupt estimates (e.g., `current_ccu=0`, missing tags, missed milestones).

2. **No Retry/Backoff & SteamSpy Rate-Limit Risk**
   - `pipeline.py:78-80,183` uses `asyncio.Semaphore(4)` with `await asyncio.sleep(0.12)` per SteamSpy call, allowing bursts well above SteamSpy's ~1 request/second guidance.
   - Neither `SteamAPIClient` nor `SteamSpyClient` retries transient `5xx`/`429`/timeout failures.

3. **Fragile Regex HTML Scraping (`steam_api.py:23-35, 102-162`)**
   - Parsing Steam search HTML via `results_html.split(...)` and regexes is brittle against minor DOM attribute reordering or whitespace changes.
   - `_CYRILLIC_RE` (`steam_api.py:289-294`) skips any announcement containing a Cyrillic character in the first 300 characters of `contents`, which can discard English announcements that include multilingual links or localized headers.

---

### 5. Frontend Architecture & Maintainability (`src/steampulse/dashboard/`)

1. **Monolithic UI Files**
   - `dashboard/components.py` is **1,807 lines** (~33% of the entire repository), bundling ~900 lines of raw CSS inside a Python string alongside SVG generators, HTML table builders, and Plotly themes.
   - `dashboard/app.py` is **869 lines** with almost all 5 pages inside a single `main()` function (~760 lines) and hardcoded spotlight AppIDs (`app.py:367-376`).

2. **Fragile Streamlit Internal CSS Overrides**
   - `inject_custom_css()` targets private Streamlit DOM internals (`[data-testid="stNumberInputStepDown"]`, `div[role="radiogroup"] > label > div:first-child`, `.block-container`) with `!important`. Since `pyproject.toml` has no upper bound on `streamlit>=1.39.0`, upgrades (e.g., `1.68.0` installed today) can silently break layout or widget contrast.

3. **Good Security Hygiene (with Room to Formalize)**
   - User/API strings rendered in `unsafe_allow_html=True` blocks consistently use `html.escape()` (good!). However, centralizing HTML generation behind a template engine (e.g., `Jinja2` with `autoescape=True`, already installed as a transitive dependency) eliminates the risk of future unescaped interpolations.

---

### 6. Packaging, Code Quality, Testing & DevOps

1. **Unpinned Dependencies & Missing Lockfile (`pyproject.toml`)**
   - All 11 runtime dependencies and 2 dev dependencies use open-ended `>=` constraints with no lockfile (`uv.lock`). Fresh installs pull major upgrades (e.g., `duckdb 2.0.1`, `polars 2.2.0`, `pandas 3.1.2`, `streamlit 1.68.0`), increasing breakage risk.

2. **Lint & Type Hygiene**
   - `ruff check src tests` currently reports **48 findings**:
     - `16` `C408` (unnecessary `dict()` calls)
     - `15` `RUF046` (unnecessary `int()` casts)
     - `7` `BLE001` (blind `except Exception`)
     - `4` `UP017` (`datetime.timezone.utc` vs `datetime.UTC`)
     - `3` `B008` (Typer `typer.Option` in defaults — standard for Typer, should be configured via `[tool.ruff]`)
     - `1` `UP035` (`typing.Callable` vs `collections.abc.Callable`)
     - `1` `PYI041` (`float | int` redundant union)
     - `1` `S110` (`try-except-pass`)
   - Neither `ruff` nor `mypy` is configured in `pyproject.toml` or included in `[project.optional-dependencies].dev`.

3. **Thin Test Suite & No CI/CD**
   - `tests/test_steampulse.py` contains 4 tests (202 LOC) — all pass, but zero tests cover HTTP collectors, retry/error paths, DuckDB schema/transactions/snapshots, CLI commands, ML calibration accuracy, or Streamlit page rendering.
   - No `.github/workflows/` CI pipeline exists.

---

## Part 2 — Software Engineering Plan

### Target Architecture

```mermaid
flowchart LR
    subgraph Ingestion ["Collectors (Async + Retry + Rate Limiter)"]
        S["SteamAPIClient<br/>(HTML Parser + Pydantic)"]
        SS["SteamSpyClient<br/>(Token-Bucket 1 req/s)"]
    end

    subgraph Storage ["DuckDB (Atomic Transactions + Migrations)"]
        DB[("games / game_tags /<br/>dev_announcements /<br/>ccu_snapshots /<br/>sales_estimates /<br/>collection_runs")]
    end

    subgraph Analytics ["Analytics & Validated ML"]
        NLP["Milestone Extractor<br/>(Regression-Tested NLP)"]
        EST["Hybrid Sales Estimator<br/>(Marginal Tiers + CV Residual ML)"]
        TRD["Trend, Synergy &<br/>Cohort Simulator"]
    end

    subgraph Interfaces ["Presentation (Modular)"]
        CLI["Typer CLI"]
        UI["Streamlit Multi-Page App<br/>(Cached Reads + Jinja2/CSS)"]
    end

    S --> DB
    SS --> DB
    DB --> NLP --> EST --> DB
    DB --> TRD
    DB --> CLI
    DB --> UI
    TRD --> CLI
    TRD --> UI
```

---

### Phase 0 — Critical Bugs & Data Safety (Week 1 | Priority: P0)

**Goal:** Eliminate silent bugs, protect user-tracked data, and fix financial math before adding features.

1. **Fix Concept Simulator Comparable Games Table**
   - Align `dashboard/app.py:855` to read `sim_res.get("top_comparable_games")` (and define a typed `SimulationResult` `TypedDict`/dataclass in `trend_analyzer.py` so key typos are caught statically).
2. **Replace Destructive `reset_catalog()` with Atomic Run-Based Upserts**
   - Add a `collection_runs` table (`run_id`, `started_at`, `completed_at`, `scope`, `games_count`, `status`) and columns `is_dlc BOOLEAN`, `last_seen_run_id VARCHAR`, `in_latest_top_sellers BOOLEAN` on `games`.
   - Wrap full catalog ingestion (`games`, `game_tags`, `dev_announcements`, `ccu_snapshots`, `sales_estimates`) in a single DuckDB transaction (`BEGIN` / `COMMIT` / `ROLLBACK`).
   - Preserve custom-tracked apps (`data_source = 'on_demand_lookup'`) across Top Sellers syncs; clear only stale `top_seller_rank` values rather than deleting rows.
3. **Eliminate Hardcoded Years (`2025` / `2026`)**
   - Introduce a helper `current_year(reference_date: date | None = None) -> int` in `config.py` and pass it into `compute_revenues()`, `analyze_tag_trends()` (`recent_window_years=2`), `simulate_new_game()`, and `SteamAPIClient`.
4. **Fix Marginal Valve Revenue Cut & Inspector Bar**
   - Replace flat tier cuts in `HybridSalesEstimator.compute_revenues()` with true progressive brackets:
     - `0`–`10M`: 30% cut
     - `10M`–`50M`: 25% cut
     - `>50M`: 20% cut
   - Compute dynamic percentage widths in `render_single_game_hero_card()` from `net / gross`, `platform_cut / gross`, and `deductions / gross` (and hide the revenue bar for Free-to-Play titles).

**Acceptance Criteria:**
- Concept Simulator renders the *"Closest Comparable Steam Releases"* table cleanly.
- Custom AppIDs remain in DuckDB after running `steampulse collect`.
- Unit tests verify continuous (non-jumping) net revenue across the \$10M and \$50M Valve tier boundaries.

---

### Phase 1 — Collector Resilience & Observability (Week 2 | Priority: P1)

**Goal:** Make live Steam/SteamSpy ingestion fault-tolerant, rate-limit compliant, and observable.

1. **Structured Logging & Per-Run Health Summary**
   - Add standard `logging.getLogger(__name__)` across all modules and a `--verbose` flag on CLI commands.
   - Track and report per-run failure counts (e.g., failed CCU fetches, SteamSpy misses, HTTP 429 retries) in the `CollectionPipeline` summary dictionary.
2. **HTTP Retries, Timeouts & Token-Bucket Rate Limiting**
   - Add retry with exponential backoff + jitter for `httpx.TimeoutException`, `httpx.NetworkError`, and HTTP `429`/`5xx` responses (respecting `Retry-After`).
   - Enforce a true token-bucket rate limiter (~1 req/sec) for `SteamSpyClient` instead of a 4-way concurrent burst with `0.12s` sleep.
3. **Structured HTML Parsing & Response Validation**
   - Replace raw regex HTML splitting in `SteamAPIClient.fetch_top_sellers()` with `selectolax` (or `beautifulsoup4`) DOM selectors.
   - Validate parsed game/announcement records using lightweight `pydantic` models or dataclasses with explicit schema defaults.
4. **Refine News Language Filtering**
   - Replace whole-prefix `_CYRILLIC_RE` dropping with a Cyrillic-ratio threshold (e.g., drop only when Cyrillic characters exceed 25% of title/lead text) so English announcements with localized footnotes are preserved.

**Acceptance Criteria:**
- Simulated HTTP 429/500 responses retry automatically and log structured warnings without corrupting DB state.
- Zero blind `except Exception:` blocks remain in `src/steampulse/`.

---

### Phase 2 — Data Science, ML Calibration & Analytics Depth (Week 3–4 | Priority: P1)

**Goal:** Make sales estimates statistically defensible, eliminate target circularity, and unlock historical trend features.

1. **Statistically Valid Hybrid Calibration**
   - Replace in-sample RF-on-heuristic training with **residual multiplier calibration**:
     - Train a regularized model (e.g., Ridge / HuberRegressor / shallow GradientBoosting on log-residuals `log(confirmed_milestone / heuristic_p50)`) *exclusively* on verified ground-truth milestone titles (`copies_sold` / `players_reached`).
     - Evaluate with Leave-One-Out or K-Fold cross-validation; log `RMSLE` and `MAPE` metrics; fall back gracefully to pure Dynamic Boxleiter when verified anchor count is below threshold (`< 10`).
   - Expand `BENCHMARK_MILESTONE_APP_IDS` into a curated, versioned JSON/YAML ground-truth benchmark dataset (e.g., 30–50 verified titles across Indie, AA, AAA, and F2P tiers) with source dates so calibration isn't dominated by 8 mega-hits.
2. **Mitigate Survivorship Bias in the Concept Simulator**
   - Add an optional `steampulse collect --sample-broad <N>` mode (sampling Steam's "New & Trending" / SteamSpy paginated catalog) OR explicitly label the current simulator scope as **"Top-Seller Cohort Benchmark"** and display the cohort selection disclaimer and sample size prominently.
3. **Activate Historical Telemetry & Yearly Trends**
   - Build a DuckDB query and Dashboard chart for `ccu_snapshots` (CCU velocity / 7-day & 30-day momentum once multiple syncs exist).
   - Wire `MarketTrendAnalyzer.analyze_yearly_trends()` into Page 4 (*Subgenre & Synergy Radar*) so users can inspect rising vs. declining subgenres by release year.
4. **Streamlit Caching & DB Read Safety**
   - Cache `load_data()` and heavy Polars aggregations with `@st.cache_data(ttl=300)` and clear cache automatically after `Sync Steam Telemetry` or `Fetch & Calibrate AppID`.

**Acceptance Criteria:**
- Estimator reports cross-validated MAPE/RMSLE on verified milestones via `steampulse analyze` and the Verified Milestones page.
- UI interactions (filters/sliders/page switches) do not re-query DuckDB on every click.

---

### Phase 3 — Modularization & UI Maintainability (Week 5 | Priority: P2)

**Goal:** Break down monolithic UI modules into maintainable, testable components.

1. **Decompose `dashboard/components.py` (1,807 LOC → 4 focused modules)**
   - `dashboard/assets/theme.css` — externalized stylesheet loaded once.
   - `dashboard/components/cards.py` — KPI sparklines, Bento donut rings, dark cohort card, single-game hero card.
   - `dashboard/components/tables.py` — SaaS games leaderboard, milestone feed, spotlight grid (using `Jinja2` autoescaped templates).
   - `dashboard/components/charts.py` — `apply_executive_plotly_theme()` and reusable Plotly builders.
2. **Decompose `dashboard/app.py` (869 LOC → Multi-Page Structure)**
   - Extract each page into `dashboard/pages/{overview,milestones,catalog,radar,simulator}.py` with a thin shell in `app.py` (using Streamlit's native `st.navigation` where appropriate to reduce brittle radio-button CSS hacks).
   - Replace hardcoded `spotlight_targets` (`app.py:367-376`) with dynamic selection (top N distinct games by confirmed milestone or configurable list in `config.py`).
3. **Clean Up CLI Git Helper (`cli.py:289-330`)**
   - Either remove `commit-and-push` from the domain CLI (keeping git workflows outside the analytics tool) or replace it with a clean, transparent helper that respects git staging without altering commit timestamps.

**Acceptance Criteria:**
- No single Python module exceeds ~400 LOC.
- CSS lives in `.css` files and HTML templates use autoescaping.

---

### Phase 4 — Testing, Dependency Pinning & CI/CD (Week 6 | Priority: P1–P2)

**Goal:** Establish automated quality gates so regressions are caught before merge.

1. **Dependency Management & Tooling Config (`pyproject.toml`)**
   - Add `ruff`, `mypy`, `pytest-cov`, and `respx` to `[project.optional-dependencies].dev`.
   - Add upper major-version bounds (e.g., `duckdb>=1.1,<3`, `polars>=1.9,<3`, `streamlit>=1.39,<2`) and commit a `uv.lock` file for reproducible environments.
   - Configure `[tool.ruff]` (including `B008` ignore for `cli.py` Typer options) and `[tool.mypy]`, and fix all 48 existing `ruff` warnings.
2. **Comprehensive Test Suite (`tests/`)**
   - `tests/test_milestone_extractor.py`: Expand with a 25+ case corpus of real positive & false-positive Steam announcements (wishlists, giveaways, DLCs, word numbers, multilingual posts).
   - `tests/test_sales_estimator.py`: Verify marginal revenue brackets, DLC multiplier, F2P handling, fallback when `< 10` anchors, and CV calibration metrics.
   - `tests/test_collectors.py`: Mock Steam Store HTML, Review Histogram, CCU, ISteamNews, and SteamSpy via `respx` (including HTTP 429 retry and malformed payload cases).
   - `tests/test_db.py`: Verify atomic transactions, rollback safety, custom AppID preservation across syncs, and `ccu_snapshots` queries.
   - `tests/test_cli_and_dashboard.py`: Test Typer commands via `CliRunner` and dashboard rendering via `streamlit.testing.v1.AppTest`.
3. **GitHub Actions CI (`.github/workflows/ci.yml`)**
   - Run on every push to `main` and every pull request:
     1. `ruff check src tests`
     2. `mypy src`
     3. `pytest --cov=steampulse --cov-report=term-missing` (target ≥ 80% coverage across `storage`, `collectors`, and `analytics`).

**Acceptance Criteria:**
- CI badge green on `main` with `ruff`, `mypy`, and `pytest` enforced on all PRs.
- Test coverage reaches ≥ 80% on core non-UI modules.

---

## Suggested Execution Order

| Sprint | Focus | Highest-Leverage Deliverable |
| :--- | :--- | :--- |
| **Sprint 1** | Phase 0 + Phase 4 CI skeleton | Fix simulator bug, atomic DuckDB sync, marginal Valve tiers, dynamic years, and GitHub Actions CI + `ruff` cleanup. |
| **Sprint 2** | Phase 1 | Resilient collectors with retries, SteamSpy rate limiter, HTML parser, and structured logging + `respx` tests. |
| **Sprint 3** | Phase 2 | Cross-validated residual ML calibration, expanded ground-truth anchors, survivorship-bias disclosure, and cached Streamlit reads + historical charts. |
| **Sprint 4** | Phase 3 | Modularize `dashboard/components.py` & `app.py`, externalize CSS/templates, and add `AppTest` UI smoke tests. |
