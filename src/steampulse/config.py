"""Global configuration, file paths, API endpoints, and economic modeling parameters."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_DB_PATH = DATA_DIR / "steampulse.duckdb"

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
STEAM_PLATFORM_CUT = 0.30            # Standard Valve platform commission (30%)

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

# Benchmark flagship titles & expansions guaranteed to be included for milestone calibration
BENCHMARK_MILESTONE_APP_IDS: list[int] = [
    1245620,  # ELDEN RING (30M / 25M / 20M Tarnished + 5M Realm of Shadow)
    2622380,  # ELDEN RING NIGHTREIGN (3.5M / 2M Nightfarers + 2M Forsaken Hollows)
    2778580,  # ELDEN RING Shadow of the Erdtree (5M copies sold expansion)
    1623730,  # Palworld (40M players)
    1203620,  # Enshrouded (4M Flameborn / 3M players)
    1771300,  # Kingdom Come: Deliverance II (6M / 4M copies)
    2379780,  # Balatro (2M / 1M / 250k units sold)
    2358720,  # Black Myth: Wukong
]
