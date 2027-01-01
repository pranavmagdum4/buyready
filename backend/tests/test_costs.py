"""LLM cost guard: confirmation, per-call cost records, the total budget. All providers are fakes."""

from decimal import Decimal

import pytest

from app import costs

from fakes import FakeProvider, PaidFake, code, fails, fails_billed, times_out
from helpers import generate, make_row, queue, upload


def rows(n):
    return [make_row(i, unspsc_code="43211500", description=f"Wireless optical mouse, model {i}, three buttons")
            for i in range(1, n + 1)]


def setup(make_client, provider, n=3):
    client = make_client(provider_factory=lambda: provider)
    catalog_id = upload(client, rows(n)).json()["catalog_id"]
    return client, catalog_id


def preview(client, catalog_id, **body):
    return client.post(f"/api/catalogs/{catalog_id}/suggestions/preview", json=body or None).json()


def calls(client):
    with client.app.state.db.connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM llm_calls ORDER BY id")]


@pytest.fixture(autouse=True)
def budget(monkeypatch):
    monkeypatch.setenv("LLM_BUDGET_USD", "10")


# --- confirmation ------------------------------------------------------------------------


def test_paid_run_needs_confirmation_and_shows_count_model_and_cost(make_client):
    fake = PaidFake(unspsc=code("43211708"), worst="0.05")
    client, catalog_id = setup(make_client, fake)
    response = generate(client, catalog_id)
    assert response.status_code == 428
    shown = response.json()["detail"]["preview"]
    assert shown["items_to_request"] == 3 and shown["model"] == "fake-model-1"
    assert shown["estimated_max_cost_usd"] == "0.150000"
    assert shown["requires_confirmation"] is True and shown["prices_checked_on"] == costs.PRICES_CHECKED_ON
    assert fake.calls == [] and calls(client) == []
    assert queue(client, catalog_id, status="all")["suggestions"] == []


def test_preview_is_read_only_and_matches_the_run(make_client):
    fake = PaidFake(unspsc=code("43211708"), worst="0.05")
    client, catalog_id = setup(make_client, fake)
    shown = preview(client, catalog_id)
    assert preview(client, catalog_id) == shown and fake.calls == []
    result = generate(client, catalog_id, confirm_max_cost_usd=shown["estimated_max_cost_usd"]).json()
    assert result["requested"] == 3 and result["created"]["pending"] == 3


def test_paid_runs_default_to_ten_items(make_client):
    fake = PaidFake(unspsc=code("43211708"), worst="0.01")
    client, catalog_id = setup(make_client, fake, n=12)
    shown = preview(client, catalog_id)
    assert (shown["items_to_request"], shown["limit"], shown["over_limit"]) == (10, 10, 2)
    assert shown["estimated_max_cost_usd"] == "0.100000"
    result = generate(client, catalog_id, confirm_max_cost_usd="0.10").json()
    assert result["requested"] == 10 and result["not_run_over_limit"] == 2
    assert len(fake.calls) == 10


def test_free_baseline_runs_without_confirmation(client):
    catalog_id = upload(client, rows(12)).json()["catalog_id"]
    shown = preview(client, catalog_id)
    assert shown["requires_confirmation"] is False and shown["estimated_max_cost_usd"] == "0.000000"
    assert shown["limit"] == 100
    result = generate(client, catalog_id)
    assert result.status_code == 200 and result.json()["requested"] == 12
    assert calls(client) == []  # free calls don't touch the budget


@pytest.mark.parametrize("confirmed", ["0.01", "abc", "NaN", "Infinity"])
def test_confirmation_below_the_estimate_or_unreadable_runs_nothing(make_client, confirmed):
    fake = PaidFake(unspsc=code("43211708"), worst="0.05")
    client, catalog_id = setup(make_client, fake)
    response = generate(client, catalog_id, confirm_max_cost_usd=confirmed)
    assert response.status_code == 428
    assert fake.calls == [] and calls(client) == []


# --- recording ---------------------------------------------------------------------------


def test_every_paid_call_records_tokens_and_cost(make_client):
    fake = PaidFake(unspsc=code("43211708"), worst="0.05", usage=(20, 10))  # 0.02 + 0.02 = $0.04 a call
    client, catalog_id = setup(make_client, fake)
    result = generate(client, catalog_id, confirm_max_cost_usd="0.15").json()
    recorded = calls(client)
    assert len(recorded) == 3
    for call in recorded:
        assert (call["input_tokens"], call["output_tokens"]) == (20, 10)
        assert call["estimated_cost_usd"] == "0.040000" and Decimal(call["counted_usd"]) == Decimal("0.04")
        assert call["worst_case_usd"] == "0.050000" and call["outcome"] == "ok" and call["model"] == "fake-model-1"
    assert result["run_cost_usd"] == "0.120000"
    assert result["spent_usd"] == "0.120000" and result["remaining_usd"] == "9.880000"


def test_failed_call_that_reports_usage_is_charged_its_usage_and_not_retried(make_client):
    fake = PaidFake(unspsc=fails_billed(usage=(30, 100)), worst="0.50")
    client, catalog_id = setup(make_client, fake, n=1)
    result = generate(client, catalog_id, confirm_max_cost_usd="0.50").json()
    assert "1000-token limit" in result["errors"][0]["message"]
    [call] = calls(client)
    assert call["outcome"] == "max_tokens" and call["billing"] == "usage"
    assert (call["input_tokens"], call["output_tokens"]) == (30, 100)
    assert Decimal(call["counted_usd"]) == Decimal("0.23")
    assert len(fake.calls) == 1  # no automatic retry


