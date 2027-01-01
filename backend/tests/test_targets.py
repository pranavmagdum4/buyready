"""Targeted runs (ask about named lines only) and stopping a run on an error that would repeat."""

import pytest
from fakes import FakeProvider, PaidFake, code, text
from helpers import make_row, upload

from app.providers import ProviderError


@pytest.fixture(autouse=True)
def budget(monkeypatch):
    monkeypatch.setenv("LLM_BUDGET_USD", "10")


def rows():
    # Lines 2-4 need a UNSPSC code, lines 5-6 a readable description, line 7 is clean.
    return [make_row(i, unspsc_code="43211500", description=f"Wireless optical mouse, model {i}") for i in (1, 2, 3)] + \
        [make_row(i, description=f"PEN BALLPT BLK MED {i}/PK", uom="PK") for i in (4, 5)] + [make_row(6)]


def setup(make_client, provider):
    client = make_client(provider_factory=lambda: provider)
    return client, upload(client, rows()).json()["catalog_id"]


def post(client, catalog_id, action, **body):
    return client.post(f"/api/catalogs/{catalog_id}/suggestions/{action}", json=body)


TARGETS = [{"line_number": 2, "kind": "unspsc"}, {"line_number": 6, "kind": "description"}]


def test_a_targeted_run_asks_about_the_named_lines_only(make_client):
    fake = FakeProvider(unspsc=code("43211708"), description=text("Pen, ballpoint, black, medium, pack of 5"))
    client, catalog_id = setup(make_client, fake)
    preview = post(client, catalog_id, "preview", targets=TARGETS).json()
    assert preview["items_to_request"] == 2
    assert preview["selected"] == [{"line_number": 2, "kind": "unspsc", "action": "request"},
                                   {"line_number": 6, "kind": "description", "action": "request"}]
    summary = post(client, catalog_id, "generate", targets=TARGETS).json()
    assert summary["requested"] == 2
    assert fake.calls == [("unspsc", "Wireless optical mouse, model 1"), ("description", "PEN BALLPT BLK MED 5/PK")]


def test_a_targeted_paid_run_estimates_and_confirms_only_those_lines(make_client):
    client, catalog_id = setup(make_client, PaidFake(unspsc=code("43211708"), worst="0.10"))
    assert post(client, catalog_id, "preview", targets=TARGETS[:1]).json()["estimated_max_cost_usd"] == "0.100000"
    assert post(client, catalog_id, "generate", targets=TARGETS[:1]).status_code == 428
    summary = post(client, catalog_id, "generate", targets=TARGETS[:1], confirm_max_cost_usd="0.10").json()
    assert summary["requested"] == 1


@pytest.mark.parametrize("targets, message", [
    ([{"line_number": 7, "kind": "unspsc"}], "line 7 (unspsc)"),           # clean line
    ([{"line_number": 2, "kind": "description"}], "line 2 (description)"),  # flagged, but for the other kind
    ([{"line_number": 99, "kind": "unspsc"}], "line 99"),
])
def test_lines_not_flagged_for_that_kind_are_refused_and_nothing_runs(make_client, targets, message):
    fake = FakeProvider(unspsc=code("43211708"))
    client, catalog_id = setup(make_client, fake)
    for action in ("preview", "generate"):
        response = post(client, catalog_id, action, targets=targets)
        assert response.status_code == 400 and message in response.json()["detail"]
    assert fake.calls == []


@pytest.mark.parametrize("targets", [
    [{"line_number": 2, "kind": "colour"}],
    [{"line_number": 2, "kind": "unspsc"}, {"line_number": 2, "kind": "unspsc"}],
    [{"line_number": "2", "kind": "unspsc"}],
    [],
])
def test_malformed_targets_are_refused(make_client, targets):
    fake = FakeProvider()
    client, catalog_id = setup(make_client, fake)
    assert post(client, catalog_id, "generate", targets=targets).status_code in (400, 422)
    assert fake.calls == []


def fatal(message="Claude authentication failed", outcome="auth_error"):
    def _raise(*_):
        raise ProviderError(message, outcome=outcome, fatal=True)
    return _raise


def test_a_fatal_error_stops_the_run_after_the_first_call(make_client):
    fake = PaidFake(unspsc=fatal(), worst="0.10")
    client, catalog_id = setup(make_client, fake)
    summary = post(client, catalog_id, "generate", kinds=["unspsc"], confirm_max_cost_usd="1").json()
    assert len(fake.calls) == 1
    assert (summary["requested"], summary["not_run_after_error"]) == (1, 2)
    assert summary["stopped_on_error"] == "Claude authentication failed"
    with client.app.state.db.connect() as conn:
        calls = [dict(r) for r in conn.execute("SELECT outcome, counted_usd FROM llm_calls")]
    assert calls == [{"outcome": "auth_error", "counted_usd": "0"}]       # rejected before processing: no charge


def test_a_non_fatal_error_does_not_stop_the_run(make_client):
    def flaky(item, _options):
        if item.description.endswith("1"):
            raise ProviderError("Claude API error 500")
        return code("43211708")()
    fake = PaidFake(unspsc=flaky, worst="0.10")
    client, catalog_id = setup(make_client, fake)
    summary = post(client, catalog_id, "generate", kinds=["unspsc"], confirm_max_cost_usd="1").json()
    assert len(fake.calls) == 3 and summary["stopped_on_error"] is None
    assert summary["created"]["pending"] == 2
