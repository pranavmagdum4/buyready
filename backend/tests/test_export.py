"""Corrected CSV download (US-1.4), carry-over of accepted fixes (US-1.3) and the full loop."""

import csv
import io

from app.config import ALL_COLUMNS

from fakes import FakeProvider, code, text
from helpers import events, generate, issues, items_by_part, make_row, queue, reupload, review_rows, upload


def download(client, catalog_id):
    response = client.get(f"/api/catalogs/{catalog_id}/export.csv")
    assert response.status_code == 200
    return response


def parse(body: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(body)))


def accept_all(client, catalog_id):
    for s in queue(client, catalog_id)["suggestions"]:
        if s["status"] == "pending":
            assert client.post(f"/api/suggestions/{s['id']}/accept").status_code == 200


def fake_client(make_client):
    fake = FakeProvider(unspsc=code("43211708", 0.9), description=text("Pen, ballpoint, black, medium, pack of 12"))
    return make_client(provider_factory=lambda: fake)


def test_export_has_template_columns_rows_in_source_order_and_accepted_fixes(make_client):
    client = fake_client(make_client)
    catalog_id = upload(client, review_rows()).json()["catalog_id"]
    generate(client, catalog_id)
    accept_all(client, catalog_id)

    response = download(client, catalog_id)
    assert response.headers["content-type"].startswith("text/csv")
    assert f'catalog_{catalog_id}_v1_corrected.csv' in response.headers["content-disposition"]
    assert response.text.splitlines()[0] == ",".join(ALL_COLUMNS)
    rows = parse(response.text)
    assert [r["supplier_part_id"] for r in rows] == ["P-001", "P-002", "P-003"]
    assert rows[0]["unspsc_code"] == "43211708"
    assert rows[1]["description"] == "Pen, ballpoint, black, medium, pack of 12"
    assert rows[2] == {c: make_row(3)[c] for c in ALL_COLUMNS}  # untouched row is unchanged
    [event] = events(client, "corrected_csv_downloaded")
    assert event["payload"] == {"rows": 3, "corrected_values": 2}


def test_export_neutralises_formula_cells_without_touching_legitimate_values(client):
    rows = [make_row(1, description='=HYPERLINK("http://example.test","Click for discount")',
                     manufacturer="-ABC Tools", short_name="@SUM(A1:A9)", lead_time_days="-3",
                     contract_id="+15", manufacturer_part_id="'Tis-1"),
            make_row(2, supplier_name="+Plus Supplies Ltd")]
    catalog_id = upload(client, rows).json()["catalog_id"]
    exported = parse(download(client, catalog_id).text)
    assert exported[0]["description"] == '\'=HYPERLINK("http://example.test","Click for discount")'
    assert exported[0]["manufacturer"] == "'-ABC Tools"
    assert exported[0]["short_name"] == "'@SUM(A1:A9)"
    assert exported[0]["lead_time_days"] == "-3"          # plain numbers are left alone
    assert exported[0]["contract_id"] == "+15"
    assert exported[0]["manufacturer_part_id"] == "'Tis-1"  # an apostrophe before a letter is not touched
    assert exported[1]["supplier_name"] == "'+Plus Supplies Ltd"
    assert exported[0]["unit_price"] == "1.20"


def test_downloaded_file_reuploads_cleanly_and_round_trips_values(client):
    rows = [make_row(1, description='=HYPERLINK("http://example.test","x") and more words', manufacturer="-ABC"),
            make_row(2)]
    catalog_id = upload(client, rows).json()["catalog_id"]
    original = items_by_part(client, catalog_id)
    result = reupload(client, catalog_id, content=download(client, catalog_id).content)
    assert result.status_code == 201
    restored = items_by_part(client, catalog_id)
    for part, item in original.items():
        for column in ALL_COLUMNS:
            key = "unit_price_raw" if column == "unit_price" else column
            assert restored[part][key] == item[key]


def test_accepted_fix_carries_over_when_the_supplier_value_is_unchanged(make_client):
    client = fake_client(make_client)
    catalog_id = upload(client, review_rows()).json()["catalog_id"]
    generate(client, catalog_id)
    accept_all(client, catalog_id)

    result = reupload(client, catalog_id, review_rows()).json()  # supplier re-sends the old file
    assert result["carried_over_fixes"] == 2
    item = items_by_part(client, catalog_id)["P-001"]
    assert item["unspsc_code"] == "43211708"
    assert item["original_values"] == {"unspsc_code": "43211500"}
    assert not [i for i in issues(client, catalog_id) if i["issue_type"] == "unspsc_not_accepted"]
    # The fix is linked to the original suggestion, and nothing new needs generating.
    assert generate(client, catalog_id).json()["targets"] == 0


def test_accepted_fix_is_not_carried_over_when_the_supplier_changed_the_value(make_client):
    client = fake_client(make_client)
    catalog_id = upload(client, review_rows()).json()["catalog_id"]
    generate(client, catalog_id)
    accept_all(client, catalog_id)

    rows = review_rows()
    rows[0]["unspsc_code"] = "43211600"  # a different value, still not on the list
    result = reupload(client, catalog_id, rows).json()
    assert result["carried_over_fixes"] == 1  # only the description fix
    item = items_by_part(client, catalog_id)["P-001"]
    assert item["unspsc_code"] == "43211600" and item["original_values"] == {}
    assert [i for i in issues(client, catalog_id) if i["issue_type"] == "unspsc_not_accepted"]


def test_export_of_unknown_catalog_is_404(client):
    assert client.get("/api/catalogs/42/export.csv").status_code == 404


def test_full_loop_upload_suggest_accept_download_reupload(client):
    """With the offline baseline: the loop a supplier and policy owner actually run."""
    rows = review_rows()
    catalog_id = upload(client, rows).json()["catalog_id"]
    start = client.get(f"/api/catalogs/{catalog_id}").json()["buy_ready"]

    summary = generate(client, catalog_id).json()
    assert summary["provider"] == "baseline" and summary["created"]["pending"] == 2
    accept_all(client, catalog_id)
    fixed = client.get(f"/api/catalogs/{catalog_id}").json()["buy_ready"]
    assert fixed["buy_ready_items"] == start["buy_ready_items"] + 1  # the UNSPSC fix clears an error

    result = reupload(client, catalog_id, content=download(client, catalog_id).content)
    assert result.status_code == 201
    body = result.json()
    assert body["version_number"] == 2
    assert body["buy_ready"] == fixed
    assert body["carried_over_fixes"] == 0          # the file already has the fixes in it
    assert body["changes"]["counts"]["new"] == 0
    current = items_by_part(client, catalog_id)
    assert current["P-001"]["unspsc_code"] == "43211708" and current["P-001"]["original_values"] == {}
    assert current["P-002"]["description"] == "Pen ballpoint black medium pack of 12"
    assert generate(client, catalog_id).json()["targets"] == 0
