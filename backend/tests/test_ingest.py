"""Upload and file-level schema validation (PRD US-1.1, US-1.2)."""

from app.config import ALL_COLUMNS
from helpers import events, issues, make_row, to_csv, upload


def test_valid_upload_stores_every_row(client):
    response = upload(client, [make_row(1), make_row(2), make_row(3)])
    assert response.status_code == 201
    body = response.json()
    assert body["rows_read"] == 3 and body["items_stored"] == 3
    assert body["version_number"] == 1 and body["currency"] == "USD"
    assert body["buy_ready"] == {"items": 3, "buy_ready_items": 3, "rate": 1.0}
    assert body["changes"] is None

    [event] = events(client, "upload")
    assert event["payload"]["outcome"] == "accepted" and event["payload"]["rows"] == 3


def test_row_level_problems_never_reject_the_file(client):
    response = upload(client, [make_row(1), make_row(2, description="", unit_price="abc")])
    assert response.status_code == 201
    assert response.json()["buy_ready"] == {"items": 2, "buy_ready_items": 1, "rate": 0.5}
    found = {(i["line_number"], i["rule_code"]) for i in issues(client, response.json()["catalog_id"])}
    assert found == {(3, "required_blank"), (3, "price_not_positive")}


def test_missing_columns_reject_the_file_and_name_each_column(client):
    columns = [c for c in ALL_COLUMNS if c not in ("uom", "unspsc_code")]
    response = upload(client, content=to_csv([make_row(1)], columns))
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "missing_columns"
    assert "uom" in detail["message"] and "unspsc_code" in detail["message"]
    assert client.get("/api/catalogs").json() == []
    [event] = events(client, "upload")
    assert event["payload"] == {"error_code": "missing_columns", "filename": "catalog.csv", "outcome": "rejected"}


def test_more_than_one_currency_rejects_the_file(client):
    response = upload(client, [make_row(1), make_row(2, currency="eur")])
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "multiple_currencies"
    assert "EUR, USD" in response.json()["detail"]["message"]


def test_a_malformed_currency_is_a_row_issue_not_a_second_currency(client):
    response = upload(client, [make_row(1), make_row(2, currency="US$")])
    assert response.status_code == 201
    assert [i["rule_code"] for i in issues(client, response.json()["catalog_id"])] == ["currency_malformed"]


def test_non_utf8_file_is_rejected(client):
    content = to_csv([make_row(1, description="Café table")]).decode("utf-8").encode("latin-1")
    response = upload(client, content=content)
    assert response.json()["detail"]["code"] == "not_utf8"


def test_utf8_with_byte_order_mark_is_accepted(client):
    response = upload(client, content=b"\xef\xbb\xbf" + to_csv([make_row(1)]))
    assert response.status_code == 201


def test_empty_file_and_header_only_are_rejected(client):
    assert upload(client, content=b"").json()["detail"]["code"] == "empty_file"
    assert upload(client, content=to_csv([])).json()["detail"]["code"] == "no_rows"


def test_row_with_too_many_fields_is_invalid_csv(client):
    content = to_csv([make_row(1)]) + b"S1,x,P-9,desc,1,USD,EA,44121704,,,,,,EXTRA\n"
    detail = upload(client, content=content).json()["detail"]
    assert detail["code"] == "invalid_csv" and "line 3" in detail["message"]


def test_row_and_size_limits(make_client, small_limits):
    client = make_client(limits=small_limits)
    assert upload(client, [make_row(i) for i in range(1, 5)]).json()["detail"]["code"] == "too_many_rows"
    big = [make_row(1, description="x" * 2_500)]
    assert upload(client, big).json()["detail"]["code"] == "file_too_large"


def test_duplicate_rows_are_stored_with_their_own_ids(client):
    response = upload(client, [make_row(1), make_row(1), make_row(1)])
    assert response.status_code == 201
    catalog_id = response.json()["catalog_id"]
    items = client.get(f"/api/catalogs/{catalog_id}/items").json()
    assert len({i["id"] for i in items}) == 3
    assert [i["item_key"] for i in items] == ["s1|p-001|1", "s1|p-001|2", "s1|p-001|3"]
    dupes = issues(client, catalog_id, issue_type="duplicate_item")
    assert [d["line_number"] for d in dupes] == [3, 4]
    assert response.json()["buy_ready"]["buy_ready_items"] == 1


def test_template_passes_validation_with_no_issues(client):
    template = client.get("/api/template.csv")
    assert template.status_code == 200 and template.headers["content-type"].startswith("text/csv")
    response = upload(client, content=template.content)
    assert response.status_code == 201
    assert response.json()["issues"]["open_errors"] == 0 and response.json()["issues"]["open_warnings"] == 0


def test_unknown_columns_are_ignored_and_reported(client):
    rows = [{**make_row(1), "colour": "blue"}]
    response = upload(client, content=to_csv(rows, list(ALL_COLUMNS) + ["colour"]))
    assert response.json()["ignored_columns"] == ["colour"]


def test_unknown_actor_role_is_rejected(client):
    response = client.post("/api/catalogs", files={"file": ("c.csv", to_csv([make_row(1)]), "text/csv")},
                           headers={"X-Actor-Role": "hacker"})
    assert response.status_code == 400
