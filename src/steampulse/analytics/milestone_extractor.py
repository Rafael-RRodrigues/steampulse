"""NLP/Regex extractor for sales milestones and classifier for developer announcements."""

from __future__ import annotations

import re
from typing import Any

# Regex patterns capturing confirmed sales or player milestones in Steam news posts
# e.g., "1 million copies sold", "Over 500,000 units sold", "Reached 2.5M players"
_MILESTONE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"(?:sold|surpassed|reached|celebrating|hit|over|crossed|more than)\s+"
            r"(?:over\s+|more than\s+)?"
            r"(\d+(?:[.,]\d+)?)\s*(million|m|thousand|k)?\s+"
            r"(?:copies|units|sales|games sold)",
            re.IGNORECASE,
        ),
        "copies_sold",
    ),
    (
        re.compile(
            r"(\d+(?:[.,]\d+)?)\s*(million|m|thousand|k)?\+?\s+"
            r"(?:copies|units)\s+(?:sold|purchased|worldwide)",
            re.IGNORECASE,
        ),
        "copies_sold",
    ),
    (
        re.compile(
            r"(?:reached|surpassed|celebrating|hit|over|crossed|thank you to(?:\s+our)?|welcomed)\s+"
            r"(?:over\s+)?(\d+(?:[.,]\d+)?)\s*(million|m|thousand|k)\+?\s+"
            r"(?:players|adventurers|survivors|vikings|miners|divers|farmers|souls|gamers)",
            re.IGNORECASE,
        ),
        "players_reached",
    ),
    (
        re.compile(
            r"(\d+(?:[.,]\d+)?)\s*(million|m|thousand|k)\+?\s+"
            r"(?:players|copies sold)\s+(?:milestone|celebration|worldwide|on steam|reached)",
            re.IGNORECASE,
        ),
        "players_reached",
    ),
]

_MAJOR_UPDATE_REGEX = re.compile(
    r"\b(major update|expansion|dlc|new content|content update|anniversary update|"
    r"version\s+\d+\.0|1\.0\s+release|full release|season\s+\d+|roadmap|sequel)\b",
    re.IGNORECASE,
)

_PATCH_REGEX = re.compile(
    r"\b(patch|hotfix|bugfix|bug fixes|changelog|balance|small update|v\d+\.\d+\.\d+)\b",
    re.IGNORECASE,
)

_SALE_EVENT_REGEX = re.compile(
    r"\b(discount|sale|festival|daily deal|weekend deal|bundle|off\b|% off|awards)\b",
    re.IGNORECASE,
)


def _parse_numeric_magnitude(number_str: str, unit_str: str | None) -> int | None:
    """Convert strings like ('1.5', 'million') or ('500,000', None) into an integer."""
    cleaned = number_str.strip()
    unit = (unit_str or "").strip().lower()

    if unit in ("million", "m"):
        val = float(cleaned.replace(",", "."))
        result = int(round(val * 1_000_000))
    elif unit in ("thousand", "k"):
        val = float(cleaned.replace(",", "."))
        result = int(round(val * 1_000))
    else:
        if re.match(r"^\d{1,3}(?:,\d{3})+$", cleaned):
            result = int(cleaned.replace(",", ""))
        elif re.match(r"^\d{1,3}(?:\.\d{3})+$", cleaned):
            result = int(cleaned.replace(".", ""))
        else:
            try:
                result = int(float(cleaned))
            except ValueError:
                return None

    # Filter out small false positives (e.g. in-game items) or unrealistic numbers (>250M)
    if result < 10_000 or result > 250_000_000:
        return None
    return result


def extract_milestone_from_text(text: str) -> tuple[int | None, str | None]:
    """
    Extract sales or player milestones from announcement text.
    Returns (extracted_count, milestone_kind) where kind is 'copies_sold' or 'players_reached'.
    """
    if not text:
        return None, None

    best_value: int | None = None
    best_kind: str | None = None

    for pattern, kind in _MILESTONE_PATTERNS:
        for match in pattern.finditer(text):
            num_str, unit_str = match.group(1), match.group(2)
            parsed = _parse_numeric_magnitude(num_str, unit_str)
            if parsed is not None:
                if (
                    best_value is None
                    or (kind == "copies_sold" and best_kind != "copies_sold")
                    or (kind == best_kind and parsed > best_value)
                ):
                    best_value = parsed
                    best_kind = kind

    return best_value, best_kind


def classify_announcement_type(title: str, contents: str = "") -> str:
    """Classify a developer announcement into semantic categories."""
    combined = f"{title} {contents[:500]}"
    milestone_val, _ = extract_milestone_from_text(combined)
    if milestone_val is not None:
        return "milestone"
    if _MAJOR_UPDATE_REGEX.search(title) or _MAJOR_UPDATE_REGEX.search(contents[:300]):
        return "major_update"
    if _PATCH_REGEX.search(title):
        return "patch"
    if _SALE_EVENT_REGEX.search(title):
        return "sale_event"
    return "general"


def analyze_announcement(raw_announcement: dict[str, Any]) -> dict[str, Any]:
    """Enrich an announcement dictionary with semantic classification and milestone extraction."""
    title = str(raw_announcement.get("title") or "")
    contents = str(raw_announcement.get("contents") or "")
    combined = f"{title}\n{contents}"

    milestone_val, milestone_kind = extract_milestone_from_text(combined)
    ann_type = classify_announcement_type(title, contents)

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
    - confirmed_milestone_owners: extracted official sales milestone (if announced)
    """
    if not announcements:
        return {
            "dev_update_count": 0,
            "major_update_count": 0,
            "dev_activity_score": 15.0,
            "confirmed_milestone_owners": None,
        }

    update_count = 0
    major_count = 0
    best_milestone: int | None = None

    for ann in announcements:
        ann_type = ann.get("announcement_type") or classify_announcement_type(
            str(ann.get("title") or ""), str(ann.get("contents") or "")
        )
        if ann_type in ("major_update", "patch", "milestone"):
            update_count += 1
        if ann_type == "major_update":
            major_count += 1

        milestone = ann.get("extracted_sales_milestone")
        kind = ann.get("extracted_milestone_kind")
        if milestone is not None:
            milestone_int = int(milestone)
            adjusted = (
                milestone_int
                if kind == "copies_sold"
                else int(round(milestone_int * 0.78))
            )
            if best_milestone is None or adjusted > best_milestone:
                best_milestone = adjusted

    raw_score = 20.0 + (major_count * 14.0) + (update_count * 4.5) + len(announcements) * 1.5
    activity_score = round(min(100.0, raw_score), 1)

    return {
        "dev_update_count": update_count,
        "major_update_count": major_count,
        "dev_activity_score": activity_score,
        "confirmed_milestone_owners": best_milestone,
    }
