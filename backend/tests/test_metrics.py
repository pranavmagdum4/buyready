"""Metrics page (PRD F6): definitions, numerators and denominators, "no data yet", AI spend, the demo label."""

from pathlib import Path

import pytest
from fakes import FakeProvider, PaidFake, code, text
from helpers import events, generate, make_row, queue, reupload, upload

SAMPLE = Path(__file__).resolve().parents[2] / "data" / "sample_catalog.csv"
BUYER = {"X-Actor-Role": "employee_buyer"}


def metrics(client, window="all"):
    response = client.get("/api/metrics", params={"window": window})
    assert response.status_code == 200
    return response.json()


def metric(body, metric_id):
    return next(m for m in body["metrics"] if m["id"] == metric_id)


@pytest.fixture(autouse=True)
def not_real_usage(monkeypatch):
    monkeypatch.delenv("BUYREADY_REAL_USAGE", raising=False)
    monkeypatch.setenv("LLM_BUDGET_USD", "0.50")


def test_every_metric_has_a_definition_window_and_source(client):
    body = metrics(client)
    ids = [m["id"] for m in body["metrics"]]
    assert ids == ["buy_ready_rate", "suggestion_acceptance_rate", "issues_by_type",
                   "preferred_or_contracted_selection_rate", "preferred_selection_rate", "contracted_selection_rate",
                   "issues_resolved_per_reupload", "unspsc_suggestion_accuracy", "false_flag_rate_online",
                   "false_flag_rate_offline", "unreviewed_ai_changes", "zero_result_search_rate"]
    for m in body["metrics"]:
        assert m["definition"] and m["window"] and m["source"] and m["group"] in ("north_star", "input", "guardrail")


def test_zero_denominators_show_no_data_yet(client, monkeypatch):
    from app import evals
    monkeypatch.setattr(evals, "load_results", lambda *a: {"runs": []})  # no eval run recorded yet
    body = metrics(client)
    for m in body["metrics"]:
        if m["kind"] == "ratio":
            assert m["denominator"]["value"] == 0
            assert (m["value"], m["display"]) == (None, "no data yet"), m["id"]
    assert metric(body, "unspsc_suggestion_accuracy")["display"].startswith("no data yet")
    assert metric(body, "issues_by_type")["display"] == "no data yet"


def test_buy_ready_rate_counts_active_versions_with_accepted_fixes(make_client):
    client = make_client(provider_factory=lambda: FakeProvider(unspsc=code("43211708", 0.9)))
    catalog_id = upload(client, [make_row(1), make_row(2, unspsc_code="43211500", description="Wireless mouse"),
                                 make_row(3, unit_price="")]).json()["catalog_id"]
    m = metric(metrics(client), "buy_ready_rate")
    assert (m["numerator"]["value"], m["denominator"]["value"], m["display"]) == (1, 3, "33.3%")

    generate(client, catalog_id)
    s = queue(client, catalog_id)["suggestions"][0]
    client.post(f"/api/suggestions/{s['id']}/accept")
    m = metric(metrics(client), "buy_ready_rate")
    assert (m["numerator"]["value"], m["denominator"]["value"]) == (2, 3)
    assert m["window"] == "Current state"


def test_acceptance_rate_by_kind_and_unreviewed_changes(make_client):
    provider = FakeProvider(unspsc=code("43211708", 0.9), description=text("Pen, ballpoint, black, pack of 12"))
    client = make_client(provider_factory=lambda: provider)
    catalog_id = upload(client, [make_row(1, unspsc_code="43211500", description="Wireless optical mouse"),
                                 make_row(2, description="PEN BALLPT BLK 12/PK")]).json()["catalog_id"]
    generate(client, catalog_id)
    by_kind = {s["kind"]: s["id"] for s in queue(client, catalog_id)["suggestions"]}
    client.post(f"/api/suggestions/{by_kind['unspsc']}/accept")
    client.post(f"/api/suggestions/{by_kind['description']}/reject", json={"reason": "wrong"})

    body = metrics(client)
    m = metric(body, "suggestion_acceptance_rate")
    assert (m["numerator"]["value"], m["denominator"]["value"], m["display"]) == (1, 2, "50.0%")
    assert {b["type"]: b["rate"] for b in m["breakdown"]} == {"unspsc": "100.0%", "description": "0.0%"}
    unreviewed = metric(body, "unreviewed_ai_changes")
    assert (unreviewed["value"], unreviewed["denominator"]["value"], unreviewed["ok"]) == (0, 1, True)

    with client.app.state.db.connect() as conn:                      # a change with no accepted suggestion
        conn.execute("UPDATE suggestions SET status = 'pending' WHERE id = ?", (by_kind["unspsc"],))
    assert metric(metrics(client), "unreviewed_ai_changes")["value"] == 1


