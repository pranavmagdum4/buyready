"""Guided buying and search (PRD F4, F5): policy, search scope, ranking, approval routing, tampering, stale items."""

import pytest
from fakes import FakeProvider, code, text
from helpers import events, generate, make_row, queue, reupload, upload

OWNER = {"X-Actor-Role": "policy_owner"}
BUYER = {"X-Actor-Role": "employee_buyer"}


def pen(n, supplier="S1", **kw):
    return make_row(n, supplier_id=supplier, supplier_name=f"Supplier {supplier}", supplier_part_id=f"{supplier}-{n}",
                    manufacturer_part_id=f"M-{supplier}-{n}", **kw)


def search(client, q):
    response = client.get("/api/search", params={"q": q}, headers=BUYER)
    assert response.status_code == 200, response.text
    return response.json()


def parts(body):
    return [r["supplier_part_id"] for r in body["results"]]


def set_preferred(client, unspsc_class, supplier):
    return client.put(f"/api/policies/preferred/{unspsc_class}", json={"supplier_id": supplier}, headers=OWNER)


def set_threshold(client, scope, amount):
    return client.put(f"/api/policies/thresholds/{scope}", json={"amount": amount}, headers=OWNER)


def item_id(client, part, q="pen"):
    return next(r for r in search(client, q)["results"] if r["supplier_part_id"] == part)


def preview(client, iid, qty):
    return client.post("/api/requests/preview", json={"item_id": iid, "quantity": qty})


def submit(client, card, qty, **extra):
    return client.post("/api/requests", json={"item_id": card["item_id"], "quantity": qty,
                                              "item_token": card["item_token"], **extra}, headers=BUYER)


# --- policy (F4) -------------------------------------------------------------------


def test_only_the_policy_owner_can_change_policy(client):
    upload(client, [pen(1)])
    for role in ("employee_buyer", "supplier_catalog_manager"):
        h = {"X-Actor-Role": role}
        assert client.put("/api/policies/preferred/441217", json={"supplier_id": "S1"}, headers=h).status_code == 403
        assert client.put("/api/policies/thresholds/global", json={"amount": "5"}, headers=h).status_code == 403
    assert client.get("/api/policies").json()["preferred"] == []
    assert client.get("/api/policies").json()["thresholds"]["global"] == "1000"


def test_preferred_supplier_is_validated_and_logged(client):
    upload(client, [pen(1, "S1"), pen(2, "S2")])
    assert set_preferred(client, "4412", "S1").status_code == 400          # not 6 digits
    assert set_preferred(client, "44121704", "S1").status_code == 400      # a code, not a class
    assert set_preferred(client, "441217", "NOPE").status_code == 400      # no active catalog has it
    assert set_preferred(client, "441217", "s1").json() == {"unspsc_class": "441217", "supplier_id": "S1"}
    assert set_preferred(client, "441217", "S2").status_code == 200
    changed = events(client, "policy_changed")
    assert [(e["payload"]["before"], e["payload"]["after"]) for e in changed] == [(None, "S1"), ("S1", "S2")]
    assert all(e["actor_role"] == "policy_owner" for e in changed)
    assert client.delete("/api/policies/preferred/441217", headers=OWNER).status_code == 200
    assert client.delete("/api/policies/preferred/441217", headers=OWNER).status_code == 404


@pytest.mark.parametrize("amount", ["0", "-5", "abc", "1.001", "NaN", "Infinity", "", "1e13"])
def test_bad_threshold_amounts_are_refused(client, amount):
    assert set_threshold(client, "global", amount).status_code == 400
    assert client.get("/api/policies").json()["thresholds"]["global"] == "1000"


def test_thresholds_are_set_per_class_and_the_global_one_cannot_be_removed(client):
    assert set_threshold(client, "global", "500").json() == {"scope": "global", "amount": "500.00"}
    assert set_threshold(client, "441217", 200).json() == {"scope": "441217", "amount": "200.00"}
    assert set_threshold(client, "4412", "200").status_code == 400
    assert client.delete("/api/policies/thresholds/global", headers=OWNER).status_code == 400
    policy = client.get("/api/policies").json()["thresholds"]
    assert policy == {"global": "500.00", "per_class": [{"unspsc_class": "441217", "amount": "200.00"}]}
    assert client.delete("/api/policies/thresholds/441217", headers=OWNER).status_code == 200


# --- search scope (F5) -----------------------------------------------------------------


def test_search_covers_only_buy_ready_items_in_active_versions(client):
    c1 = upload(client, [pen(1), pen(2, unit_price="")], name="A").json()["catalog_id"]     # item 2: blank price
    upload(client, [pen(3, "S2")], name="B")
    assert sorted(parts(search(client, "pen"))) == ["S1-1", "S2-3"]

    reupload(client, c1, [pen(4)])                                                          # v2 drops item 1
    assert sorted(parts(search(client, "pen"))) == ["S1-4", "S2-3"]


