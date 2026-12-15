"""Global configuration, file paths, API endpoints, and economic modeling parameters."""

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_DB_PATH = DATA_DIR / "steampulse.duckdb"
BENCHMARK_MILESTONES_PATH = PACKAGE_ROOT / "data" / "benchmark_milestones.json"


def current_year(reference_date: date | None = None) -> int:
    """Return the active calendar year (injectable for deterministic tests)."""
    if reference_date is not None:
        return reference_date.year
    return datetime.now(UTC).year


def load_benchmark_milestones(path: Path | None = None) -> list[dict[str, Any]]:
    """Load the curated, versioned ground-truth milestone benchmark dataset."""
    target = path or BENCHMARK_MILESTONES_PATH
    payload = json.loads(target.read_text(encoding="utf-8"))
    raw_items = payload.get("benchmarks", [])
    return [dict(item) for item in raw_items if "app_id" in item]


# Public Valve (Steam) and SteamSpy endpoints
STEAM_SEARCH_RESULTS_URL = "https://store.steampowered.com/search/results/"
STEAM_POPULAR_TAGS_URL = "https://store.steampowered.com/tagdata/populartags/english"
STEAM_STORE_APPDETAILS_URL = "https://store.steampowered.com/api/appdetails"
STEAM_REVIEW_HISTOGRAM_URL = "https://store.steampowered.com/appreviewhistogram/{app_id}"
STEAM_CURRENT_PLAYERS_URL = (
    "https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/"
)
STEAM_NEWS_URL = "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/"
STEAMSPY_API_URL = "https://steamspy.com/api.php"

# Economic & revenue realization parameters on Steam
REGIONAL_PRICING_FACTOR = 0.72       # Average regional purchasing-power-parity adjustment
AVERAGE_DISCOUNT_REALIZATION = 0.78  # Average realized fraction of list price across sales
REFUND_AND_VAT_FACTOR = 0.84         # Deduction factor for VAT/sales tax and refunds (~8-10%)
STEAM_PLATFORM_CUT = 0.30            # Standard Valve platform commission (30% up to $10M)
STEAM_TIER2_THRESHOLD_USD = 10_000_000.0
STEAM_TIER2_CUT = 0.25               # Valve commission between $10M and $50M
STEAM_TIER3_THRESHOLD_USD = 50_000_000.0
STEAM_TIER3_CUT = 0.20               # Valve commission above $50M

# Shared launch price tier boundaries (USD) used across analytics and dashboards
PRICE_TIER_INDIE_MAX = 15.0          # Budget / Indie (< $15)
PRICE_TIER_MID_MAX = 30.0            # Mid-Tier ($15 - $29.99)
PRICE_TIER_AA_MAX = 50.0             # AA ($30 - $49.99); AAA is $50+

# Baseline Boxleiter multipliers by release year (Estimated Owners per Review)
BOXLEITER_YEAR_MULTIPLIERS: dict[int, float] = {
    2015: 55.0,
    2016: 50.0,
    2017: 45.0,
    2018: 40.0,
    2019: 36.0,
    2020: 33.0,
    2021: 31.0,
    2022: 30.0,
    2023: 29.0,
    2024: 28.0,
    2025: 27.5,
    2026: 27.0,
}

# Curated multi-tier ground-truth benchmark titles guaranteed to be included for milestone calibration
BENCHMARK_MILESTONES: list[dict[str, Any]] = load_benchmark_milestones()
BENCHMARK_MILESTONE_BY_APP_ID: dict[int, dict[str, Any]] = {
    int(item["app_id"]): item for item in BENCHMARK_MILESTONES
}
BENCHMARK_MILESTONE_APP_IDS: list[int] = [int(item["app_id"]) for item in BENCHMARK_MILESTONES]
