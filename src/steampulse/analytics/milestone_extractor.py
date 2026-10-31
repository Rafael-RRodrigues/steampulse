"""High-precision NLP/Regex extractor for official game sales & player milestone announcements."""

from __future__ import annotations

import re
from typing import Any

# Convert English number words used in celebratory posts (e.g., "two million Nightfarers", "THREE MILLION PLAYERS")
_WORD_NUMBERS: dict[str, float] = {
    "one": 1.0,
    "two": 2.0,
    "three": 3.0,
    "four": 4.0,
    "five": 5.0,
    "six": 6.0,
    "seven": 7.0,
    "eight": 8.0,
    "nine": 9.0,
    "ten": 10.0,
    "eleven": 11.0,
    "twelve": 12.0,
    "fifteen": 15.0,
    "twenty": 20.0,
    "twenty-five": 25.0,
    "thirty": 30.0,
    "forty": 40.0,
    "fifty": 50.0,
}

# Negative context patterns in titles that disqualify a post from being a sales milestone
_DISQUALIFY_TITLE_RE = re.compile(
    r"\b(patch notes|hotfix|wishlist|wishlists|prize pool|tournament|giveaway|"
    r"tsunami|evacuation|soundtrack|vinyl|mousepad|figurine|replica|contest|"
    r"competition|sweepstakes|twitch drops|preload|pre-load|system requirements|"
    r"tides of terraria|journey:\s*from|dungeons no dragons|for as little as)\b",
    re.IGNORECASE,
)

_DISQUALIFY_SNIPPET_RE = re.compile(
    r"\b(wishlists?|wishlisted|people have been ordered|evacuation|downloaded\s+[\d.,]+\s*million\s+times|"
    r"mod\s+has\s+been\s+downloaded|damage|gold|coins|xp|points|score|"
    r"prize|dollars|\$\d|terraria\s+has\s+sold)\b",
    re.IGNORECASE,
)

# Positive celebratory / gratitude context cues required when matching lore player nouns
_CELEBRATION_CONTEXT_RE = re.compile(
    r"\b(thank\s+you|thankful|thanks|gratitude|heartfelt|humbled|support|passion|"
    r"devotion|companionship|celebrat\w+|milestone|surpassed|reached|sold|shipped|"
    r"shifted|purchased|worldwide|settled|took\s+up\s+arms|rose\s+up|explored|"
    r"in\s+24\s+hours|in\s+48\s+hours|in\s+72\s+hrs|in\s+less\s+than\s+a\s+week|"
    r"first\s+week|since\s+launch|copies|units|hits|flameborn)\b",
    re.IGNORECASE,
)

# In-universe player lore nouns used by studios in official Steam milestone titles/posts
_LORE_PLAYER_NOUNS = (
    r"tarnished|nightfarers|flameborn|shopkeepers|survivors|helldivers|vikings|"
    r"divers|miners|pioneers|pal\s+tamers|hunters|farmers|exiles|tenno|guardians|"
    r"adventurers|outlaws|sleepers|envoys|wanderers|keepers|raiders|operators|"
    r"commanders|emperors|crusaders|pilgrims|stalkers|runners|riders"
)

_NUM_TOKEN = (
    r"(?:\d+(?:[.,]\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"twelve|fifteen|twenty|twenty-five|thirty|forty|fifty)"
)

# High-confidence explicit copies/units sold patterns
_EXPLICIT_COPIES_PATTERNS: list[re.Pattern[str]] = [
    re.compile(
        rf"(?:sold|surpassed|reached|celebrating|hit|hits|over|crossed|more\s+than|shipped|shifted|purchased)\s+"
        rf"(?:over\s+|more\s+than\s+)?"
        rf"({_NUM_TOKEN})\s*(million|m|thousand|k)?\+?\s+"
        r"(?:copies|units|games\s+sold)",
        re.IGNORECASE,
    ),
    re.compile(
        rf"({_NUM_TOKEN})\s*(million|m|thousand|k)?\+?\s+"
        r"(?:copies|units)\s+(?:of\s+[\w\s:'\-]+\s+)?(?:sold|shipped|shifted|purchased|worldwide|in\s+\d+\s*(?:hours|hrs|days))",
        re.IGNORECASE,
    ),
]