def test_timeout_is_charged_the_worst_case(make_client):
    fake = PaidFake(unspsc=times_out, worst="0.07")
    client, catalog_id = setup(make_client, fake, n=2)
    result = generate(client, catalog_id, confirm_max_cost_usd="0.14").json()
    assert len(result["errors"]) == 2
    recorded = calls(client)
    assert [c["outcome"] for c in recorded] == ["timeout", "timeout"]
    assert all(c["input_tokens"] is None and Decimal(c["counted_usd"]) == Decimal("0.07") for c in recorded)
    assert result["spent_usd"] == "0.140000"


def test_rejected_request_is_not_charged(make_client):
    fake = PaidFake(unspsc=fails("Claude authentication failed"), worst="0.07")
    client, catalog_id = setup(make_client, fake, n=1)
    generate(client, catalog_id, confirm_max_cost_usd="0.07")
    [call] = calls(client)
    assert call["billing"] == "none" and Decimal(call["counted_usd"]) == 0


def test_unexpected_exception_is_charged_the_worst_case(make_client):
    def crash(*_):
        raise RuntimeError("boom")
    client, catalog_id = setup(make_client, PaidFake(unspsc=crash, worst="0.03"), n=1)
    generate(client, catalog_id, confirm_max_cost_usd="0.03")
    assert Decimal(calls(client)[0]["counted_usd"]) == Decimal("0.03")


# --- budget -----------------------------------------------------------------------------


def test_run_stops_before_a_call_whose_worst_case_exceeds_what_is_left(make_client, monkeypatch):
    monkeypatch.setenv("LLM_BUDGET_USD", "0.25")
    fake = PaidFake(unspsc=code("43211708"), worst="0.10", usage=(20, 10))  # each call really costs $0.04
    client, catalog_id = setup(make_client, fake, n=6)
    result = generate(client, catalog_id, confirm_max_cost_usd="0.60").json()
    # Left before each call: 0.25, 0.21, 0.17, 0.13 (run), then 0.09 < 0.10 (stop).
    assert result["requested"] == 4 and len(fake.calls) == 4
    assert result["budget_stopped"] is True and result["not_run_budget"] == 2
    assert result["spent_usd"] == "0.160000" and result["remaining_usd"] == "0.090000"


def test_worst_case_exactly_equal_to_what_is_left_may_run(make_client, monkeypatch):
    monkeypatch.setenv("LLM_BUDGET_USD", "0.10")
    fake = PaidFake(unspsc=code("43211708"), worst="0.10", usage=(20, 10))
    client, catalog_id = setup(make_client, fake, n=1)
    assert generate(client, catalog_id, confirm_max_cost_usd="0.10").json()["requested"] == 1


def test_budget_is_saved_across_restarts(make_client, monkeypatch):
    monkeypatch.setenv("LLM_BUDGET_USD", "0.20")
    fake = PaidFake(unspsc=times_out, worst="0.08")
    client, catalog_id = setup(make_client, fake, n=2)
    generate(client, catalog_id, confirm_max_cost_usd="0.16")  # two timeouts: $0.16 charged

    restarted = make_client(provider_factory=lambda: PaidFake(unspsc=code("43211708"), worst="0.08"))
    shown = preview(restarted, catalog_id)
    assert shown["spent_usd"] == "0.160000" and shown["remaining_usd"] == "0.040000"
    assert shown["within_budget"] is False
    result = generate(restarted, catalog_id, confirm_max_cost_usd="0.16").json()
    assert result["requested"] == 0 and result["budget_stopped"] is True


def test_default_budget_is_fifty_cents(monkeypatch):
    monkeypatch.delenv("LLM_BUDGET_USD", raising=False)
    assert costs.budget_usd() == Decimal("0.50")


@pytest.mark.parametrize("raw", ["abc", "-1", "0", "NaN", "Infinity"])
def test_unreadable_budget_allows_nothing(make_client, monkeypatch, raw):
    monkeypatch.setenv("LLM_BUDGET_USD", raw)
    fake = PaidFake(unspsc=code("43211708"), worst="0.01")
    client, catalog_id = setup(make_client, fake, n=1)
    result = generate(client, catalog_id, confirm_max_cost_usd="0.01").json()
    assert result["requested"] == 0 and result["budget_stopped"] is True and fake.calls == []


def test_unpriced_model_is_refused_before_any_call(client, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "claude")
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-unknown-9")
    catalog_id = upload(client, rows(1)).json()["catalog_id"]
    for path in ("preview", "generate"):
        response = client.post(f"/api/catalogs/{catalog_id}/suggestions/{path}", json={})
        assert response.status_code == 503 and "No price configured" in response.json()["detail"]
    assert calls(client) == []


def test_free_fake_is_never_recorded(make_client):
    client, catalog_id = setup(make_client, FakeProvider(unspsc=code("43211708")))
    generate(client, catalog_id)
    assert calls(client) == []


def test_money_rounds_up():
    assert costs.money(Decimal("0.0000001")) == "0.000001"
    assert costs.cost_usd(costs.MODELS["claude-haiku-5-5"], 1, 1) == Decimal("6E-7")
