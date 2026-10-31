"""Global configuration, file paths, API endpoints, and economic modeling parameters."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_DB_PATH = DATA_DIR / "steampulse.duckdb"

# Public Valve (Steam) and SteamSpy endpoints
STEAM_SEARCH_RESULTS_URL = "https://store.steampowered.com/search/results/"
STEAM_POPULAR_TAGS_URL = "https://store.steampowered.com/tagdata/populartags/english"
STEAM_STORE_APPDETAILS_URL = "https://store.steampowered.com/api/appdetails"
STEAM_APPREVIEWS_URL = "https://store.steampowered.com/appreviews/{app_id}"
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
# Older games had lower review participation rates; newer releases see more reviews per buyer.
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
