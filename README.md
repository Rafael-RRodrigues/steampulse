# 🎮 SteamPulse — Steam Game Market Intelligence & Hybrid Sales Estimation Engine

**SteamPulse** is an end-to-end **Data Engineering, Machine Learning, and Market Intelligence** system built in Python (`Asyncio`, `DuckDB`, `Polars`, `Scikit-Learn`, `Typer`, `Streamlit`, and `Plotly`).

It collects live data from Steam's **Top Sellers** and official APIs (`Storefront`, `AppReviews`, `ISteamUserStats`, `ISteamNews`, and `SteamSpy`) to estimate game sales and net developer revenue while evaluating genre/subgenre trends, market saturation quadrants (*Blue Ocean Finder*), and mechanic tag synergies.

---

## ✨ Key Features

1. **Asynchronous Multi-Source Steam Collector (`steampulse.collectors`)**
   - Directly queries Steam's live **Top Sellers** search endpoint (`category1=998&filter=topsellers`) and maps official tag IDs (`populartags/english`).
   - Enriches every title concurrently with:
     - **Global All-Language Review Totals** (`store.steampowered.com/appreviews`)
     - **Live Concurrent Players (CCU)** (`ISteamUserStats/GetNumberOfCurrentPlayers`)
     - **Official Developer Announcements & Patch Notes** (`ISteamNews/GetNewsForApp`)
     - **Community Tag Weights & Playtime Telemetry** (`SteamSpy API`)
2. **NLP Milestone Extractor & Dev Activity Scorer (`milestone_extractor.py`)**
   - Scans official developer announcements for confirmed sales and player count milestones (e.g., *"1 million copies sold"*, *"reached 500k players"*) to establish ground-truth calibration anchors.
   - Classifies announcements into `milestone`, `major_update`, `patch`, `sale_event`, and `general` to compute a **Developer Activity Score (0–100)**.
3. **Hybrid Sales & Net Revenue Estimator (`sales_estimator.py`)**
   - Combines a **Dynamic Calibrated Boxleiter Model** (adjusting review-to-owner multipliers by release year, live CCU/review intensity, median playtime retention, price tier, and dev update cadence) with a **Supervised Log-Scale `RandomForestRegressor`** anchored on confirmed sales milestones.
   - Outputs $P_{10}, P_{50}, P_{90}$ owner intervals along with **Gross Revenue** and **Net Developer Revenue (USD)** (accounting for regional PPP pricing, average discount realization, VAT/refunds, and Valve's tiered platform cut).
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
├── data/
│   └── steampulse.duckdb          # Local analytical DuckDB database
├── src/
│   └── steampulse/
│       ├── config.py              # Endpoints, paths, and economic constants
│       ├── storage/
│       │   └── db.py              # DuckDB + Polars persistence layer
│       ├── collectors/
│       │   ├── steam_api.py       # Async client for Steam Store, Reviews, CCU & News
│       │   ├── steamspy_api.py    # Async client for SteamSpy tags & playtime
│       │   └── pipeline.py        # Concurrent collection & enrichment orchestrator
│       ├── analytics/
│       │   ├── milestone_extractor.py # NLP/Regex sales milestone & update classifier
│       │   ├── sales_estimator.py     # Hybrid Boxleiter + ML sales/revenue estimator
│       │   └── trend_analyzer.py      # Blue Ocean quadrants, tag synergies & simulator
│       ├── cli.py                 # Typer + Rich command-line interface
│       └── dashboard/
│           ├── app.py             # 5-page Executive SaaS Bento Streamlit dashboard
│           └── components.py      # SVG sparklines, donut rings, cohort cards & Steam capsule tables
├── .streamlit/
│   └── config.toml                # Light executive SaaS theme configuration
└── tests/
    └── test_steampulse.py         # Automated pytest suite
```

---

## 🚀 Quickstart

### 1. Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Collect the Top 100 Steam Top Sellers

```bash
steampulse collect --limit 100
```

### 3. Run Market Intelligence & Trend Analysis in the Terminal

```bash
steampulse analyze --top 20
```

### 4. Simulate a New Game Concept via CLI

```bash
steampulse simulate --tags "Action,RPG,Co-op" --price 24.99 --score 88 --updates 6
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

### Key Findings (Codebase Audit)

- **Silent UI Bug:** Concept Simulator reads `sim_res.get("top_comparables")` (`dashboard/app.py:855`) instead of `"top_comparable_games"` (`trend_analyzer.py:537`), hiding the comparable releases table.
- **Data Safety & Concurrency:** `CollectionPipeline.collect_top_sellers()` wipes all tables via `reset_catalog()` across non-atomic DuckDB connections, erasing custom-tracked AppIDs; Streamlit reads are uncached on every interaction.
- **Financial & Calendar Accuracy:** Hardcoded `2025`/`2026` dates across modules; Valve platform cut uses flat thresholds instead of marginal tiers (30% ≤ \$10M, 25% \$10M–\$50M, 20% > \$50M); DLC detection uses title substrings instead of persisted store `is_dlc`.
- **ML & Statistical Rigor:** `HybridSalesEstimator` fits `RandomForestRegressor` in-sample on heuristic targets (target circularity) with no cross-validation; Concept Simulator inherits top-seller survivorship bias.
- **Collector Resilience:** Zero structured logging, no HTTP retry/backoff for `429`/`5xx`, 7 blind `except Exception` swallows, SteamSpy burst rate above 1 req/s, and regex HTML parsing.
- **Maintainability & QA:** Monolithic UI modules (`components.py` at 1,807 LOC, `app.py` at 869 LOC), 48 `ruff` findings, unpinned dependencies, 4 tests covering ~5.3k LOC, and no GitHub Actions CI.

### Phased Engineering Plan

- [x] **Phase 0 — Critical Bugs & Data Safety (P0):** Fix simulator key mismatch, replace `reset_catalog()` with atomic run-based upserts, remove hardcoded years, implement marginal Valve tiers, and persist `is_dlc`.
- [ ] **Phase 1 — Collector Resilience & Observability (P1):** Add structured logging, HTTP retries/backoff + SteamSpy token-bucket rate limiter, real HTML parser (`selectolax`/`bs4`), and Pydantic response validation.
- [ ] **Phase 2 — ML Calibration & Analytics Depth (P1):** Switch to cross-validated residual calibration on verified milestones, address simulator survivorship bias, ~~cache Streamlit DuckDB reads~~ *(done)*, and surface `ccu_snapshots` & `analyze_yearly_trends()`.
- [ ] **Phase 3 — UI Modularization (P2):** Split `components.py` into external CSS + focused component modules (`cards`, `tables`, `charts`) and split `app.py` into per-page modules; ~~clean up `commit-and-push`~~ *(removed)*.
- [ ] **Phase 4 — Testing, Lockfile & CI/CD (P1–P2):** Pin dependency bounds + `uv.lock`, ~~configure `ruff` (48 findings fixed) & add `.github/workflows/ci.yml`~~ *(done)*, add `mypy`, and expand `pytest` with `respx`/`CliRunner`/`AppTest`.

