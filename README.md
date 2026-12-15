# 🎮 SteamPulse — Steam Game Market Intelligence & Hybrid Sales Estimation Engine

**SteamPulse** is an end-to-end **Data Engineering, Machine Learning, and Market Intelligence** system built in Python (`Asyncio`, `DuckDB`, `Polars`, `Scikit-Learn`, `Typer`, `Streamlit`, and `Plotly`).

It collects live data from Steam's **Top Sellers** and official APIs (`Storefront`, `AppReviews`, `ISteamUserStats`, `ISteamNews`, and `SteamSpy`) to estimate game sales and net developer revenue while evaluating genre/subgenre trends, market saturation quadrants (*Blue Ocean Finder*), and mechanic tag synergies.

---

## ✨ Key Features

1. **Asynchronous Multi-Source Steam Collector (`steampulse.collectors`)**
   - Directly queries Steam's live **Top Sellers** search endpoint (`category1=998&filter=topsellers`) and maps official tag IDs (`populartags/english`).
   - Enriches every title concurrently with:
     - **Global All-Language Review Totals** (`store.steampowered.com/appreviewhistogram`)
     - **Live Concurrent Players (CCU)** (`ISteamUserStats/GetNumberOfCurrentPlayers`)
     - **Official Developer Announcements & Patch Notes** (`ISteamNews/GetNewsForApp`)
     - **Community Tag Weights & Playtime Telemetry** (`SteamSpy API`)
2. **NLP Milestone Extractor & Dev Activity Scorer (`milestone_extractor.py`)**
   - Scans official developer announcements for confirmed sales and player count milestones (e.g., *"1 million copies sold"*, *"reached 500k players"*) to establish ground-truth calibration anchors.
   - Classifies announcements into `milestone`, `major_update`, `patch`, `sale_event`, and `general` to compute a **Developer Activity Score (0–100)**.