def test_search_uses_accepted_fixes(make_client):
    provider = FakeProvider(unspsc=code("43211708", 0.9), description=text("Mouse, wireless, optical, black"))
    client = make_client(provider_factory=lambda: provider)
    catalog_id = upload(client, [make_row(1, description="Wireless optical mouse, black", unspsc_code="43211500")]
                        ).json()["catalog_id"]
    assert search(client, "mouse")["total"] == 0                     # unaccepted UNSPSC code: an error
    generate(client, catalog_id)
    s = next(s for s in queue(client, catalog_id)["suggestions"] if s["kind"] == "unspsc")
    assert search(client, "mouse")["total"] == 0                     # a suggestion alone changes nothing
    client.post(f"/api/suggestions/{s['id']}/accept")
    result = search(client, "mouse")["results"]
    assert [r["unspsc_code"] for r in result] == ["43211708"]


def test_search_matches_every_word_plurals_and_part_numbers(client):
    upload(client, [pen(1, description="Ballpoint pen, blue ink, anti-slip grip"),
                    pen(2, description="Gel pen, black ink"),
                    make_row(3, supplier_part_id="ZX-900", description="Copy paper, letter, white",
                             unspsc_code="14111507", unit_price="5.00")])
    assert parts(search(client, "pens blue")) == ["S1-1"]
    assert parts(search(client, "slip")) == ["S1-1"]                 # hyphen parts match
    assert parts(search(client, "zx-900")) == ["ZX-900"]
    assert search(client, "pen stapler")["total"] == 0
    assert client.get("/api/search", params={"q": "  the "}).status_code == 400


def test_every_search_is_logged_with_its_result_count(client):
    upload(client, [pen(1)])
    search(client, "pen")
    search(client, "unicorn")
    logged = [(e["payload"]["query"], e["payload"]["result_count"]) for e in events(client, "search")]
    assert logged == [("pen", 1), ("unicorn", 0)]


# --- ranking ------------------------------------------------------------------------------


def ranking_catalogs(client):
    upload(client, [pen(1, "OTHER", unit_price="0.50"),                                   # cheapest, tier 3
                    pen(2, "PREF", unit_price="0.90"),                                    # tier 2
                    pen(3, "CON", unit_price="1.40", contract_id="CT-1"),                 # tier 1
                    pen(4, "CON", unit_price="1.10", contract_id="CT-1"),                 # tier 1, cheaper
                    pen(5, "OTHER", unit_price="0.70", short_name="Blue pen"),            # tier 3, higher relevance
                    ])
    set_preferred(client, "441217", "PREF")


def test_ranking_is_contracted_then_preferred_then_relevance_then_price(client):
    ranking_catalogs(client)
    body = search(client, "blue pen")
    assert parts(body) == ["CON-4", "CON-3", "PREF-2", "OTHER-5", "OTHER-1"]
    assert [r["tier"] for r in body["results"]] == [1, 1, 2, 3, 3]
    assert body["results"][3]["relevance"] > body["results"][4]["relevance"]
    assert body["tiers"] == {"Contracted": 2, "Preferred supplier": 1, "Other": 2}
    assert [r["rank"] for r in body["results"]] == [1, 2, 3, 4, 5]


def test_each_result_says_why_it_ranks_there(client):
    ranking_catalogs(client)
    by_part = {r["supplier_part_id"]: r for r in search(client, "blue pen")["results"]}
    assert by_part["CON-4"]["badges"] == ["Contracted"]
    assert "contract CT-1" in by_part["CON-4"]["why"][0]
    assert by_part["PREF-2"]["badges"] == ["Preferred"]
    assert "preferred supplier for UNSPSC class 441217" in by_part["PREF-2"]["why"][0]
    assert "the preferred supplier for class 441217 is PREF" in by_part["OTHER-1"]["why"][0]
    assert "'blue' in short name" in by_part["OTHER-5"]["why"][1]
    assert "'blue' in description" in by_part["OTHER-1"]["why"][1]


def test_contracted_and_preferred_item_gets_both_badges(client):
    upload(client, [pen(1, "PREF", contract_id="CT-9")])
    set_preferred(client, "441217", "PREF")
    result = search(client, "pen")["results"][0]
    assert (result["tier"], result["badges"]) == (1, ["Contracted", "Preferred"])
    assert "also the preferred supplier" in result["why"][0]


# --- selection and preferred alternatives ------------------------------------------------------


