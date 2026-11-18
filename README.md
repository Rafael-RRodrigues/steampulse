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
