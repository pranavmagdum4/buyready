"""Deterministic catalog quality rules (PRD section 7, F2).

Pure functions: rows in, findings out. No database, no randomness, no model calls.
Each finding carries its *evidence*: the input values the rule read. Evidence feeds the
issue fingerprint, so identical data always produces an identical fingerprint.
"""

from __future__ import annotations

import re
import statistics
from collections import defaultdict
from dataclasses import dataclass

from app.config import REQUIRED_FIELDS, RuleConfig
from app.text_checks import readability_problems

ERROR = "error"
WARNING = "warning"

# Judgment-based rules can be dismissed as false flags. Fact-based errors cannot
# (PRD US-2.3), so a dismissal can never make an item without a price buy-ready.
DISMISSIBLE_RULES = frozenset({
    "duplicate_manufacturer_part", "price_outlier", "uom_pack_conflict", "description_hard_to_read",
})

_ISSUE_ORDER = {
    "missing_required_field": 0,
    "duplicate_item": 1,
    "uom_mismatch": 2,
    "unspsc_not_accepted": 3,
    "price_outlier": 4,
    "description_quality": 5,
}

_PRICE_RE = re.compile(r"^\d+(\.\d+)?$")
_CURRENCY_RE = re.compile(r"^[A-Za-z]{3}$")
_UNSPSC_RE = re.compile(r"^\d{8}$")

_PACK_WORD = r"(?:pk|pkg|pack|bx|box|cs|case|ctn|carton|bg|bag)"
_PACK_PATTERNS = [
    re.compile(rf"\b(?P<n>\d+)\s*/\s*{_PACK_WORD}\b", re.I),  # 12/PK
    re.compile(rf"\b{_PACK_WORD}\s*/\s*(?P<n>\d+)\b", re.I),  # PK/12
    re.compile(r"\b(?:pack|box|case|carton|bag)\s+of\s+(?P<n>\d+)\b", re.I),  # box of 100
    re.compile(r"\b(?P<n>\d+)\s*-?\s*(?:pk|pack|ct|count)\b", re.I),  # 12PK, 12-pack, 100 ct
    re.compile(r"\b(?P<n>\d+)\s+per\s+(?:pack|pk|box|bx|case|cs|carton)\b", re.I),  # 50 per box
]
_SINGLE_PATTERN = re.compile(r"\b(?:each|single)\b|\b1\s*/\s*(?:ea|each)\b", re.I)


@dataclass(frozen=True)
class Finding:
    row_index: int
    issue_type: str
    rule_code: str
    severity: str
    field: str | None
    message: str
    evidence: tuple[str, ...]

    @property
    def dismissible(self) -> bool:
        return self.rule_code in DISMISSIBLE_RULES


def parse_price(raw: str) -> float | None:
    """A positive plain decimal such as 12 or 12.50, otherwise None."""
    value = (raw or "").strip()
    if not _PRICE_RE.match(value):
        return None
    price = float(value)
    return price if price > 0 else None


def is_well_formed_currency(raw: str) -> bool:
    return bool(_CURRENCY_RE.match((raw or "").strip()))


def business_key(row: dict[str, str]) -> tuple[str, str]:
    return (row.get("supplier_id", "").strip().lower(), row.get("supplier_part_id", "").strip().lower())


def item_keys(rows: list[dict[str, str]]) -> list[str]:
    """Business key plus occurrence number: the second row with the same key gets occurrence 2."""
    seen: dict[tuple[str, str], int] = defaultdict(int)
    keys = []
    for row in rows:
        key = business_key(row)
        seen[key] += 1
        keys.append(f"{key[0]}|{key[1]}|{seen[key]}")
    return keys


_DOZEN_PATTERN = re.compile(r"\bdozen\b", re.I)  # "Wooden pencils, HB, dozen": 12 items


def find_pack_quantity(description: str) -> str | None:
    """The first phrase stating a pack of more than one item, for example '12/PK' or 'dozen'."""
    for pattern in _PACK_PATTERNS:
        for match in pattern.finditer(description or ""):
            if int(match.group("n")) > 1:
                return match.group(0)
    dozen = _DOZEN_PATTERN.search(description or "")
    return dozen.group(0) if dozen else None