def test_selecting_a_non_preferred_item_offers_preferred_alternatives(client):
    ranking_catalogs(client)
    card = item_id(client, "OTHER-1")
    body = client.post(f"/api/items/{card['item_id']}/select", json={"query": "pen", "rank": 5}, headers=BUYER).json()
    assert [a["supplier_part_id"] for a in body["preferred_alternatives"]] == ["PREF-2"]
    selected = events(client, "item_selected")[-1]["payload"]
    assert selected == {"is_preferred": False, "is_contracted": False, "tier": 3, "query": "pen", "rank": 5}

    pref = item_id(client, "PREF-2")
    body = client.post(f"/api/items/{pref['item_id']}/select", headers=BUYER).json()
    assert body["preferred_alternatives"] == []
    assert events(client, "item_selected")[-1]["payload"]["is_preferred"] is True


def test_alternatives_prefer_the_same_commodity_code_then_similar_class_items(client):
    mouse = dict(unspsc_code="43211708", unit_price="12.00")
    upload(client, [make_row(1, supplier_id="OTHER", supplier_part_id="O-1", description="Wireless mouse", **mouse),
                    make_row(2, supplier_id="PREF", supplier_part_id="P-1", description="Optical mouse, wired", **mouse),
                    make_row(3, supplier_id="PREF", supplier_part_id="P-2", description="Wireless keyboard",
                             unspsc_code="43211706", unit_price="20.00"),
                    make_row(4, supplier_id="OTHER", supplier_part_id="O-2", description="Compact wireless keyboard",
                             unspsc_code="43211706", unit_price="20.00"),
                    make_row(5, supplier_id="PREF", supplier_part_id="P-3", description="Headset with microphone",
                             unspsc_code="43211719", unit_price="30.00"),
                    make_row(6, supplier_id="OTHER", supplier_part_id="O-3", description="Wireless scanner",
                             unspsc_code="43211711", unit_price="90.00")])
    set_preferred(client, "432117", "PREF")
    offered = lambda part, q: [a["supplier_part_id"] for a in client.post(
        f"/api/items/{item_id(client, part, q)['item_id']}/select", headers=BUYER).json()["preferred_alternatives"]]
    assert offered("O-1", "mouse") == ["P-1"]                     # same commodity only, though P-2 shares "wireless"
    assert offered("O-2", "keyboard") == ["P-2"]                  # same commodity only
    assert offered("O-3", "scanner") == ["P-2"]                   # no same code: class items sharing a word


def test_no_alternatives_when_no_preferred_supplier_is_set(client):
    upload(client, [pen(1, "A"), pen(2, "B")])
    card = item_id(client, "A-1")
    assert client.post(f"/api/items/{card['item_id']}/select", headers=BUYER).json()["preferred_alternatives"] == []


# --- approval routing ---------------------------------------------------------------------------


@pytest.mark.parametrize("qty,status", [(99, "within_policy"), (100, "within_policy"), (101, "needs_approval")])
def test_global_threshold_boundary(client, qty, status):
    upload(client, [pen(1, unit_price="10.00")])
    set_threshold(client, "global", "1000")
    decision = preview(client, item_id(client, "S1-1")["item_id"], qty).json()["decision"]
    assert decision["status"] == status
    assert decision["threshold_scope"] == "global"
    if qty == 100:
        assert decision["line_total"] == "1000.00"
        assert "at the threshold is within policy" in decision["reason"]


@pytest.mark.parametrize("qty,status", [(20, "within_policy"), (21, "needs_approval")])
def test_class_threshold_overrides_the_global_one(client, qty, status):
    upload(client, [pen(1, unit_price="10.00"),
                    make_row(2, description="Copy paper, letter", unspsc_code="14111507", unit_price="10.00")])
    set_threshold(client, "441217", "200")
    decision = preview(client, item_id(client, "S1-1")["item_id"], qty).json()["decision"]
    assert (decision["status"], decision["threshold_scope"], decision["threshold"]) == (status, "class:441217", "200.00")
    paper = preview(client, item_id(client, "P-002", "paper")["item_id"], qty).json()["decision"]
    assert (paper["status"], paper["threshold_scope"]) == ("within_policy", "global")


def test_money_uses_decimal_arithmetic_and_rounds_half_up_to_cents(client):
    upload(client, [pen(1, unit_price="0.10"), pen(2, unit_price="0.125")])
    set_threshold(client, "global", "0.30")
    d1 = preview(client, item_id(client, "S1-1")["item_id"], 3).json()["decision"]
    assert (d1["line_total"], d1["status"]) == ("0.30", "within_policy")     # float would give 0.30000000000000004
    d2 = preview(client, item_id(client, "S1-2")["item_id"], 3).json()["decision"]
    assert d2["line_total"] == "0.38"                                           # 0.375 rounds half up


@pytest.mark.parametrize("qty", [0, -1, 100_001, 1.5, "3", True])
def test_bad_quantities_are_refused(client, qty):
    upload(client, [pen(1)])
    card = item_id(client, "S1-1")
    assert preview(client, card["item_id"], qty).status_code in (400, 422)
    assert submit(client, card, qty).status_code in (400, 422)