# High-confidence explicit players / lore-noun patterns
_EXPLICIT_PLAYERS_PATTERNS: list[re.Pattern[str]] = [
    # e.g. "30 Million Tarnished", "ELDEN RING NIGHTREIGN - 3.5 million Nightfarers", "4M Flameborn", "Six million of you"
    re.compile(
        rf"\b({_NUM_TOKEN})\s*(million|m|thousand|k)\+?\s+"
        rf"(?:players|of\s+you|{_LORE_PLAYER_NOUNS})\b",
        re.IGNORECASE,
    ),
    # e.g. "350,000 Shopkeepers in 24 hours", "500,000 Shopkeepers have settled"
    re.compile(
        rf"\b(\d{{3}},\d{{3}})\+?\s+(?:players|copies|units|{_LORE_PLAYER_NOUNS})\b",
        re.IGNORECASE,
    ),
]

_DLC_MARKER_RE = re.compile(
    r"\b(dlc|expansion|realm\s+of\s+shadow|shadow\s+of\s+the\s+erdtree|"
    r"forsaken\s+hollows|phantom\s+liberty|iceborne|sunbreak|vessel\s+of\s+hatred)\b",
    re.IGNORECASE,
)

_MAJOR_UPDATE_REGEX = re.compile(
    r"\b(major update|expansion|dlc|new content|content update|anniversary update|"
    r"version\s+\d+\.0|1\.0\s+release|full release|season\s+\d+|roadmap)\b",
    re.IGNORECASE,
)

_PATCH_REGEX = re.compile(
    r"\b(patch|hotfix|bugfix|bug fixes|changelog|balance|regulation\s+ver|v\d+\.\d+)\b",
    re.IGNORECASE,
)

_SALE_EVENT_REGEX = re.compile(
    r"\b(discount|sale|festival|daily deal|weekend deal|bundle|% off|awards)\b",
    re.IGNORECASE,
)


def _parse_numeric_magnitude(number_str: str, unit_str: str | None) -> int | None:
    """Convert numeric or word tokens like ('3.5', 'million'), ('two', 'million'), ('350,000', None) to int."""
    cleaned = number_str.strip().lower()
    unit = (unit_str or "").strip().lower()

    if cleaned in _WORD_NUMBERS:
        base_val = _WORD_NUMBERS[cleaned]
    elif re.match(r"^\d{1,3}(?:,\d{3})+$", cleaned):
        base_val = float(cleaned.replace(",", ""))
    elif re.match(r"^\d{1,3}(?:\.\d{3})+$", cleaned) and not unit:
        base_val = float(cleaned.replace(".", ""))
    else:
        try:
            base_val = float(cleaned.replace(",", "."))
        except ValueError:
            return None

    if unit in ("million", "m"):
        result = int(round(base_val * 1_000_000))
    elif unit in ("thousand", "k"):
        result = int(round(base_val * 1_000))
    else:
        result = int(round(base_val))

    if result < 50_000 or result > 250_000_000:
        return None
    return result


def extract_milestone_from_text(
    title: str, contents: str = "", is_dlc_app: bool = False
) -> tuple[int | None, str | None]:
    """
    Extract verified sales or player milestones from a Steam announcement title and lead paragraph.
    Returns (extracted_count, milestone_kind) where milestone_kind is one of:
    - 'copies_sold' (base game units/copies sold)
    - 'players_reached' (base game players/Tarnished/Nightfarers reached)
    - 'dlc_milestone' (expansion/DLC sales milestone, e.g. Shadow of the Erdtree 5M)
    """
    if not title and not contents:
        return None, None

    if not contents and "\n" in title:
        parts = title.split("\n", 1)
        title, contents = parts[0], parts[1]

    if _DISQUALIFY_TITLE_RE.search(title):
        return None, None

    clean_title = re.sub(r"\[/?[a-z0-9=*]+\]", " ", title, flags=re.IGNORECASE)
    # Only inspect the lead paragraph (first 450 chars) of body to avoid matching footer trivia
    clean_body = re.sub(r"\[/?[a-z0-9=*]+\]", " ", contents[:450], flags=re.IGNORECASE)
    combined = f"{clean_title} . {clean_body}"

    is_dlc_post = bool(_DLC_MARKER_RE.search(clean_title)) and not is_dlc_app
    has_celebration_cue = bool(_CELEBRATION_CONTEXT_RE.search(combined))

    # 1. Check explicit copies/units sold in title or lead paragraph
    for pat in _EXPLICIT_COPIES_PATTERNS:
        for match in pat.finditer(combined):
            span_start = max(0, match.start() - 40)
            span_end = min(len(combined), match.end() + 40)
            snippet = combined[span_start:span_end]
            if _DISQUALIFY_SNIPPET_RE.search(snippet):
                continue
            num_str = match.group(1)
            unit_str = match.group(2) if match.lastindex and match.lastindex >= 2 else None
            parsed = _parse_numeric_magnitude(num_str, unit_str)
            if parsed is not None:
                if is_dlc_post or (not is_dlc_app and _DLC_MARKER_RE.search(snippet)):
                    return parsed, "dlc_milestone"
                return parsed, "copies_sold"

    # 2. Check player / lore-noun milestones (must appear in title OR have celebratory context in lead)
    if has_celebration_cue:
        for source_text, is_title_source in ((clean_title, True), (clean_body, False)):
            for pat in _EXPLICIT_PLAYERS_PATTERNS:
                for match in pat.finditer(source_text):
                    span_start = max(0, match.start() - 45)
                    span_end = min(len(source_text), match.end() + 45)
                    snippet = source_text[span_start:span_end]
                    if _DISQUALIFY_SNIPPET_RE.search(snippet):
                        continue
                    if not is_title_source and not _CELEBRATION_CONTEXT_RE.search(snippet):
                        continue

                    num_str = match.group(1)
                    unit_str = (
                        match.group(2)
                        if match.lastindex and match.lastindex >= 2
                        else None
                    )
                    parsed = _parse_numeric_magnitude(num_str, unit_str)
                    if parsed is not None:
                        if is_dlc_post or (not is_dlc_app and _DLC_MARKER_RE.search(snippet)):
                            return parsed, "dlc_milestone"
                        return parsed, "players_reached"

    return None, None