def test_selection_rates_and_zero_result_searches(client):
    upload(client, [make_row(1, supplier_id="A", contract_id="CT-1"), make_row(2, supplier_id="B"),
                    make_row(3, supplier_id="C")])
    client.put("/api/policies/preferred/441217", json={"supplier_id": "B"}, headers={"X-Actor-Role": "policy_owner"})
    results = client.get("/api/search", params={"q": "pen"}, headers=BUYER).json()["results"]
    client.get("/api/search", params={"q": "unicorn"}, headers=BUYER)
    for r in results:                                                # contracted, preferred, other
        client.post(f"/api/items/{r['item_id']}/select", headers=BUYER)

    body = metrics(client)
    assert metric(body, "preferred_or_contracted_selection_rate")["display"] == "66.7%"
    assert metric(body, "preferred_selection_rate")["display"] == "33.3%"
    assert metric(body, "contracted_selection_rate")["display"] == "33.3%"
    zero = metric(body, "zero_result_search_rate")
    assert (zero["numerator"]["value"], zero["denominator"]["value"], zero["display"]) == (1, 2, "50.0%")


def test_issues_resolved_per_reupload_and_false_flags(client):
    catalog_id = upload(client, [make_row(1, unit_price=""), make_row(2, uom="EACH"),
                                 make_row(3, unspsc_code="99999999")]).json()["catalog_id"]
    reupload(client, catalog_id, [make_row(1), make_row(2, uom="EACH"), make_row(3, unspsc_code="99999999")])
    m = metric(metrics(client), "issues_resolved_per_reupload")
    assert m["numerator"]["value"] == 1
    assert m["denominator"]["value"] == 3
    assert m["breakdown"][0]["version"] == 2

    flagged = [e for e in events(client, "issue_flagged") if e["payload"]["dismissible"]]
    false_flags = metric(metrics(client), "false_flag_rate_online")
    assert false_flags["denominator"]["value"] == len(flagged)
    assert false_flags["numerator"]["value"] == 0


def test_windows_filter_events_and_unknown_windows_fall_back(client):
    upload(client, [make_row(1)])
    client.get("/api/search", params={"q": "pen"}, headers=BUYER)
    with client.app.state.db.connect() as conn:
        conn.execute("UPDATE events SET ts = '2020-01-01T00:00:00+00:00' WHERE event_type = 'search'")
    assert metric(metrics(client, "all"), "zero_result_search_rate")["denominator"]["value"] == 1
    assert metric(metrics(client, "7d"), "zero_result_search_rate")["denominator"]["value"] == 0
    assert metric(metrics(client, "7d"), "zero_result_search_rate")["window"] == "Last 7 days"
    assert metrics(client, "bogus")["window"] == "all"


def test_ai_spend_shows_calls_tokens_cost_and_budget_left(make_client):
    fake = PaidFake(unspsc=code("43211708"), worst="0.05", usage=(20, 10))   # $0.04 a call
    client = make_client(provider_factory=lambda: fake)
    catalog_id = upload(client, [make_row(i, unspsc_code="43211500", description=f"Wireless mouse {i}")
                                 for i in (1, 2)]).json()["catalog_id"]
    empty = metrics(client)["ai_spend"]
    assert (empty["calls"], empty["estimated_cost_usd"], empty["budget"]["remaining_usd"]) == (0, "0.000000",
                                                                                               "0.500000")
    generate(client, catalog_id, kinds=["unspsc"], confirm_max_cost_usd="1.00")
    spend = metrics(client)["ai_spend"]
    assert (spend["calls"], spend["input_tokens"], spend["output_tokens"]) == (2, 40, 20)
    assert spend["estimated_cost_usd"] == "0.080000"
    assert spend["budget"] == {"budget_usd": "0.500000", "spent_usd": "0.080000", "remaining_usd": "0.420000"}
    assert spend["outcomes"] == {"ok": 2}
    assert spend["by_model"][0]["calls"] == 2
    assert spend["prices_checked_on"]


def test_demo_label_when_data_comes_from_the_samples_or_own_clicks(client, monkeypatch):
    assert metrics(client)["data_source"]["label"] == "Demo data, not real usage"        # own clicks
    monkeypatch.setenv("BUYREADY_REAL_USAGE", "1")
    assert metrics(client)["data_source"] == {"demo": False, "label": None, "reasons": []}

    client.post("/api/catalogs", files={"file": ("s.csv", SAMPLE.read_bytes(), "text/csv")}, data={"name": "Demo"})
    source = metrics(client)["data_source"]
    assert source["demo"] is True and source["label"] == "Demo data, not real usage"
    assert "data/sample_catalog.csv" in source["reasons"][0]


# --- eval-based metrics (F7) ---------------------------------------------------------------------


