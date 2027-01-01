"""Catalog CSV parsing and file-level schema validation (PRD US-1.1).

File-level problems reject the whole upload before anything is stored. Problems in
individual rows never reject the file: they become issues on the item (see rules.py).
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass

from app.config import ALL_COLUMNS, REQUIRED_COLUMNS, UploadLimits
from app.rules import is_well_formed_currency
from app.text_checks import restore_cell


class SchemaError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class ParsedCatalog:
    rows: list[dict[str, str]]  # stripped values for every known column
    line_numbers: list[int]  # physical line in the file where each row ends
    currency: str | None  # the single well-formed currency in the file, if any
    ignored_columns: list[str]


def parse_catalog(content: bytes, limits: UploadLimits) -> ParsedCatalog:
    if len(content) > limits.max_file_bytes:
        raise SchemaError("file_too_large", f"File is larger than {limits.max_file_bytes // (1024 * 1024)} MB")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise SchemaError("not_utf8", "File is not UTF-8 encoded. Save it as CSV UTF-8 and upload again") from None
    if not text.strip():
        raise SchemaError("empty_file", "File is empty")

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        header = next(reader)
    except csv.Error as exc:
        raise SchemaError("invalid_csv", f"File is not valid CSV: {exc}") from None

    columns = [name.strip().lower() for name in header]
    repeated = sorted({c for c in columns if columns.count(c) > 1 and c})
    if repeated:
        raise SchemaError("duplicate_columns", f"Column names appear more than once: {', '.join(repeated)}")
    missing = [c for c in REQUIRED_COLUMNS if c not in columns]
    if missing:
        raise SchemaError("missing_columns", f"Missing required columns: {', '.join(missing)}")

    rows: list[dict[str, str]] = []
    line_numbers: list[int] = []
    try:
        for values in reader:
            if not any(v.strip() for v in values):
                continue  # skip blank lines
            if len(values) > len(columns):
                raise SchemaError(
                    "invalid_csv",
                    f"File is not valid CSV: line {reader.line_num} has {len(values)} fields "
                    f"but the header has {len(columns)}",
                )
            if len(rows) >= limits.max_rows:
                raise SchemaError("too_many_rows", f"File has more than {limits.max_rows:,} rows")
            values = values + [""] * (len(columns) - len(values))
            # restore_cell undoes the formula neutralisation applied by the corrected-CSV download
            record = dict(zip(columns, (restore_cell(v.strip()) for v in values)))
            rows.append({name: record.get(name, "") for name in ALL_COLUMNS})
            line_numbers.append(reader.line_num)
    except csv.Error as exc:
        raise SchemaError("invalid_csv", f"File is not valid CSV: line {reader.line_num}: {exc}") from None

    if not rows:
        raise SchemaError("no_rows", "File has a header but no data rows")

    currencies = sorted({r["currency"].upper() for r in rows if is_well_formed_currency(r["currency"])})
    if len(currencies) > 1:
        raise SchemaError(
            "multiple_currencies",
            f"Catalog contains more than one currency ({', '.join(currencies)}). "
            "Upload one currency per catalog",
        )

    ignored = [c for c in columns if c and c not in ALL_COLUMNS]
    return ParsedCatalog(rows, line_numbers, currencies[0] if currencies else None, ignored)


TEMPLATE_EXAMPLE = {
    "supplier_id": "SUP-001",
    "supplier_name": "Example Office Supply Co",
    "supplier_part_id": "EX-1001",
    "description": "Ballpoint pen, blue ink, medium point",
    "unit_price": "1.25",
    "currency": "USD",
    "uom": "EA",
    "unspsc_code": "44121704",
    "manufacturer": "Example Pens",
    "manufacturer_part_id": "EP-BLU-M",
    "short_name": "Blue ballpoint pen",
    "lead_time_days": "3",
    "contract_id": "",
}


def template_csv() -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(ALL_COLUMNS), lineterminator="\n")
    writer.writeheader()
    writer.writerow(TEMPLATE_EXAMPLE)
    return out.getvalue()