def run_rules(
    rows: list[dict[str, str]],
    config: RuleConfig,
    line_numbers: list[int] | None = None,
) -> list[Finding]:
    """Run every rule on every row. `rows` hold stripped string values keyed by column name."""
    lines = line_numbers or [i + 2 for i in range(len(rows))]  # header is line 1
    findings: list[Finding] = []
    findings += _required_fields(rows)
    duplicate_findings, later_duplicates = _duplicates(rows, lines)
    findings += duplicate_findings
    findings += _uom(rows, config)
    findings += _unspsc(rows, config)
    findings += _price_outliers(rows, config, exclude=later_duplicates)
    findings += _readability(rows)
    findings.sort(key=lambda f: (f.row_index, _ISSUE_ORDER[f.issue_type], f.rule_code, f.field or ""))
    return findings


# --- missing_required_field -------------------------------------------------


def _required_fields(rows: list[dict[str, str]]) -> list[Finding]:
    findings = []
    for i, row in enumerate(rows):
        for name in REQUIRED_FIELDS:
            value = row.get(name, "").strip()
            if not value:
                findings.append(
                    Finding(i, "missing_required_field", "required_blank", ERROR, name,
                            f"Required field '{name}' is blank", (name,))
                )
            elif name == "unit_price" and parse_price(value) is None:
                findings.append(
                    Finding(i, "missing_required_field", "price_not_positive", ERROR, name,
                            f"Unit price '{value}' must be a positive number, for example 12.50", (value,))
                )
            elif name == "currency" and not is_well_formed_currency(value):
                findings.append(
                    Finding(i, "missing_required_field", "currency_malformed", ERROR, name,
                            f"Currency '{value}' must be a three-letter ISO 4217 code, for example USD", (value,))
                )
    return findings


# --- duplicate_item ---------------------------------------------------------


def _duplicates(rows: list[dict[str, str]], lines: list[int]) -> tuple[list[Finding], set[int]]:
    findings = []
    later_duplicates: set[int] = set()

    first_by_key: dict[tuple[str, str], int] = {}
    for i, row in enumerate(rows):
        key = business_key(row)
        if not key[0] or not key[1]:
            continue  # a blank key part is already a missing_required_field error
        if key in first_by_key:
            later_duplicates.add(i)
            findings.append(
                Finding(i, "duplicate_item", "duplicate_key", ERROR, "supplier_part_id",
                        f"Same supplier and part ID as line {lines[first_by_key[key]]}",
                        (row["supplier_id"].strip().lower(), row["supplier_part_id"].strip().lower()))
            )
        else:
            first_by_key[key] = i

    # Same supplier, different part IDs, same manufacturer part: probably one product listed twice.
    # Two different suppliers selling the same manufacturer part is normal and is not flagged.
    first_by_mfr_part: dict[tuple[str, str, str], int] = {}
    for i, row in enumerate(rows):
        if i in later_duplicates:
            continue
        manufacturer = row.get("manufacturer", "").strip().lower()
        mfr_part = row.get("manufacturer_part_id", "").strip().lower()
        supplier = row.get("supplier_id", "").strip().lower()
        if not (manufacturer and mfr_part and supplier):
            continue
        group = (supplier, manufacturer, mfr_part)
        if group not in first_by_mfr_part:
            first_by_mfr_part[group] = i
            continue
        first = first_by_mfr_part[group]
        if business_key(rows[first]) != business_key(row):
            findings.append(
                Finding(i, "duplicate_item", "duplicate_manufacturer_part", WARNING, "manufacturer_part_id",
                        f"Same manufacturer part ({row['manufacturer'].strip()} "
                        f"{row['manufacturer_part_id'].strip()}) as line {lines[first]}, "
                        f"under a different part ID",
                        group)
            )
    return findings, later_duplicates


# --- uom_mismatch -----------------------------------------------------------


