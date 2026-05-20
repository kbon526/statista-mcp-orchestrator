"""Persona parsing: natural language → Statista demographic filter IDs."""

from __future__ import annotations

import re

from statista_consumer_mcp.models import ParsedPersona

# ── Country mapping ──

_COUNTRY_MAP: dict[str, str] = {
    # English
    "us": "USA", "usa": "USA", "united states": "USA", "america": "USA",
    "uk": "GBR", "gb": "GBR", "gbr": "GBR", "united kingdom": "GBR", "britain": "GBR", "england": "GBR",
    "de": "DEU", "deu": "DEU", "germany": "DEU", "deutschland": "DEU",
    "fr": "FRA", "fra": "FRA", "france": "FRA",
    "cn": "CHN", "chn": "CHN", "china": "CHN",
    "jp": "JPN", "jpn": "JPN", "japan": "JPN",
    "kr": "KOR", "kor": "KOR", "korea": "KOR", "south korea": "KOR",
    "in": "IND", "ind": "IND", "india": "IND",
    "br": "BRA", "bra": "BRA", "brazil": "BRA",
    "au": "AUS", "aus": "AUS", "australia": "AUS",
    "ca": "CAN", "can": "CAN", "canada": "CAN",
    "mx": "MEX", "mex": "MEX", "mexico": "MEX",
    "es": "ESP", "esp": "ESP", "spain": "ESP",
    "it": "ITA", "ita": "ITA", "italy": "ITA",
    # Chinese
    "美国": "USA", "英国": "GBR", "德国": "DEU", "法国": "FRA",
    "中国": "CHN", "日本": "JPN", "韩国": "KOR", "印度": "IND",
    "巴西": "BRA", "澳大利亚": "AUS", "加拿大": "CAN", "墨西哥": "MEX",
    "西班牙": "ESP", "意大利": "ITA",
}

# ── Gender mapping ──
# v0014_demo_gender: Female=#1, Male=#2

_GENDER_PATTERNS: list[tuple[str, str]] = [
    (r"\b(?:male|men|man)\b", "v0014_demo_gender#2"),
    (r"\b(?:female|women|woman)\b", "v0014_demo_gender#1"),
    (r"男性?", "v0014_demo_gender#2"),
    (r"女性?", "v0014_demo_gender#1"),
]

# ── Age mapping ──
# v0013_demo_agecat (quota): 18-24=#2, 25-34=#3, 35-44=#4, 45-54=#5, 55-64=#6
# v0013d_demo_agecat (10-year): 20-29=#2, 30-39=#3, 40-49=#4, 50-59=#5, 60-69=#6
# v0013e_demo_agecat (5-year): 18-19=#1, 20-24=#2, 25-29=#3, 30-34=#4, 35-39=#5, 40-44=#6, 45-49=#7, 50-54=#8, 55-59=#9, 60-64=#10

_AGE_BRACKETS_QUOTA = {
    # (min, max) → answer ID
    (18, 24): "v0013_demo_agecat#2",
    (25, 34): "v0013_demo_agecat#3",
    (35, 44): "v0013_demo_agecat#4",
    (45, 54): "v0013_demo_agecat#5",
    (55, 64): "v0013_demo_agecat#6",
}

_AGE_BRACKETS_10Y = {
    (20, 29): "v0013d_demo_agecat#2",
    (30, 39): "v0013d_demo_agecat#3",
    (40, 49): "v0013d_demo_agecat#4",
    (50, 59): "v0013d_demo_agecat#5",
    (60, 69): "v0013d_demo_agecat#6",
}

# Generation mapping
# v0013g_demo_generation: Silent/Boomers=#1, Gen X=#2, Millennials/Gen Y=#3, Gen Z=#4
_GENERATION_MAP: dict[str, str] = {
    "gen z": "v0013g_demo_generation#4",
    "z世代": "v0013g_demo_generation#4",
    "millennials": "v0013g_demo_generation#3",
    "millennial": "v0013g_demo_generation#3",
    "gen y": "v0013g_demo_generation#3",
    "千禧一代": "v0013g_demo_generation#3",
    "gen x": "v0013g_demo_generation#2",
    "x世代": "v0013g_demo_generation#2",
    "boomers": "v0013g_demo_generation#1",
    "boomer": "v0013g_demo_generation#1",
    "baby boomer": "v0013g_demo_generation#1",
    "婴儿潮": "v0013g_demo_generation#1",
}


