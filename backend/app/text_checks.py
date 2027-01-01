"""Deterministic text checks: description readability, the description preservation check,
and spreadsheet formula neutralisation for CSV export.
"""

from __future__ import annotations

import re
from collections import Counter

# --- readability (rule description_hard_to_read) ---------------------------

ABBREVIATIONS = frozenset({
    "ASST", "ASSTD", "BALLPT", "BLK", "BLU", "CLR", "GRN", "MED", "RTRCT", "STD", "WHT", "W/", "W/O",
})
_TOKEN_STRIP = ".,;:()[]"
MIN_WORDS = 3
# Units buyers read without trouble, although they have no vowels.
UNITS = frozenset({
    "mm", "cm", "km", "nm", "ml", "gsm", "dpi", "ppm", "rpm", "hz", "khz", "mhz", "ghz", "kg", "lb", "lbs",
    "qt", "pt", "ft", "yd", "sq", "pcs", "pkg", "ctn", "tb", "gb", "mb", "kb", "kw", "kwh", "mbps", "gbps", "psi",
})
_VOWELS = set("aeiouyAEIOUY")


def _vowelless_abbreviation(token: str) -> bool:
    """'Ntbk', 'Kbd', 'clnr': a mixed- or lower-case word of 3+ letters with no vowel is almost always
    a shortened word. All-caps words are left to the acronym and all-capitals checks."""
    return (len(token) >= 3 and token.isalpha() and not token.isupper() and not (set(token) & _VOWELS)
            and token.lower() not in UNITS)


def readability_problems(description: str) -> list[str]:
    """Reasons a description is hard for a buyer to read; empty when it reads fine."""
    text = (description or "").strip()
    if not text:
        return []
    words = text.split()
    problems = []
    if len(words) < MIN_WORDS:
        problems.append(f"fewer than {MIN_WORDS} words")
    letters = [c for c in text if c.isalpha()]
    if len(letters) >= 6 and all(c.isupper() for c in letters):
        problems.append("all capitals")
    found = []
    for word in words:
        raw = word.strip(_TOKEN_STRIP)
        token = raw.upper()
        if token in ABBREVIATIONS or token.startswith("W/"):
            found.append(token if token in ABBREVIATIONS else "W/")
        elif _vowelless_abbreviation(raw):
            found.append(raw)
    if found:
        problems.append("abbreviations (" + ", ".join(dict.fromkeys(found)) + ")")
    return problems


# --- preservation check (US-3.2) --------------------------------------------

UNIT_SYNONYMS = {
    "pk": "pack", "pkg": "pack", "pack": "pack", "packs": "pack",
    "bx": "box", "box": "box", "boxes": "box",
    "cs": "case", "case": "case", "cases": "case",
    "ctn": "carton", "carton": "carton", "cartons": "carton",
    "ea": "each", "each": "each",
    "ct": "count", "count": "count",
    "dz": "dozen", "dozen": "dozen",
    "rm": "ream", "ream": "ream", "reams": "ream",
    "sheet": "sheet", "sheets": "sheet",
    "in": "inch", "inch": "inch", "inches": "inch", '"': "inch",
    "ft": "foot", "foot": "foot", "feet": "foot",
    "mm": "mm", "cm": "cm", "m": "m",
    "gb": "gb", "tb": "tb", "mb": "mb",
    "oz": "oz", "lb": "lb", "lbs": "lb", "gal": "gallon", "gallon": "gallon", "l": "litre",
    "v": "volt", "w": "watt", "port": "port", "ports": "port",
}
_PACK_UNITS = r"pack|pk|pkg|box|bx|case|cs|carton|ctn"
_NUMBER = r"\d+(?:\.\d+)?"
_UNIT_OF_N = re.compile(rf"\b({_PACK_UNITS})\s+of\s+({_NUMBER})\b")         # pack of 12
_UNIT_SLASH_N = re.compile(rf"\b({_PACK_UNITS})\s*/\s*({_NUMBER})\b")        # PK/12
_N_SLASH_UNIT = re.compile(rf"\b({_NUMBER})\s*/\s*([a-z]+)\b")               # 12/PK
_N_UNIT = re.compile(rf"(?<![a-z0-9.])({_NUMBER})\s*-?\s*([a-z]+\b|\")")     # 12PK, 12-pack, 14", 500 sheets
_PART_TOKEN = re.compile(r"[a-z0-9]+(?:[-.][a-z0-9]+)*")
_BARE_NUMBER = re.compile(rf"(?<![a-z0-9.]){_NUMBER}(?![a-z0-9])")


def _value(raw: str) -> str:
    return repr(float(raw))


def extract_facts(text: str) -> tuple[Counter, set[str]]:
    """Quantities (value, canonical unit) and part numbers, after normalising unit synonyms."""
    lowered = (text or "").lower()
    quantities: Counter = Counter()

    def take(pattern: re.Pattern, value_group: int, unit_group: int, source: str) -> str:
        def replace(match: re.Match) -> str:
            unit = UNIT_SYNONYMS.get(match.group(unit_group))
            if unit is None:
                return match.group(0)
            quantities[(_value(match.group(value_group)), unit)] += 1
            return " "
        return pattern.sub(replace, source)

    lowered = take(_UNIT_OF_N, 2, 1, lowered)
    lowered = take(_UNIT_SLASH_N, 2, 1, lowered)
    lowered = take(_N_SLASH_UNIT, 1, 2, lowered)
    lowered = take(_N_UNIT, 1, 2, lowered)

    parts = set()
    for token in _PART_TOKEN.findall(lowered):
        if re.search(r"[a-z]", token) and re.search(r"\d", token):
            parts.add(token)
            lowered = lowered.replace(token, " ", 1)
    for number in _BARE_NUMBER.findall(lowered):
        quantities[(_value(number), None)] += 1
    return quantities, parts


def preservation_problem(original: str, cleaned: str) -> str | None:
    """None when the cleaned description keeps every quantity and part number and adds none."""
    original_quantities, original_parts = extract_facts(original)
    cleaned_quantities, cleaned_parts = extract_facts(cleaned)
    if original_quantities != cleaned_quantities:
        missing = original_quantities - cleaned_quantities
        added = cleaned_quantities - original_quantities
        return f"quantities changed (missing {_fmt(missing)}, added {_fmt(added)})"
    if original_parts != cleaned_parts:
        return (f"part numbers changed (missing {sorted(original_parts - cleaned_parts) or 'none'}, "
                f"added {sorted(cleaned_parts - original_parts) or 'none'})")
    return None


def _fmt(counter: Counter) -> str:
    items = [f"{float(v):g} {u or ''}".strip() for (v, u), n in sorted(counter.items(), key=str) for _ in range(n)]
    return ", ".join(items) or "none"


# --- CSV formula neutralisation (US-1.4) -------------------------------------

FORMULA_TRIGGERS = ("=", "+", "-", "@")
_PLAIN_NUMBER = re.compile(r"^[+-]?\d+(\.\d+)?$")


def neutralise_cell(value: str) -> str:
    """Prefix an apostrophe so a spreadsheet shows the cell as text; plain numbers stay as they are."""
    if value and value[0] in FORMULA_TRIGGERS and not _PLAIN_NUMBER.match(value):
        return "'" + value
    return value


def restore_cell(value: str) -> str:
    """Undo neutralise_cell on upload."""
    if len(value) > 1 and value[0] == "'" and value[1] in FORMULA_TRIGGERS:
        return value[1:]
    return value