def _eval_results(split="test", provider="baseline"):
    return {"runs": [{
        "split": split, "provider": provider, "model": "keyword-baseline-v2", "items": 119,
        "run_at": "2027-01-01T10:00:00+00:00", "commit": "abc1234",
        "rules": {"price_outlier": {"severity": "warning", "flagged": 10, "fp": 6, "near_misses": 7,
                                    "near_misses_flagged": 4},
                  "required_blank": {"severity": "error", "flagged": 4, "fp": 0, "near_misses": 0,
                                     "near_misses_flagged": 0}},
        "unspsc": {"with_code": 13, "no_code_fits": 8, "top1_8digit": {"correct": 9, "of": 13},
                   "top1_6digit": {"correct": 10, "of": 13}, "no_match_when_code_fits": {"count": 3},
                   "no_match_correct": {"correct": 6}, "code_when_none": {"count": 2},
                   "wrong_code": {"count": 0}, "overall_correct": {"correct": 15, "of": 21}},
    }]}


def test_eval_metrics_come_from_the_held_out_run_and_are_labelled_synthetic(client, monkeypatch):
    from app import evals
    monkeypatch.setattr(evals, "load_results", lambda *a: _eval_results())
    body = metrics(client)
    accuracy = metric(body, "unspsc_suggestion_accuracy")
    assert accuracy["kind"] == "ratio" and accuracy["eval_label"] == "Synthetic eval set"
    assert (accuracy["numerator"]["value"], accuracy["denominator"]["value"]) == (9, 13)
    assert "held-out test set" in accuracy["window"] and "abc1234" in accuracy["window"]
    assert "synthetic" in accuracy["source"]
    assert {"measure": "Right 6-digit class", "baseline": "77% (10 of 13)"} in accuracy["breakdown"]
    offline = metric(body, "false_flag_rate_offline")
    assert (offline["numerator"]["value"], offline["denominator"]["value"]) == (6, 10)  # warning rules only
    assert offline["eval_label"] == "Synthetic eval set"
    assert [r["rule"] for r in offline["breakdown"]] == ["price_outlier"]


def test_an_llm_test_run_is_shown_beside_the_baseline(client, monkeypatch):
    from app import evals
    results = _eval_results()
    llm = {**results["runs"][0], "provider": "claude", "model": "claude-haiku-5-5", "commit": "def5678",
           "llm_calls": {"calls": 21, "charged_usd": "0.004200", "outcomes": {"ok": 21}},
           "unspsc": {**results["runs"][0]["unspsc"], "top1_8digit": {"correct": 12, "of": 13},
                      "no_match_correct": {"correct": 6}}}
    results["runs"].append(llm)
    for run in results["runs"]:
        run["unspsc"].setdefault("wrong_code", {"count": 0})
        run["unspsc"].setdefault("overall_correct", {"correct": 15, "of": 21})
    monkeypatch.setattr(evals, "load_results", lambda *a: results)
    accuracy = metric(metrics(client), "unspsc_suggestion_accuracy")
    assert accuracy["wide"] is True and accuracy["eval_label"] == "Synthetic eval set"
    assert accuracy["display"] == "69% baseline · 92% claude-haiku-5-5"
    first = accuracy["breakdown"][0]
    assert first == {"measure": "Right 8-digit code", "baseline": "69% (9 of 13)", "claude-haiku-5-5": "92% (12 of 13)"}
    rows = {r["measure"]: r for r in accuracy["breakdown"]}
    assert rows["Cost per correct answer"]["claude-haiku-5-5"] == "$0.000280"   # 0.0042 / 15
    assert rows["Beats the baseline on both (PRD target)"]["claude-haiku-5-5"] == "no"  # 6/8 ties 6/8
    assert "def5678" in accuracy["window"]


@pytest.mark.parametrize("results", [{"runs": []}, _eval_results(split="tuning"), _eval_results(provider="claude")])
def test_eval_metrics_say_no_data_until_a_baseline_test_run_exists(client, monkeypatch, results):
    from app import evals
    monkeypatch.setattr(evals, "load_results", lambda *a: results)
    body = metrics(client)
    for metric_id in ("unspsc_suggestion_accuracy", "false_flag_rate_offline"):
        m = metric(body, metric_id)
        assert m["kind"] == "planned" and m["value"] is None and m["display"].startswith("no data yet")


def test_an_eval_catalog_upload_counts_as_demo_data(client, monkeypatch):
    monkeypatch.setenv("BUYREADY_REAL_USAGE", "1")
    content = (Path(__file__).resolve().parents[2] / "data" / "eval" / "tuning.csv").read_bytes()
    assert upload(client, content=content).status_code == 201
    assert metrics(client)["data_source"]["demo"] is True
