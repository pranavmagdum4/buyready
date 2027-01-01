"""Review decisions (US-3.3, US-3.4): accept, reject, 409s, whole-version re-run, original values, shown once."""

from fakes import FakeProvider, code, text
from helpers import (events, generate, issues, items_by_part, make_row, priced_rows, queue, reupload, review_rows,
                     upload)


def setup(make_client, provider=None, rows=None):
    provider = provider or FakeProvider(unspsc=code("43211708", 0.92),
                                        description=text("Pen, ballpoint, black, medium, pack of 12"))
    client = make_client(provider_factory=lambda: provider)
    catalog_id = upload(client, rows or review_rows()).json()["catalog_id"]
    generate(client, catalog_id)
    return client, catalog_id


def suggestion(client, catalog_id, kind):
    return next(s for s in queue(client, catalog_id, status="all")["suggestions"] if s["kind"] == kind)


def accept(client, sid):
    return client.post(f"/api/suggestions/{sid}/accept")


def db_rows(client, sql):
    with client.app.state.db.connect() as conn:
        return [dict(r) for r in conn.execute(sql)]


# --- accept ------------------------------------------------------------------------


def test_accept_applies_the_fix_keeps_the_original_and_reruns_rules(make_client):
    client, catalog_id = setup(make_client)
    s = suggestion(client, catalog_id, "unspsc")
    before = client.get(f"/api/catalogs/{catalog_id}").json()["buy_ready"]["buy_ready_items"]

    response = accept(client, s["id"])
    assert response.status_code == 200
    body = response.json()
    assert body["suggestion"]["status"] == "accepted"
    assert body["buy_ready"]["buy_ready_items"] == before + 1

    item = items_by_part(client, catalog_id)["P-001"]
    assert item["unspsc_code"] == "43211708"                          # current value
    assert item["original_values"] == {"unspsc_code": "43211500"}     # supplier's value kept
    assert item["buy_ready"] is True
    assert not [i for i in issues(client, catalog_id) if i["issue_type"] == "unspsc_not_accepted"]

    [event] = events(client, "suggestion_accepted")
    assert event["payload"]["buy_ready_before"] == before
    assert event["payload"]["buy_ready_after"] == before + 1
    assert event["payload"]["item_buy_ready_before"] is False and event["payload"]["item_buy_ready_after"] is True
    assert event["payload"]["provider"] == "fake" and event["payload"]["prompt_version"] == "fake-unspsc-v1"


def test_accepting_a_description_resolves_the_readability_warning(make_client):
    client, catalog_id = setup(make_client)
    accept(client, suggestion(client, catalog_id, "description")["id"])
    item = items_by_part(client, catalog_id)["P-002"]
    assert item["description"] == "Pen, ballpoint, black, medium, pack of 12"
    assert item["original_values"] == {"description": "PEN BALLPT BLK MED 12/PK"}
    assert not [i for i in issues(client, catalog_id) if i["rule_code"] == "description_hard_to_read"]


def test_accept_reruns_rules_on_the_whole_version(make_client):
    """A new code puts item X in the pen peer group, which makes another item's price an outlier."""
    rows = priced_rows([1.10, 1.20, 1.30, 9.00])            # 4 pens: too few peers for the outlier rule
    rows.append(make_row(5, description="Ballpoint pen, blue ink, fine point", unit_price="1.25",
                         unspsc_code="43211500"))           # X: a pen with a code off the list
    client, catalog_id = setup(make_client, FakeProvider(unspsc=code("44121704", 0.9)), rows)
    assert not [i for i in issues(client, catalog_id) if i["issue_type"] == "price_outlier"]

    accept(client, suggestion(client, catalog_id, "unspsc")["id"])

    [outlier] = [i for i in issues(client, catalog_id) if i["issue_type"] == "price_outlier"]
    assert outlier["supplier_part_id"] == "P-004"           # a different item from the one accepted


# --- refusals: 409 and nothing changes ----------------------------------------------


def snapshot(client, catalog_id):
    return (items_by_part(client, catalog_id), issues(client, catalog_id, status="all"),
            db_rows(client, "SELECT * FROM corrections"), db_rows(client, "SELECT id, status FROM suggestions"),
            len(client.get("/api/events").json()))


def test_accept_on_a_superseded_version_is_409(make_client):
    client, catalog_id = setup(make_client)
    old = suggestion(client, catalog_id, "unspsc")
    reupload(client, catalog_id, review_rows())
    before = snapshot(client, catalog_id)
    response = accept(client, old["id"])
    assert response.status_code == 409 and "superseded" in response.json()["detail"]
    assert client.post(f"/api/suggestions/{old['id']}/reject").status_code == 409
    assert snapshot(client, catalog_id) == before


def test_accept_after_the_value_changed_is_409(make_client):
    """Two providers suggest a code for the same item; once one is accepted, the other is stale."""
    client, catalog_id = setup(make_client, FakeProvider(unspsc=code("43211708", 0.9)))
    other = make_client(provider_factory=lambda: FakeProvider(unspsc=code("43211706", 0.7), model="fake-model-2"))
    generate(other, catalog_id)
    first, second = [s for s in queue(client, catalog_id)["suggestions"] if s["kind"] == "unspsc"]
    assert accept(client, first["id"]).status_code == 200

    stale = next(s for s in queue(client, catalog_id)["suggestions"] if s["id"] == second["id"])
    assert stale["stale"] is True
    before = snapshot(client, catalog_id)
    response = accept(client, second["id"])
    assert response.status_code == 409 and "has changed" in response.json()["detail"]
    assert snapshot(client, catalog_id) == before


