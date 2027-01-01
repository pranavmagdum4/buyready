"""Re-upload as a new version (PRD US-1.3) and once-per-fingerprint issue_flagged events (US-2.1)."""

from helpers import events, issues, make_row, reupload, to_csv, upload


def v1_rows():
    return [
        make_row(1),                      # clean
        make_row(2, unit_price=""),       # required_blank
        make_row(3, uom="BOXES"),         # uom_not_accepted
    ]


def v2_rows():
    return [
        make_row(1),                      # still clean
        make_row(2, unit_price="1.30"),   # fixed -> resolved
        make_row(3, uom="BOXES"),         # unchanged -> remaining
        make_row(4, unspsc_code=""),      # new item with a new issue -> new
    ]


def test_reupload_creates_a_new_active_version_and_reports_the_changes(client):
    catalog_id = upload(client, v1_rows()).json()["catalog_id"]
    response = reupload(client, catalog_id, v2_rows())
    assert response.status_code == 201
    body = response.json()
    assert body["version_number"] == 2

    changes = body["changes"]
    assert changes["counts"] == {"resolved": 1, "remaining": 1, "new": 1}
    assert [c["rule_code"] for c in changes["resolved"]] == ["required_blank"]
    assert [c["rule_code"] for c in changes["remaining"]] == ["uom_not_accepted"]
    assert [c["rule_code"] for c in changes["new"]] == ["unspsc_missing"]

    assert body["buy_ready"] == {"items": 4, "buy_ready_items": 2, "rate": 0.5}


def test_old_versions_are_kept_read_only_and_only_the_active_one_counts(client):
    catalog_id = upload(client, v1_rows()).json()["catalog_id"]
    v1_id = client.get(f"/api/catalogs/{catalog_id}").json()["active_version_id"]
    reupload(client, catalog_id, v2_rows())

    catalog = client.get(f"/api/catalogs/{catalog_id}").json()
    assert [(v["version_number"], v["status"]) for v in catalog["versions"]] == [(1, "superseded"), (2, "active")]
    assert catalog["active_version_id"] != v1_id
    assert catalog["buy_ready"]["items"] == 4  # active version only

    # Default issue view is the active version; the old version is still queryable.
    assert {i["rule_code"] for i in issues(client, catalog_id)} == {"uom_not_accepted", "unspsc_missing"}
    assert {i["rule_code"] for i in issues(client, catalog_id, version_id=v1_id)} == {
        "required_blank", "uom_not_accepted"}
    assert len(client.get(f"/api/catalogs/{catalog_id}/items", params={"version_id": v1_id}).json()) == 3


def test_issue_flagged_is_logged_once_per_fingerprint(client):
    catalog_id = upload(client, v1_rows()).json()["catalog_id"]
    assert len(events(client, "issue_flagged")) == 2

    reupload(client, catalog_id, v2_rows())
    flagged = events(client, "issue_flagged")
    assert len(flagged) == 3  # only the new unspsc_missing issue was added
    assert flagged[-1]["payload"]["rule_code"] == "unspsc_missing"

    # Re-uploading the same file again flags nothing new.
    again = reupload(client, catalog_id, v2_rows()).json()
    assert again["changes"]["counts"] == {"resolved": 0, "remaining": 2, "new": 0}
    assert len(events(client, "issue_flagged")) == 3


def test_a_regression_of_the_same_data_is_not_a_new_flag(client):
    catalog_id = upload(client, v1_rows()).json()["catalog_id"]
    reupload(client, catalog_id, v2_rows())             # price fixed
    body = reupload(client, catalog_id, v1_rows()).json()  # price blank again, same data as v1
    assert [c["rule_code"] for c in body["changes"]["new"]] == ["required_blank"]
    assert len(events(client, "issue_flagged")) == 3


def test_rejected_reupload_creates_no_version(client):
    catalog_id = upload(client, v1_rows()).json()["catalog_id"]
    before = client.get(f"/api/catalogs/{catalog_id}").json()

    response = reupload(client, catalog_id, content=to_csv([make_row(1), make_row(2, currency="EUR")]))
    assert response.status_code == 422

    after = client.get(f"/api/catalogs/{catalog_id}").json()
    assert after["active_version_id"] == before["active_version_id"]
    assert len(after["versions"]) == 1
    rejected = [e for e in events(client, "upload") if e["payload"]["outcome"] == "rejected"]
    assert rejected[0]["catalog_id"] == catalog_id


def test_reupload_to_unknown_catalog_is_404(client):
    assert reupload(client, 999, v1_rows()).status_code == 404