# --- submission ---------------------------------------------------------------------------------


def test_submit_recalculates_on_the_server_and_ignores_tampered_fields(client):
    upload(client, [pen(1, unit_price="10.00")])
    set_threshold(client, "global", "1000")
    card = item_id(client, "S1-1")
    response = submit(client, card, 150, unit_price="0.01", line_total="1.50", status="within_policy",
                      threshold="999999")
    assert response.status_code == 201
    decision = response.json()["decision"]
    assert (decision["unit_price"], decision["line_total"], decision["status"]) == ("10.00", "1500.00",
                                                                                    "needs_approval")
    stored = client.get("/api/requests").json()[0]
    assert (stored["unit_price"], stored["line_total"], stored["status"], stored["threshold"]) == \
        ("10.00", "1500.00", "needs_approval", "1000.00")
    logged = events(client, "request_submitted")[0]["payload"]
    assert (logged["line_total"], logged["status"], logged["threshold_scope"]) == ("1500.00", "needs_approval",
                                                                                   "global")


def test_preview_matches_submission_and_is_not_stored(client):
    upload(client, [pen(1, unit_price="10.00")])
    card = item_id(client, "S1-1")
    shown = preview(client, card["item_id"], 7).json()["decision"]
    assert client.get("/api/requests").json() == []
    assert submit(client, card, 7).json()["decision"] == shown


def test_submit_without_or_with_a_wrong_token_is_409_with_current_details(client):
    upload(client, [pen(1, unit_price="10.00")])
    card = item_id(client, "S1-1")
    for token in (None, "0" * 20):
        response = client.post("/api/requests", json={"item_id": card["item_id"], "quantity": 2, "item_token": token})
        assert response.status_code == 409
        detail = response.json()["detail"]
        assert detail["code"] == "changed"
        assert detail["current"]["decision"]["line_total"] == "20.00"
    assert client.get("/api/requests").json() == []


def test_item_superseded_by_a_new_version_is_409(client):
    catalog_id = upload(client, [pen(1, unit_price="10.00")]).json()["catalog_id"]
    card = item_id(client, "S1-1")
    reupload(client, catalog_id, [pen(1, unit_price="12.00")])                 # price changed in v2
    response = submit(client, card, 1)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "superseded"
    assert "newer version" in response.json()["detail"]["message"]
    assert preview(client, card["item_id"], 1).status_code == 409
    assert search(client, "pen")["results"][0]["unit_price"] == "12.00"


def test_item_that_changed_in_the_same_version_is_409(make_client):
    provider = FakeProvider(description=text("Pen, ballpoint, black, medium, pack of 12"))
    client = make_client(provider_factory=lambda: provider)
    # A readability warning keeps the item buy-ready, so the buyer can see it before the fix is accepted.
    catalog_id = upload(client, [make_row(1, description="PEN BALLPT BLK MED 12/PK", unit_price="9.60")]
                        ).json()["catalog_id"]
    card = item_id(client, "P-001")
    generate(client, catalog_id)
    s = next(s for s in queue(client, catalog_id)["suggestions"] if s["kind"] == "description")
    assert client.post(f"/api/suggestions/{s['id']}/accept").status_code == 200
    response = submit(client, card, 1)
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "changed"
    assert detail["current"]["item"]["description"] == "Pen, ballpoint, black, medium, pack of 12"
    assert submit(client, detail["current"]["item"], 1).status_code == 201


def test_item_not_buy_ready_is_409(client):
    upload(client, [pen(1), pen(2, unit_price="")])
    with client.app.state.db.connect() as conn:
        blank = conn.execute("SELECT id FROM items WHERE supplier_part_id = 'S1-2'").fetchone()["id"]
    response = client.post("/api/requests", json={"item_id": blank, "quantity": 1, "item_token": "x"})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "not_buy_ready"

    card = item_id(client, "S1-1")
    with client.app.state.db.connect() as conn:                               # e.g. a rule re-run flags it
        conn.execute("INSERT INTO issues (version_id, item_id, issue_type, rule_code, severity, field, message,"
                     " fingerprint, status, created_at, updated_at)"
                     " SELECT i.version_id, i.id, 'missing_field', 'TEST', 'error', 'unit_price', 'x',"
                     " 'fp-test', 'open', 't', 't' FROM items i WHERE i.id = ?", (card["item_id"],))
    assert submit(client, card, 1).json()["detail"]["code"] == "not_buy_ready"


def test_unknown_item_is_404(client):
    assert client.post("/api/requests", json={"item_id": 999, "quantity": 1, "item_token": "x"}).status_code == 404
    assert client.post("/api/items/999/select").status_code == 404