def test_deciding_twice_is_409(make_client):
    client, catalog_id = setup(make_client)
    unspsc = suggestion(client, catalog_id, "unspsc")
    description = suggestion(client, catalog_id, "description")
    assert accept(client, unspsc["id"]).status_code == 200
    before = snapshot(client, catalog_id)
    assert accept(client, unspsc["id"]).status_code == 409
    assert client.post(f"/api/suggestions/{unspsc['id']}/reject").status_code == 409
    assert snapshot(client, catalog_id) == before

    assert client.post(f"/api/suggestions/{description['id']}/reject").status_code == 200
    assert client.post(f"/api/suggestions/{description['id']}/reject").status_code == 409
    assert accept(client, description["id"]).status_code == 409
    assert len(events(client, "suggestion_accepted")) == 1
    assert len(events(client, "suggestion_rejected")) == 1


def test_no_match_cannot_be_accepted_or_rejected(make_client):
    client, catalog_id = setup(make_client, FakeProvider())
    s = suggestion(client, catalog_id, "unspsc")
    assert s["status"] == "no_match"
    before = snapshot(client, catalog_id)
    assert accept(client, s["id"]).status_code == 409
    assert client.post(f"/api/suggestions/{s['id']}/reject").status_code == 409
    assert snapshot(client, catalog_id) == before


def test_unknown_suggestion_is_404(client):
    assert accept(client, 999).status_code == 404


def test_reject_changes_nothing_and_logs_the_reason(make_client):
    client, catalog_id = setup(make_client)
    items_before = items_by_part(client, catalog_id)
    s = suggestion(client, catalog_id, "unspsc")
    response = client.post(f"/api/suggestions/{s['id']}/reject", json={"reason": "It is a trackball, not a mouse"})
    assert response.json()["status"] == "rejected"
    assert items_by_part(client, catalog_id) == items_before
    [event] = events(client, "suggestion_rejected")
    assert event["payload"]["reason"] == "It is a trackball, not a mouse"


def test_reject_without_a_reason_is_allowed(make_client):
    client, catalog_id = setup(make_client)
    s = suggestion(client, catalog_id, "unspsc")
    assert client.post(f"/api/suggestions/{s['id']}/reject").status_code == 200


# --- queue ---------------------------------------------------------------------------


def test_queue_sorts_by_confidence_and_filters_by_kind(make_client):
    rows = review_rows() + [make_row(4, description="USB keyboard, wired, black", unspsc_code="43211500")]
    confidences = iter([0.4, 0.95])
    fake = FakeProvider(unspsc=lambda *_: code("43211706", next(confidences))(),
                        description=text("Pen, ballpoint, black, medium, pack of 12", 0.7))
    client, catalog_id = setup(make_client, fake, rows)
    desc = [s["confidence"] for s in queue(client, catalog_id)["suggestions"]]
    asc = [s["confidence"] for s in queue(client, catalog_id, sort="confidence_asc")["suggestions"]]
    assert desc == [0.95, 0.7, 0.4] and asc == [0.4, 0.7, 0.95]
    assert [s["low_confidence"] for s in queue(client, catalog_id)["suggestions"]] == [False, False, True]
    assert {s["kind"] for s in queue(client, catalog_id, kind="description")["suggestions"]} == {"description"}


def test_suggestion_shown_is_logged_once_per_suggestion(make_client):
    client, catalog_id = setup(make_client)
    ids = [s["id"] for s in queue(client, catalog_id)["suggestions"]]
    for _ in range(3):  # three page loads
        client.post("/api/suggestions/shown", json={"suggestion_ids": ids + ids + [999]})
    shown = events(client, "suggestion_shown")
    assert sorted(e["payload"]["suggestion_id"] for e in shown) == sorted(ids)


# --- the core principle ------------------------------------------------------------------


def test_nothing_applies_without_an_accept(make_client):
    fake = FakeProvider(unspsc=code("43211708", 0.9), description=text("Pen, ballpoint, black, medium, pack of 12"))
    rows = review_rows() + [make_row(4, description="USB keyboard, wired, black", unspsc_code="43211500"),
                            make_row(5, description="Cable tie thing", unspsc_code="43211500")]
    client, catalog_id = setup(make_client, fake, rows)
    uploaded = items_by_part(client, catalog_id)

    # Generating, viewing and rejecting change nothing.
    queue_items = queue(client, catalog_id)["suggestions"]
    client.post("/api/suggestions/shown", json={"suggestion_ids": [s["id"] for s in queue_items]})
    by_part = {s["item"]["supplier_part_id"] + s["kind"]: s for s in queue_items}
    client.post(f"/api/suggestions/{by_part['P-005unspsc']['id']}/reject")
    generate(client, catalog_id)
    assert items_by_part(client, catalog_id) == uploaded
    assert db_rows(client, "SELECT * FROM corrections") == []

    # Only the accepted ones apply, and each correction traces back to an accept.
    accept(client, by_part["P-001unspsc"]["id"])
    accept(client, by_part["P-002description"]["id"])
    reupload(client, catalog_id, rows)  # carries the two fixes over to version 2

    accepted_events = {e["payload"]["suggestion_id"] for e in events(client, "suggestion_accepted")}
    corrections = db_rows(client, "SELECT c.*, s.status FROM corrections c JOIN suggestions s ON s.id = c.suggestion_id")
    assert len(corrections) == 4  # two on version 1, two carried to version 2
    for c in corrections:
        assert c["status"] == "accepted"
        assert c["suggestion_id"] in accepted_events
    current = items_by_part(client, catalog_id)
    assert current["P-004"]["unspsc_code"] == "43211500"   # never accepted, never applied
    assert current["P-005"]["unspsc_code"] == "43211500"   # rejected
