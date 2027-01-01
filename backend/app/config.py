"""Configuration: catalog schema, upload limits, the buyer's accepted lists and rule thresholds.

All rule thresholds live here so they can be tuned against the eval set in one place.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

REFERENCE_DIR = Path(__file__).parent / "reference"

REQUIRED_FIELDS: tuple[str, ...] = (
    "supplier_id",
    "supplier_name",
    "supplier_part_id",
    "description",
    "unit_price",
    "currency",
    "uom",
)
# unspsc_code must be present as a column, but a blank value is flagged rather than rejected.
REQUIRED_COLUMNS: tuple[str, ...] = REQUIRED_FIELDS + ("unspsc_code",)
OPTIONAL_COLUMNS: tuple[str, ...] = (
    "manufacturer",
    "manufacturer_part_id",
    "short_name",
    "lead_time_days",
    "contract_id",
)
ALL_COLUMNS: tuple[str, ...] = REQUIRED_COLUMNS + OPTIONAL_COLUMNS


@dataclass(frozen=True)
class UploadLimits:
    max_file_bytes: int = 5 * 1024 * 1024
    max_rows: int = 10_000


@dataclass(frozen=True)
class RuleConfig:
    accepted_unspsc: frozenset[str]
    accepted_uom: frozenset[str]
    pack_uoms: frozenset[str] = field(default_factory=frozenset)
    # Price outlier rule (PRD section 7, F2)
    outlier_min_peers: int = 5
    outlier_z_threshold: float = 3.5
    outlier_min_relative_deviation: float = 0.5
    mad_scale: float = 1.4826  # makes MAD comparable to a standard deviation under normality
    mean_ad_scale: float = 1.2533  # same, for the mean absolute deviation fallback when MAD = 0


def _read_reference(name: str) -> list[dict[str, str]]:
    with open(REFERENCE_DIR / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_accepted_unspsc() -> dict[str, str]:
    """Code -> title for the buyer's accepted UNSPSC list."""
    return {row["code"]: row["title"] for row in _read_reference("accepted_unspsc.csv")}


def default_rule_config() -> RuleConfig:
    uoms = _read_reference("accepted_uom.csv")
    return RuleConfig(
        accepted_unspsc=frozenset(load_accepted_unspsc()),
        accepted_uom=frozenset(row["code"] for row in uoms),
        pack_uoms=frozenset(row["code"] for row in uoms if row["is_pack"] == "yes"),
    )