def classify_announcement_type(title: str, contents: str = "") -> str:
    """Classify a developer announcement into semantic categories."""
    milestone_val, milestone_kind = extract_milestone_from_text(title, contents)
    if milestone_val is not None:
        return "dlc_milestone" if milestone_kind == "dlc_milestone" else "milestone"
    if _MAJOR_UPDATE_REGEX.search(title) or _MAJOR_UPDATE_REGEX.search(contents[:300]):
        return "major_update"
    if _PATCH_REGEX.search(title):
        return "patch"
    if _SALE_EVENT_REGEX.search(title):
        return "sale_event"
    return "general"


def analyze_announcement(
    raw_announcement: dict[str, Any], is_dlc_app: bool = False
) -> dict[str, Any]:
    """Enrich an announcement dictionary with semantic classification and milestone extraction."""
    title = str(raw_announcement.get("title") or "")
    contents = str(raw_announcement.get("contents") or "")

    milestone_val, milestone_kind = extract_milestone_from_text(
        title, contents, is_dlc_app=is_dlc_app
    )
    ann_type = (
        ("dlc_milestone" if milestone_kind == "dlc_milestone" else "milestone")
        if milestone_val is not None
        else classify_announcement_type(title, contents)
    )

    enriched = dict(raw_announcement)
    enriched["announcement_type"] = ann_type
    enriched["extracted_sales_milestone"] = milestone_val
    enriched["extracted_milestone_kind"] = milestone_kind
    return enriched


def summarize_dev_activity(announcements: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Aggregate developer announcements for a game into quantitative signals:
    - dev_update_count: total patches/updates
    - major_update_count: major content expansions
    - dev_activity_score: 0-100 post-launch support score
    - confirmed_milestone_owners: highest confirmed base-game milestone announced by developer
    - latest_milestone_title: title of the main celebratory milestone announcement
    """
    if not announcements:
        return {
            "dev_update_count": 0,
            "major_update_count": 0,
            "dev_activity_score": 15.0,
            "confirmed_milestone_owners": None,
            "latest_milestone_title": None,
        }

    update_count = 0
    major_count = 0
    best_milestone: int | None = None
    best_title: str | None = None

    for ann in announcements:
        title = str(ann.get("title") or "")
        contents = str(ann.get("contents") or "")
        ann_type = ann.get("announcement_type") or classify_announcement_type(title, contents)
        if ann_type in ("major_update", "patch", "milestone", "dlc_milestone"):
            update_count += 1
        if ann_type in ("major_update", "dlc_milestone"):
            major_count += 1

        milestone = ann.get("extracted_sales_milestone")
        kind = ann.get("extracted_milestone_kind")
        if milestone is not None and kind in ("copies_sold", "players_reached"):
            milestone_int = int(milestone)
            if best_milestone is None or milestone_int > best_milestone:
                best_milestone = milestone_int
                best_title = title

    raw_score = 20.0 + (major_count * 10.0) + (update_count * 2.5) + min(len(announcements), 30) * 0.8
    activity_score = round(min(100.0, raw_score), 1)

    return {
        "dev_update_count": update_count,
        "major_update_count": major_count,
        "dev_activity_score": activity_score,
        "confirmed_milestone_owners": best_milestone,
        "latest_milestone_title": best_title,
    }
