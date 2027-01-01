"""Dismissing false flags (PRD US-2.3): limits, persistence across re-runs and re-uploads."""

import dataclasses

import pytest

from helpers import events, issues, make_row, priced_rows, reupload, upload


def catalog_rows(outlier_price: str = "12.00"):
    return priced_rows([1.00, 1.10, 1.20, 1.15, 1.05]) + [
        make_row(6, unit_price=outlier_price),     # price_outlier (dismissible)
        make_row(7, unit_price=""),                # required_blank
        make_row(8, uom="BOXES"),                  # uom_not_accepted
        make_row(9, unspsc_code=""),               # unspsc_missing
        make_row(1),                               # duplicate_key
    ]


@pytest.fixture
def catalog_id(client):
    return upload(client, catalog_rows()).json()["catalog_id"]


def issue_by_rule(client, catalog_id, rule_code, status="open"):
    [issue] = [i for i in issues(client, catalog_id, status=status) if i["rule_code"] == rule_code]
    return issue


def dismiss(client, issue_id, reason="Premium model; price confirmed with supplier"):
    return client.post(f"/api/issues/{issue_id}/dismiss", json={"reason": reason})


def test_dismissing_a_judgment_flag(client, catalog_id):
    outlier = issue_by_rule(client, catalog_id, "price_outlier")
    assert outlier["dismissible"] is True

    response = dismiss(client, outlier["id"])
    assert response.status_code == 200
    assert response.json()["status"] == "dismissed"

    [event] = events(client, "issue_dismissed")
    assert event["payload"]["rule_code"] == "price_outlier"
    assert event["payload"]["reason"] == "Premium model; price confirmed with supplier"
    assert event["actor_role"] == "policy_owner"


def test_reason_is_required(client, catalog_id):
    outlier = issue_by_rule(client, catalog_id, "price_outlier")
    assert dismiss(client, outlier["id"], reason="   ").status_code == 400
    assert client.post(f"/api/issues/{outlier['id']}/dismiss", json={}).status_code == 422
    assert issue_by_rule(client, catalog_id, "price_outlier")["status"] == "open"


@pytest.mark.parametrize("rule_code", ["required_blank", "uom_not_accepted", "unspsc_missing", "duplicate_key"])
def test_fact_based_errors_cannot_be_dismissed(client, catalog_id, rule_code):
    before = client.get(f"/api/catalogs/{catalog_id}").json()["buy_ready"]
    issue = issue_by_rule(client, catalog_id, rule_code)
    assert issue["dismissible"] is False

    response = dismiss(client, issue["id"])
    assert response.status_code == 409
    assert "cannot be dismissed" in response.json()["detail"]
    assert issue_by_rule(client, catalog_id, rule_code)["status"] == "open"
    assert client.get(f"/api/catalogs/{catalog_id}").json()["buy_ready"] == before
    assert events(client, "issue_dismissed") == []


def test_dismissing_twice_is_a_conflict(client, catalog_id):
    outlier = issue_by_rule(client, catalog_id, "price_outlier")
    dismiss(client, outlier["id"])
    assert dismiss(client, outlier["id"]).status_code == 409


def test_unknown_issue_is_404(client, catalog_id):
    assert dismiss(client, 99_999).status_code == 404


def test_dismissal_survives_a_rule_rerun_and_rerun_logs_no_flags(client, catalog_id):
    outlier = issue_by_rule(client, catalog_id, "price_outlier")
    dismiss(client, outlier["id"])
    flagged_before = len(events(client, "issue_flagged"))
    version_id = client.get(f"/api/catalogs/{catalog_id}").json()["active_version_id"]

    body = client.post(f"/api/versions/{version_id}/recheck").json()
    assert body["counts"]["new"] == 0 and body["counts"]["resolved"] == 0
    assert body["counts"]["flagged_events"] == 0
    assert issue_by_rule(client, catalog_id, "price_outlier", status="dismissed")["id"] == outlier["id"]
    assert len(events(client, "issue_flagged")) == flagged_before


def test_dismissal_carries_over_to_a_reupload_with_unchanged_data(client, catalog_id):
    dismiss(client, issue_by_rule(client, catalog_id, "price_outlier")["id"])
    flagged_before = len(events(client, "issue_flagged"))

    body = reupload(client, catalog_id, catalog_rows()).json()
    assert body["issues"]["dismissed"] == 1
    assert all(c["rule_code"] != "price_outlier" for c in body["changes"]["new"])
    assert issue_by_rule(client, catalog_id, "price_outlier", status="dismissed")
    assert len(events(client, "issue_flagged")) == flagged_before


def test_changed_data_makes_a_new_open_flag(client, catalog_id):
    dismiss(client, issue_by_rule(client, catalog_id, "price_outlier")["id"])
    flagged_before = len(events(client, "issue_flagged"))

    body = reupload(client, catalog_id, catalog_rows(outlier_price="15.00")).json()
    assert [c["rule_code"] for c in body["changes"]["new"]] == ["price_outlier"]
    assert issue_by_rule(client, catalog_id, "price_outlier")["status"] == "open"
    assert len(events(client, "issue_flagged")) == flagged_before + 1


def test_rerun_after_accepted_list_changes_resolves_without_new_flags(client):
    catalog_id = upload(client, [make_row(1), make_row(2, unspsc_code="43211510")]).json()["catalog_id"]
    assert client.get(f"/api/catalogs/{catalog_id}").json()["buy_ready"]["buy_ready_items"] == 1
    flagged_before = len(events(client, "issue_flagged"))

    config = client.app.state.rule_config
    client.app.state.rule_config = dataclasses.replace(
        config, accepted_unspsc=config.accepted_unspsc | {"43211510"})
    version_id = client.get(f"/api/catalogs/{catalog_id}").json()["active_version_id"]
    body = client.post(f"/api/versions/{version_id}/recheck").json()

    assert body["counts"]["resolved"] == 1
    assert body["buy_ready"]["buy_ready_items"] == 2
    assert len(events(client, "issue_flagged")) == flagged_before
    assert issues(client, catalog_id, status="resolved")[0]["rule_code"] == "unspsc_not_on_list"


def test_false_flag_rate_inputs_count_each_fingerprint_once(client, catalog_id):
    version_id = client.get(f"/api/catalogs/{catalog_id}").json()["active_version_id"]
    client.post(f"/api/versions/{version_id}/recheck")
    reupload(client, catalog_id, catalog_rows())
    client.post(f"/api/versions/{version_id}/recheck")

    fingerprints = [e["payload"]["fingerprint"] for e in events(client, "issue_flagged")]
    assert len(fingerprints) == len(set(fingerprints)) == 5
