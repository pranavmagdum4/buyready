"""Builders for test catalogs. Every row they produce is clean unless a test overrides a field."""

from __future__ import annotations

import csv
import io

from app.config import ALL_COLUMNS


def make_row(n: int, **overrides: str) -> dict[str, str]:
    row = {
        "supplier_id": "S1",
        "supplier_name": "Test Office Supply",
        "supplier_part_id": f"P-{n:03d}",
        "description": f"Ballpoint pen, blue ink, medium point, model {n}",
        "unit_price": "1.20",
        "currency": "USD",
        "uom": "EA",
        "unspsc_code": "44121704",
        "manufacturer": "Inkwell",
        "manufacturer_part_id": f"IW-{n}",
        "short_name": "",
        "lead_time_days": "",
        "contract_id": "",
    }
    row.update(overrides)
    return row


def priced_rows(prices: list[float], start: int = 1, **overrides: str) -> list[dict[str, str]]:
    return [make_row(start + i, unit_price=f"{p:.2f}", **overrides) for i, p in enumerate(prices)]


def to_csv(rows: list[dict[str, str]], columns: tuple[str, ...] | list[str] = ALL_COLUMNS) -> bytes:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(columns), extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("utf-8")


def upload(client, rows=None, *, content: bytes | None = None, name: str = "Test catalog"):
    body = content if content is not None else to_csv(rows)
    return client.post("/api/catalogs", files={"file": ("catalog.csv", body, "text/csv")}, data={"name": name})


def reupload(client, catalog_id: int, rows=None, *, content: bytes | None = None):
    body = content if content is not None else to_csv(rows)
    return client.post(f"/api/catalogs/{catalog_id}/versions", files={"file": ("catalog_v2.csv", body, "text/csv")})


def issues(client, catalog_id: int, **params) -> list[dict]:
    return client.get(f"/api/catalogs/{catalog_id}/issues", params=params).json()


def events(client, event_type: str) -> list[dict]:
    return client.get("/api/events", params={"event_type": event_type}).json()


def generate(client, catalog_id: int, **body):
    return client.post(f"/api/catalogs/{catalog_id}/suggestions/generate", json=body or None)


def queue(client, catalog_id: int, **params) -> dict:
    return client.get(f"/api/catalogs/{catalog_id}/suggestions", params=params).json()


def items_by_part(client, catalog_id: int, **params) -> dict[str, dict]:
    return {i["supplier_part_id"]: i for i in client.get(f"/api/catalogs/{catalog_id}/items", params=params).json()}


def review_rows() -> list[dict[str, str]]:
    """Item 1 needs a UNSPSC code, item 2 a readable description, item 3 is clean."""
    return [
        make_row(1, description="Wireless optical mouse, black, three buttons", unspsc_code="43211500",
                 unit_price="14.50"),
        make_row(2, description="PEN BALLPT BLK MED 12/PK", uom="PK", unit_price="9.60"),
        make_row(3),
    ]