def _resolve_country(text: str, default: str) -> tuple[str, str]:
    """Extract country from text. Returns (country_code, cleaned_text)."""
    text_lower = text.lower()
    # Try longest matches first to avoid partial matches
    for name, code in sorted(_COUNTRY_MAP.items(), key=lambda x: -len(x[0])):
        if name in text_lower:
            # Remove the country mention from text
            idx = text_lower.index(name)
            cleaned = text[:idx] + text[idx + len(name):]
            return code, cleaned.strip()
    # If default looks like an ISO code, normalize it
    default_upper = default.upper()
    if len(default_upper) == 3 and default_upper.isalpha():
        return default_upper, text
    if default_upper in _COUNTRY_MAP:
        return _COUNTRY_MAP[default_upper], text
    return "USA", text


def _resolve_gender(text: str) -> tuple[str | None, list[str]]:
    """Extract gender filter from text. Returns (filter_id, approximations)."""
    text_lower = text.lower()
    for pattern, filter_id in _GENDER_PATTERNS:
        if re.search(pattern, text_lower):
            return filter_id, []
    return None, []


def _resolve_age(text: str) -> tuple[list[str], list[str]]:
    """Extract age filters from text. Returns (filter_ids, approximations)."""
    text_lower = text.lower()
    approximations = []

    # Check generation keywords first
    for gen_name, gen_filter in _GENERATION_MAP.items():
        if gen_name in text_lower:
            return [gen_filter], []

    # Try numeric age range patterns: "20-35", "aged 20 to 35", "20到35岁", etc.
    age_patterns = [
        r"(?:aged?\s*)?(\d{2})\s*[-–~到至]\s*(\d{2})\s*(?:岁|years?\s*old)?",
        r"(\d{2})\s*(?:岁|years?\s*old)\s*[-–~到至]\s*(\d{2})\s*(?:岁|years?\s*old)?",
    ]

    for pattern in age_patterns:
        m = re.search(pattern, text_lower)
        if m:
            age_min, age_max = int(m.group(1)), int(m.group(2))
            return _find_covering_brackets(age_min, age_max)

    # Single age
    m = re.search(r"(\d{2})\s*(?:岁|years?\s*old)", text_lower)
    if m:
        age = int(m.group(1))
        return _find_covering_brackets(age, age)

    return [], []


def _find_covering_brackets(age_min: int, age_max: int) -> tuple[list[str], list[str]]:
    """Find the best covering set of age bracket filters."""
    approximations = []

    # Try quota brackets first (best coverage for typical marketing age ranges)
    quota_filters = []
    for (bmin, bmax), fid in _AGE_BRACKETS_QUOTA.items():
        # Include bracket if it overlaps with the requested range
        if bmin <= age_max and bmax >= age_min:
            quota_filters.append(fid)

    if quota_filters:
        # Check if coverage is exact
        covered_min = min(bmin for (bmin, bmax), _ in _AGE_BRACKETS_QUOTA.items()
                         if _ in quota_filters)
        covered_max = max(bmax for (bmin, bmax), _ in _AGE_BRACKETS_QUOTA.items()
                         if _ in quota_filters)
        if covered_min != age_min or covered_max != age_max:
            approximations.append(
                f"Age range {age_min}-{age_max} approximated to {covered_min}-{covered_max} "
                f"(Statista quota brackets)"
            )
        return quota_filters, approximations

    # Fallback to 10-year brackets
    ten_filters = []
    for (bmin, bmax), fid in _AGE_BRACKETS_10Y.items():
        if bmin <= age_max and bmax >= age_min:
            ten_filters.append(fid)

    if ten_filters:
        covered_min = min(bmin for (bmin, bmax), _ in _AGE_BRACKETS_10Y.items()
                         if _ in ten_filters)
        covered_max = max(bmax for (bmin, bmax), _ in _AGE_BRACKETS_10Y.items()
                         if _ in ten_filters)
        if covered_min != age_min or covered_max != age_max:
            approximations.append(
                f"Age range {age_min}-{age_max} approximated to {covered_min}-{covered_max} "
                f"(Statista 10-year brackets)"
            )
        return ten_filters, approximations

    approximations.append(f"Could not map age range {age_min}-{age_max} to Statista brackets")
    return [], approximations


def parse_persona(description: str, country: str = "USA") -> ParsedPersona:
    """Parse a natural-language persona description into Statista demographic filter IDs.

    Examples:
        parse_persona("美国20-35岁男性")
        parse_persona("US female millennials", "USA")
        parse_persona("Gen Z women", "GBR")
    """
    country_code, text = _resolve_country(description, country)
    gender_filter, gender_approx = _resolve_gender(text)
    age_filters, age_approx = _resolve_age(text)

    return ParsedPersona(
        country=country_code,
        gender_filter=gender_filter,
        age_filters=age_filters,
        approximations=gender_approx + age_approx,
    )