def _uom(rows: list[dict[str, str]], config: RuleConfig) -> list[Finding]:
    findings = []
    for i, row in enumerate(rows):
        uom = row.get("uom", "").strip().upper()
        if not uom:
            continue  # reported as required_blank
        if uom not in config.accepted_uom:
            findings.append(
                Finding(i, "uom_mismatch", "uom_not_accepted", ERROR, "uom",
                        f"Unit of measure '{row['uom'].strip()}' is not in this buyer's accepted list", (uom,))
            )
            continue
        description = row.get("description", "")
        pack = find_pack_quantity(description)
        if pack and uom == "EA":
            findings.append(
                Finding(i, "uom_mismatch", "uom_pack_conflict", WARNING, "uom",
                        f"Description says '{pack}' but the unit of measure is EA (each)",
                        (uom, pack.lower()))
            )
        elif not pack and uom in config.pack_uoms:
            single = _SINGLE_PATTERN.search(description or "")
            if single:
                findings.append(
                    Finding(i, "uom_mismatch", "uom_pack_conflict", WARNING, "uom",
                            f"Unit of measure is {uom}, a pack unit, but the description says '{single.group(0)}'",
                            (uom, single.group(0).lower()))
                )
    return findings


# --- unspsc_not_accepted ----------------------------------------------------


def _unspsc(rows: list[dict[str, str]], config: RuleConfig) -> list[Finding]:
    findings = []
    for i, row in enumerate(rows):
        code = row.get("unspsc_code", "").strip()
        if not code:
            findings.append(
                Finding(i, "unspsc_not_accepted", "unspsc_missing", ERROR, "unspsc_code",
                        "UNSPSC code is missing", ())
            )
        elif not _UNSPSC_RE.match(code):
            findings.append(
                Finding(i, "unspsc_not_accepted", "unspsc_malformed", ERROR, "unspsc_code",
                        f"UNSPSC code '{code}' must be exactly 8 digits with no punctuation", (code,))
            )
        elif code not in config.accepted_unspsc:
            findings.append(
                Finding(i, "unspsc_not_accepted", "unspsc_not_on_list", ERROR, "unspsc_code",
                        f"UNSPSC code {code} is not in this buyer's accepted list", (code,))
            )
    return findings


# --- price_outlier ----------------------------------------------------------


def _price_outliers(rows: list[dict[str, str]], config: RuleConfig, exclude: set[int]) -> list[Finding]:
    """Robust outlier check within peers of the same UNSPSC class, UOM and currency.

    scale = 1.4826 x MAD; if MAD = 0, scale = 1.2533 x mean absolute deviation from the median;
    if that is also 0, every price is identical and nothing is flagged. Flag when
    |price - median| / scale > 3.5 and the price is at least 50% away from the median.
    """
    groups: dict[tuple[str, str, str], list[tuple[int, float]]] = defaultdict(list)
    for i, row in enumerate(rows):
        if i in exclude:
            continue
        price = parse_price(row.get("unit_price", ""))
        code = row.get("unspsc_code", "").strip()
        uom = row.get("uom", "").strip().upper()
        currency = row.get("currency", "").strip().upper()
        if price is None or not _UNSPSC_RE.match(code) or not uom or not is_well_formed_currency(currency):
            continue
        groups[(code[:6], uom, currency)].append((i, price))

    findings = []
    for (unspsc_class, uom, currency), members in groups.items():
        if len(members) < config.outlier_min_peers:
            continue
        prices = [p for _, p in members]
        median = statistics.median(prices)
        deviations = [abs(p - median) for p in prices]
        scale = config.mad_scale * statistics.median(deviations)
        if scale == 0:
            scale = config.mean_ad_scale * statistics.fmean(deviations)
        if scale == 0:
            continue  # all prices identical
        for i, price in members:
            deviation = abs(price - median)
            score = deviation / scale
            relative = deviation / median
            if score > config.outlier_z_threshold and relative >= config.outlier_min_relative_deviation:
                if price > median:
                    comparison = f"{price / median:.1f}x the median"
                else:
                    comparison = f"{relative:.0%} below the median"
                findings.append(
                    Finding(i, "price_outlier", "price_outlier", WARNING, "unit_price",
                            f"Price {price:.2f} {currency} is {comparison} ({median:.2f}) of "
                            f"{len(members)} comparable items (same UNSPSC class, UOM and currency)",
                            (f"{price:.4f}", uom, currency, unspsc_class))
                )
    return findings


# --- description_quality ----------------------------------------------------


def _readability(rows: list[dict[str, str]]) -> list[Finding]:
    findings = []
    for i, row in enumerate(rows):
        description = row.get("description", "").strip()
        problems = readability_problems(description)
        if problems:
            findings.append(
                Finding(i, "description_quality", "description_hard_to_read", WARNING, "description",
                        "Description is hard to read: " + "; ".join(problems), (description,))
            )
    return findings