3. **Hybrid Sales & Net Revenue Estimator (`sales_estimator.py`)**
   - Combines a **Dynamic Calibrated Boxleiter Model** (adjusting review-to-owner multipliers by release year, live CCU/review intensity, median playtime retention, price tier, and dev update cadence) with **K-Fold Cross-Validated Log-Residual Ridge Calibration** trained exclusively on verified sales milestones (reporting out-of-fold MAE, MAPE, and RMSLE, with graceful Dynamic Boxleiter fallback when `< 10` anchors are present).
   - Outputs $P_{10}, P_{50}, P_{90}$ owner intervals along with **Gross Revenue** and **Net Developer Revenue (USD)** (accounting for regional PPP pricing, average discount realization, VAT/refunds, and Valve's marginal tiered platform cut).
4. **Genre Saturation & Tag Synergy Analyzer (`trend_analyzer.py`)**
   - **Blue Ocean Opportunity Score (0–100)** & **Strategic Quadrants**: Classifies genres and tags into `Blue Ocean (High Opportunity)`, `Consolidated Blockbuster`, `Niche & Loyal`, or `Red Ocean (Crowded)`.
   - **Mechanic Synergy Matrix**: Computes the statistical **Synergy Lift** ($\text{Lift}(A, B) = \frac{\text{Median}(A \cap B)}{\max(\text{Median}(A), \text{Median}(B))}$) across tag pairs to uncover high-performing mechanic combinations.
   - **Market Potential Simulator**: Predicts sales percentiles ($P_{25}, P_{50}, P_{75}, P_{90}$) and net revenue for hypothetical new games based on chosen tags, launch price, target review score, and update frequency.

---

## 🏗️ Project Structure

```text
.
├── pyproject.toml
├── README.md
├── .github/
│   └── workflows/
│       ├── ci.yml                     # Ruff lint + pytest coverage checks
│       └── pages.yml                  # Automated GitHub Pages build & deploy
├── docs/
│   └── ENGINEERING_REVIEW_AND_PLAN.md # Technical audit & phased engineering roadmap
├── data/
│   └── steampulse.duckdb              # Local analytical DuckDB database
├── src/
│   └── steampulse/
│       ├── py.typed                   # PEP 561 typing marker
│       ├── config.py                  # Endpoints, paths, price tiers & economic constants
│       ├── data/
│       │   └── benchmark_milestones.json # Curated multi-tier ground-truth milestone anchors
│       ├── storage/
│       │   └── db.py                  # Atomic DuckDB + Polars persistence layer
│       ├── collectors/
│       │   ├── http_utils.py          # Async retry/backoff + rate limiter
│       │   ├── steam_api.py           # Async client for Steam Store, Review Histograms, CCU & News
│       │   ├── steamspy_api.py        # Rate-limited async client for SteamSpy tags & playtime
│       │   └── pipeline.py            # Concurrent collection, enrichment & health observability
│       ├── analytics/
│       │   ├── milestone_extractor.py # NLP/Regex sales milestone & update classifier
│       │   ├── sales_estimator.py     # Hybrid Boxleiter + CV residual calibration estimator
│       │   └── trend_analyzer.py      # Blue Ocean quadrants, tag synergies & simulator
│       ├── cli.py                     # Typer + Rich command-line interface
│       └── dashboard/
│           ├── app.py                 # Thin 5-view Executive SaaS Bento st.navigation shell
│           ├── state.py               # Cached DuckDB loaders & shared DashboardContext
│           ├── assets/
│           │   ├── theme.css          # Externalized Executive SaaS Bento component styles
│           │   ├── logo.svg           # Sidebar brand wordmark for native st.logo
│           │   └── logo_icon.svg      # Collapsed sidebar brand icon for native st.logo
│           ├── templates/             # Autoescaped Jinja2 HTML component templates
│           ├── components/            # Modular cards, tables, and Plotly chart builders
│           ├── views/                 # Per-view modules (overview, milestones, catalog, radar, simulator)
│           └── static_exporter.py     # Standalone static HTML/JS dashboard exporter for GitHub Pages
├── .streamlit/
│   └── config.toml                    # Light executive SaaS theme configuration
└── tests/
    ├── test_steampulse.py             # Core analytics, milestone & DB tests
    ├── test_phase0_improvements.py    # Phase 0 correctness, marginal tiers & atomic sync tests
    ├── test_sales_estimator.py        # Residual CV calibration, zero-leakage & benchmark tests
    ├── test_simulator_bias.py         # Broad Steam sampling & survivorship-bias control tests
    ├── test_historical_telemetry.py   # CCU velocity queries & yearly subgenre momentum tests
    ├── test_dashboard_components.py   # External CSS, Jinja2 autoescaping, cards, tables & charts tests
    ├── test_dashboard_pages.py        # Modular dashboard pages, dynamic spotlight & AppTest navigation tests
    ├── test_dashboard_apptest.py      # End-to-end Streamlit AppTest smoke & interactive tests across all 5 views
    ├── test_static_exporter.py        # Static GitHub Pages bundle & JS parity tests
    ├── test_collectors.py             # Mocked HTTP retry, HTML parser, rate-limiter & pipeline tests
    ├── test_cli.py                    # Typer CLI smoke & functional tests
    └── test_packaging_and_typing.py   # Dependency bounds, PEP 561, [tool.mypy] & CI gate tests
```

---

## 🚀 Quickstart

### 1. Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Collect the Top 100 Steam Top Sellers (with Optional Broad Long-Tail Sample)

```bash
steampulse collect --limit 100 --sample-broad 50
```

### 3. Run Market Intelligence & Trend Analysis in the Terminal

```bash
steampulse analyze --top 20
```

### 4. Simulate a New Game Concept via CLI

```bash
steampulse simulate --tags "Action,RPG,Co-op" --price 24.99 --score 88 --updates 6 --cohort auto
```

### 5. Launch the Interactive Web Dashboard

```bash
steampulse dashboard
```

### 6. Export Static Dashboard / GitHub Pages

```bash
steampulse export-site --out _site
```

GitHub Pages deployment is automated via [`.github/workflows/pages.yml`](.github/workflows/pages.yml) (runs on `main` updates, daily at `09:00 UTC`, or manually via **Actions → Deploy GitHub Pages**). To publish, make the repository public (or use GitHub Pro) and set **Settings → Pages → Build and deployment → Source** to **GitHub Actions**.

---

## 🛠️ Engineering Review & Software Engineering Roadmap

> Full technical audit, architecture diagram, and sprint plan: [**`docs/ENGINEERING_REVIEW_AND_PLAN.md`**](docs/ENGINEERING_REVIEW_AND_PLAN.md)

### Current Engineering Status (`v0.10.0`)

- **Completed in `v0.1.0` – `v0.10.0`:**
  - Fixed Concept Simulator comparable-games key mismatch, replaced destructive `reset_catalog()` with atomic `sync_catalog_snapshot()` + `collection_runs`, removed hardcoded calendar years, implemented continuous marginal Valve revenue tiers, and persisted `is_dlc` in DuckDB.
  - Added resilient HTTP retry/backoff (`429 Retry-After`, `5xx`, timeouts), smooth `AsyncRateLimiter` (~1 req/sec) for SteamSpy, structured stdlib `HTMLParser` for Top Sellers markup, proportional Cyrillic filtering, and per-run collector health telemetry.
  - Eliminated ML target circularity & leakage by replacing in-sample `RandomForestRegressor` with K-fold cross-validated `Ridge` log-residual calibration trained strictly on verified milestone anchors (backed by a curated 38-title multi-tier benchmark dataset, Dynamic Boxleiter `< 10` anchor fallback, and persisted OOF `MAE`/`MAPE`/`RMSLE` diagnostics across CLI and dashboards).
  - Added stratified broad Steam catalog sampling (`steampulse collect --sample-broad <N>` across *New & Trending* and deeper releases) plus explicit cohort scope controls (`--cohort`) and survivorship-bias disclosures in `simulate_new_game()`, CLI, Streamlit, and the static dashboard.
  - Surfaced historical `ccu_snapshots` telemetry (DuckDB 7-day / 30-day velocity & daily momentum queries, Overview trajectory chart, and Inspector per-game curves) and `analyze_yearly_trends()` rising/declining subgenre cohort analytics across CLI, Streamlit, and the static GitHub Pages dashboard.
  - Decomposed monolithic `dashboard/components.py` into externalized `dashboard/assets/theme.css`, autoescaped Jinja2 HTML templates (`dashboard/templates/`), and focused `dashboard/components/{cards,tables,charts}.py` modules with reusable Plotly chart builders.
  - Decomposed monolithic `dashboard/app.py` into a thin shell (`app.py` + `state.py`) and per-view modules (`dashboard/views/{overview,milestones,catalog,radar,simulator}.py`) with dynamic verified-milestone spotlight selection replacing hardcoded AppIDs.
  - Replaced fragile Streamlit internal DOM CSS hacks (sidebar `st.radio` overrides, `.block-container`/`[data-testid=...]` selectors, custom sidebar input/button overrides) with native `st.navigation`, `st.logo`, `[theme.sidebar]` + `client.toolbarMode = "minimal"`, `st.container(border=True)`, `st.metric(..., border=True)` KPI strips, and full `st.dataframe` `column_config` formatting while preserving the Executive SaaS Bento palette (`#F4F7FB`, `#141619`, `#D9F938`).
  - Unified launch price tiers (`<$15`, `$15–29`, `$30–49`, `$50+`, `F2P`), overview `min_games`, and VAT/refund calculations across analytics, Streamlit, and the static GitHub Pages dashboard.
  - Configured `ruff` (0 lint findings), GitHub Actions CI (`main` + `development`), automated GitHub Pages deployment, and expanded `pytest` coverage across collectors, CLI, storage, analytics, historical telemetry, dashboard components/views, Streamlit `AppTest` smoke & interactive suites (`tests/test_dashboard_apptest.py`), and static export (fixing the Catalog Inspector multiplier readout to display persisted `effective_multiplier`).
  - Pinned compatible upper/lower dependency version ranges in `pyproject.toml`, added `mypy` to dev & CI (`.github/workflows/ci.yml`), configured strict `[tool.mypy]` with PEP 561 `py.typed`, resolved all static type errors across `src/steampulse/`, and added `tests/test_packaging_and_typing.py`.
- **Open Priorities (Next Sprints):**
  - **Reproducible Lockfile:** Generate and commit universal `uv.lock` via `uv lock` (requires online PyPI index access).

### Phased Engineering Plan

- [x] **Phase 0 — Critical Bugs & Data Safety (P0):** Fix simulator key mismatch, replace `reset_catalog()` with atomic run-based upserts, remove hardcoded years, implement marginal Valve tiers, and persist `is_dlc`.
- [x] **Phase 1 — Collector Resilience & Observability (P1):** Add structured logging & per-run health metrics, HTTP retries/backoff + SteamSpy async rate limiter, structured HTML parser, and proportional Cyrillic filtering.
- [x] **Phase 2 — ML Calibration & Analytics Depth (P1):** Switch to cross-validated residual calibration on verified milestones, address simulator survivorship bias, cache Streamlit DuckDB reads, and surface `ccu_snapshots` & `analyze_yearly_trends()`.
- [x] **Phase 3 — UI Modularization (P2):** ~~Split `components.py` into external CSS + focused component modules (`cards`, `tables`, `charts`)~~ *(done in v0.6.0)*, ~~split `app.py` into per-view modules~~ *(done in v0.7.0)*, ~~replace fragile internal DOM CSS hacks with native `st.navigation`, `[theme.sidebar]`, `st.metric`, and `st.dataframe` `column_config`~~ *(done in v0.8.0)*, and ~~clean up `commit-and-push`~~ *(removed)*.
- [ ] **Phase 4 — Testing, Lockfile & CI/CD (P1–P2):** Generate universal `uv.lock` lockfile, ~~pin compatible dependency bounds & configure `[tool.mypy]` + `mypy src` in CI~~ *(done in v0.10.0)*, ~~configure `ruff` & add `.github/workflows/ci.yml`~~ *(done)*, ~~add mocked HTTP collector & CLI `CliRunner` tests~~ *(done)*, and ~~add Streamlit `AppTest` smoke tests~~ *(done in v0.9.0)*.

