"""Guided buying (PRD F4) and buyer search (PRD F5).

- Search covers the active version of every catalog, buy-ready items only, with accepted fixes applied.
- Ranking: tier (1 contracted, 2 preferred supplier, 3 other), then text relevance, then the lower unit
  price; every result explains its place.
- Approval routing is computed here, on the server, with Decimal arithmetic. A line total exactly at the
  threshold is within policy; only a total above it needs approval. The browser sends an item ID, a
  quantity and the token of the item it saw: never a price, a total or a status.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.catalogs import Conflict, InvalidRequest, NotFound, _row_from_item
from app.config import ALL_COLUMNS, RuleConfig
from app.db import Database
from app.events import log_event, now_iso

DEFAULT_GLOBAL_THRESHOLD = Decimal("1000")
CENT = Decimal("0.01")
MAX_QUANTITY = 100_000
MAX_RESULTS = 50
MAX_QUERY = 200
# Field weights for text relevance: a word in the short name or a part number counts for more.
FIELD_WEIGHTS = {"supplier_part_id": 4, "manufacturer_part_id": 4, "short_name": 3, "description": 2,
                 "manufacturer": 1}
FIELD_LABELS = {"supplier_part_id": "supplier part ID", "manufacturer_part_id": "manufacturer part ID",
                "short_name": "short name", "description": "description", "manufacturer": "manufacturer"}
STOP_WORDS = frozenset({"a", "an", "and", "the", "of", "for", "with", "in", "to"})
TIER_LABELS = {1: "Contracted", 2: "Preferred supplier", 3: "Other"}
_TOKEN = re.compile(r"[a-z0-9]+(?:[-./][a-z0-9]+)*")
_CLASS = re.compile(r"^\d{6}$")


class Forbidden(Exception):
    pass


class StaleItem(Exception):
    """The item changed, or is no longer buy-ready or current, since the buyer saw it."""

    def __init__(self, message: str, code: str, current: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.current = current


# --- money ---------------------------------------------------------------------------------


def parse_amount(raw: Any) -> Decimal:
    """A positive amount with at most two decimal places, from a string or number. Never a float."""
    if isinstance(raw, bool) or not isinstance(raw, (str, int)):
        raise InvalidRequest("Amounts must be sent as a string such as \"1000.00\"")
    try:
        value = Decimal(str(raw).strip())
    except InvalidOperation:
        raise InvalidRequest(f"'{str(raw)[:20]}' is not an amount") from None
    if not value.is_finite() or value <= 0:
        raise InvalidRequest("Amount must be greater than zero")
    if value != value.quantize(CENT):
        raise InvalidRequest("Amount can have at most two decimal places")
    if value >= Decimal("1e12"):
        raise InvalidRequest("Amount is too large")
    return value.quantize(CENT)


def fmt(value: Decimal) -> str:
    return f"{value.quantize(CENT):,}"


# --- text matching -------------------------------------------------------------------------


def _normalise(word: str) -> str:
    """Lower-case singular form, so 'pens' matches 'pen' and 'boxes' matches 'box'."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("es") and word[-3] in "sxz":
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss") and word[-2].isalpha():
        return word[:-1]
    return word


def tokens(text: str) -> set[str]:
    found: set[str] = set()
    for token in _TOKEN.findall((text or "").lower()):
        found.add(_normalise(token))
        for part in re.split(r"[-./]", token):  # "anti-fog" also matches "fog"
            if part:
                found.add(_normalise(part))
    return found


def query_tokens(query: str) -> list[str]:
    ordered = []
    for token in _TOKEN.findall((query or "").lower()):
        token = _normalise(token)
        if token not in STOP_WORDS and token not in ordered:
            ordered.append(token)
    return ordered[:10]


# --- policy ----------------------------------------------------------------------------------


def _policy(conn: sqlite3.Connection) -> dict[str, Any]:
    preferred = {r["unspsc_class"]: r["supplier_id"] for r in conn.execute("SELECT * FROM preferred_suppliers")}
    thresholds = {r["scope"]: Decimal(r["amount"]) for r in conn.execute("SELECT * FROM spend_thresholds")}
    return {"preferred": preferred, "global": thresholds.pop("global", DEFAULT_GLOBAL_THRESHOLD),
            "per_class": thresholds}


def _class_of(code: str) -> str | None:
    return code[:6] if re.fullmatch(r"\d{8}", code or "") else None


def get_policy(db: Database, config: RuleConfig) -> dict[str, Any]:
    with db.connect() as conn:
        policy = _policy(conn)
        suppliers = {}
        for r in conn.execute(
                "SELECT DISTINCT i.supplier_id, i.supplier_name FROM items i"
                " JOIN catalogs c ON c.active_version_id = i.version_id ORDER BY i.supplier_id"):
            suppliers.setdefault(r["supplier_id"], r["supplier_name"])
    classes: dict[str, list[str]] = {}
    for code in sorted(config.accepted_unspsc):
        classes.setdefault(code[:6], []).append(config.unspsc_title(code))
    return {
        "preferred": [{"unspsc_class": k, "supplier_id": v, "supplier_name": suppliers.get(v)}
                      for k, v in sorted(policy["preferred"].items())],
        "thresholds": {"global": str(policy["global"]),
                       "per_class": [{"unspsc_class": k, "amount": str(v)} for k, v in sorted(policy["per_class"].items())]},
        "suppliers": [{"supplier_id": k, "supplier_name": v} for k, v in suppliers.items()],
        "classes": [{"unspsc_class": k, "examples": v[:3]} for k, v in classes.items()],
        "currency_note": "Thresholds are in each catalog's currency; all sample catalogs are USD.",
    }


def _require_owner(actor: str) -> None:
    if actor != "policy_owner":
        raise Forbidden("Only the procurement policy owner can change buying policy")


def _check_class(unspsc_class: str) -> str:
    if not _CLASS.match(unspsc_class or ""):
        raise InvalidRequest("A UNSPSC class is the first 6 digits of a code, for example 441217")
    return unspsc_class


def set_preferred(db: Database, unspsc_class: str, supplier_id: str, actor: str) -> dict[str, Any]:
    _require_owner(actor)
    _check_class(unspsc_class)
    supplier_id = (supplier_id or "").strip()
    with db.connect() as conn:
        known = {r[0].lower(): r[0] for r in conn.execute(
            "SELECT DISTINCT i.supplier_id FROM items i JOIN catalogs c ON c.active_version_id = i.version_id")}
        if supplier_id.lower() not in known:
            raise InvalidRequest(f"No active catalog has supplier '{supplier_id[:40]}'")
        supplier_id = known[supplier_id.lower()]
        before = _policy(conn)["preferred"].get(unspsc_class)
        conn.execute("INSERT INTO preferred_suppliers (unspsc_class, supplier_id, updated_at, updated_by)"
                     " VALUES (?, ?, ?, ?) ON CONFLICT (unspsc_class) DO UPDATE SET supplier_id = excluded.supplier_id,"
                     " updated_at = excluded.updated_at, updated_by = excluded.updated_by",
                     (unspsc_class, supplier_id, now_iso(), actor))
        log_event(conn, "policy_changed", actor, payload={"policy": "preferred_supplier", "unspsc_class": unspsc_class,
                                                          "before": before, "after": supplier_id})
    return {"unspsc_class": unspsc_class, "supplier_id": supplier_id}


def remove_preferred(db: Database, unspsc_class: str, actor: str) -> dict[str, Any]:
    _require_owner(actor)
    _check_class(unspsc_class)
    with db.connect() as conn:
        before = _policy(conn)["preferred"].get(unspsc_class)
        if before is None:
            raise NotFound(f"No preferred supplier is set for class {unspsc_class}")
        conn.execute("DELETE FROM preferred_suppliers WHERE unspsc_class = ?", (unspsc_class,))
        log_event(conn, "policy_changed", actor, payload={"policy": "preferred_supplier", "unspsc_class": unspsc_class,
                                                          "before": before, "after": None})
    return {"unspsc_class": unspsc_class, "supplier_id": None}


def set_threshold(db: Database, scope: str, amount: Any, actor: str) -> dict[str, Any]:
    _require_owner(actor)
    if scope != "global":
        _check_class(scope)
    value = parse_amount(amount)
    with db.connect() as conn:
        policy = _policy(conn)
        before = policy["global"] if scope == "global" else policy["per_class"].get(scope)
        conn.execute("INSERT INTO spend_thresholds (scope, amount, updated_at, updated_by) VALUES (?, ?, ?, ?)"
                     " ON CONFLICT (scope) DO UPDATE SET amount = excluded.amount, updated_at = excluded.updated_at,"
                     " updated_by = excluded.updated_by", (scope, str(value), now_iso(), actor))
        log_event(conn, "policy_changed", actor, payload={"policy": "spend_threshold", "scope": scope,
                                                          "before": str(before) if before is not None else None,
                                                          "after": str(value)})
    return {"scope": scope, "amount": str(value)}


def remove_threshold(db: Database, scope: str, actor: str) -> dict[str, Any]:
    _require_owner(actor)
    if scope == "global":
        raise InvalidRequest("The global threshold can be changed but not removed")
    _check_class(scope)
    with db.connect() as conn:
        before = _policy(conn)["per_class"].get(scope)
        if before is None:
            raise NotFound(f"No threshold override is set for class {scope}")
        conn.execute("DELETE FROM spend_thresholds WHERE scope = ?", (scope,))
        log_event(conn, "policy_changed", actor, payload={"policy": "spend_threshold", "scope": scope,
                                                          "before": str(before), "after": None})
    return {"scope": scope, "amount": None}


# --- buyable items -------------------------------------------------------------------------


def _buyable(conn: sqlite3.Connection, item_id: int | None = None) -> list[dict[str, Any]]:
    """Items in active versions, with current values (accepted fixes applied) and buy-ready status."""
    sql = ("SELECT i.*, c.id AS catalog_id, c.name AS catalog_name, v.currency,"
           " (SELECT COUNT(*) FROM issues s WHERE s.item_id = i.id AND s.status = 'open'"
           "  AND s.severity = 'error') AS open_errors"
           " FROM items i JOIN catalog_versions v ON v.id = i.version_id"
           " JOIN catalogs c ON c.active_version_id = v.id")
    params: tuple = ()
    if item_id is not None:
        sql += " WHERE i.id = ?"
        params = (item_id,)
    rows = conn.execute(sql + " ORDER BY c.id, i.line_number", params).fetchall()
    ids = [r["id"] for r in rows]
    corrections: dict[int, dict[str, str]] = {}
    if ids:
        marks = ",".join("?" for _ in ids)
        for c in conn.execute(f"SELECT item_id, field, value FROM corrections WHERE item_id IN ({marks})", ids):
            corrections.setdefault(c["item_id"], {})[c["field"]] = c["value"]
    items = []
    for r in rows:
        current = _row_from_item(r, corrections.get(r["id"]))
        items.append({"item_id": r["id"], "catalog_id": r["catalog_id"], "catalog_name": r["catalog_name"],
                      "version_id": r["version_id"], "currency": r["currency"], "buy_ready": r["open_errors"] == 0,
                      "open_errors": r["open_errors"], **current})
    return items


def item_token(item: dict[str, Any]) -> str:
    """Fingerprint of everything the buyer saw. It changes when any value, price included, changes."""
    seen = [item["item_id"], item["version_id"], *[item[c] for c in ALL_COLUMNS]]
    return hashlib.sha256(json.dumps(seen).encode()).hexdigest()[:20]


def _price(item: dict[str, Any]) -> Decimal:
    return Decimal(item["unit_price"])


def _flags(item: dict[str, Any], policy: dict[str, Any]) -> tuple[bool, bool, str | None, str | None]:
    unspsc_class = _class_of(item["unspsc_code"])
    preferred_supplier = policy["preferred"].get(unspsc_class) if unspsc_class else None
    is_preferred = bool(preferred_supplier) and preferred_supplier.lower() == item["supplier_id"].lower()
    return bool(item["contract_id"].strip()), is_preferred, unspsc_class, preferred_supplier


def _card(item: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    is_contracted, is_preferred, unspsc_class, preferred_supplier = _flags(item, policy)
    tier = 1 if is_contracted else 2 if is_preferred else 3
    badges = (["Contracted"] if is_contracted else []) + (["Preferred"] if is_preferred else [])
    return {
        "item_id": item["item_id"], "catalog_id": item["catalog_id"], "catalog_name": item["catalog_name"],
        "supplier_id": item["supplier_id"], "supplier_name": item["supplier_name"],
        "supplier_part_id": item["supplier_part_id"], "description": item["description"],
        "short_name": item["short_name"], "manufacturer": item["manufacturer"],
        "manufacturer_part_id": item["manufacturer_part_id"], "unit_price": str(_price(item)),
        "currency": item["currency"], "uom": item["uom"], "unspsc_code": item["unspsc_code"],
        "unspsc_class": unspsc_class, "contract_id": item["contract_id"] or None, "lead_time_days": item["lead_time_days"],
        "is_contracted": is_contracted, "is_preferred": is_preferred, "preferred_supplier_for_class": preferred_supplier,
        "tier": tier, "tier_label": TIER_LABELS[tier], "badges": badges, "item_token": item_token(item),
    }


def _tier_reason(card: dict[str, Any]) -> str:
    cls = card["unspsc_class"]
    if card["tier"] == 1:
        extra = f"; also the preferred supplier for class {cls}" if card["is_preferred"] else ""
        return f"Tier 1, contracted: contract {card['contract_id']}{extra}"
    if card["tier"] == 2:
        return f"Tier 2, preferred supplier for UNSPSC class {cls}; no contract on this item"
    if card["preferred_supplier_for_class"]:
        return (f"Tier 3: no contract, and the preferred supplier for class {cls} is "
                f"{card['preferred_supplier_for_class']}")
    return f"Tier 3: no contract, and no preferred supplier is set for class {cls}"


# --- search --------------------------------------------------------------------------------


def search(db: Database, query: str, actor: str) -> dict[str, Any]:
    query = (query or "").strip()[:MAX_QUERY]
    wanted = query_tokens(query)
    if not wanted:
        raise InvalidRequest("Type at least one word to search for")
    with db.connect() as conn:
        policy = _policy(conn)
        results = []
        for item in _buyable(conn):
            if not item["buy_ready"]:
                continue
            fields = {f: tokens(item[f]) for f in FIELD_WEIGHTS}
            matched: dict[str, str] = {}
            relevance = 0
            for word in wanted:
                hits = [f for f in FIELD_WEIGHTS if word in fields[f]]
                if not hits:
                    break
                best = max(hits, key=lambda f: FIELD_WEIGHTS[f])
                matched[word] = best
                relevance += FIELD_WEIGHTS[best]
            else:
                card = _card(item, policy)
                card["relevance"] = relevance
                card["matched"] = matched
                results.append(card)
        results.sort(key=lambda c: (c["tier"], -c["relevance"], Decimal(c["unit_price"]), c["supplier_id"],
                                    c["supplier_part_id"], c["item_id"]))
        for rank, card in enumerate(results, start=1):
            card["rank"] = rank
            matched = ", ".join(f"'{w}' in {FIELD_LABELS[f]}" for w, f in card["matched"].items())
            card["why"] = [_tier_reason(card),
                           f"Relevance {card['relevance']}: {matched}",
                           "Within the same tier and relevance, the lower unit price ranks first"]
        tiers = {label: sum(1 for c in results if c["tier"] == t) for t, label in TIER_LABELS.items()}
        log_event(conn, "search", actor, payload={"query": query, "result_count": len(results), "tiers": tiers})
    return {"query": query, "total": len(results), "tiers": tiers, "results": results[:MAX_RESULTS],
            "ranking": "Tier (contracted, then preferred supplier, then other), then text relevance, then lower "
                       "unit price. Only buy-ready items in active catalog versions are searched."}


# --- selection, approval preview and submission ------------------------------------------------


def _current(conn: sqlite3.Connection, item_id: int) -> dict[str, Any]:
    """The item as it is now, or a 404 / 409 explaining why it can't be bought."""
    found = _buyable(conn, item_id)
    if not found:
        exists = conn.execute("SELECT 1 FROM items WHERE id = ?", (item_id,)).fetchone()
        if exists is None:
            raise NotFound(f"Item {item_id} not found")
        raise StaleItem("This item's catalog has a newer version. Search again to see the current item.",
                        "superseded")
    item = found[0]
    if not item["buy_ready"]:
        raise StaleItem("This item is no longer buy-ready: it has an open error. Choose another item.",
                        "not_buy_ready")
    return item


def _quantity(raw: Any) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int) or not 1 <= raw <= MAX_QUANTITY:
        raise InvalidRequest(f"Quantity must be a whole number from 1 to {MAX_QUANTITY:,}")
    return raw


def decide(item: dict[str, Any], quantity: int, policy: dict[str, Any]) -> dict[str, Any]:
    """The approval routing decision. Pure: the same item, quantity and policy give the same answer."""
    unit_price = _price(item)
    line_total = (unit_price * quantity).quantize(CENT, rounding=ROUND_HALF_UP)
    unspsc_class = _class_of(item["unspsc_code"])
    if unspsc_class in policy["per_class"]:
        threshold, scope = policy["per_class"][unspsc_class], f"class:{unspsc_class}"
        where = f"the {fmt(threshold)} {item['currency']} threshold for UNSPSC class {unspsc_class}"
    else:
        threshold, scope = policy["global"], "global"
        where = f"the global {fmt(threshold)} {item['currency']} threshold"
    total = f"{fmt(line_total)} {item['currency']}"
    if line_total > threshold:
        status, reason = "needs_approval", f"Line total {total} is above {where}, so it needs approval"
    elif line_total == threshold:
        status, reason = "within_policy", f"Line total {total} equals {where}; at the threshold is within policy"
    else:
        status, reason = "within_policy", f"Line total {total} is within {where}"
    return {"unit_price": str(unit_price), "quantity": quantity, "line_total": str(line_total),
            "currency": item["currency"], "threshold": str(threshold), "threshold_scope": scope,
            "status": status, "reason": reason}


def _alternatives(conn: sqlite3.Connection, item: dict[str, Any], policy: dict[str, Any]) -> list[dict[str, Any]]:
    """Buy-ready items from the preferred supplier in the same class, when the chosen item isn't one.

    Items with the same 8-digit commodity code come first and, when there are any, are the only ones offered
    (a keyboard is in the same class as a mouse but is no substitute). Otherwise class items that share a word.
    """
    is_contracted, is_preferred, unspsc_class, preferred_supplier = _flags(item, policy)
    if is_preferred or not preferred_supplier:
        return []
    words = (tokens(item["description"]) | tokens(item["short_name"])) - STOP_WORDS
    same_code, same_class = [], []
    for other in _buyable(conn):
        if (other["buy_ready"] and other["item_id"] != item["item_id"]
                and other["supplier_id"].lower() == preferred_supplier.lower()
                and _class_of(other["unspsc_code"]) == unspsc_class):
            card = _card(other, policy)
            card["similarity"] = len(words & (tokens(other["description"]) | tokens(other["short_name"])))
            card["match"] = "same commodity code" if other["unspsc_code"] == item["unspsc_code"] else "same class"
            (same_code if card["match"] == "same commodity code" else same_class).append(card)
    options = same_code or [c for c in same_class if c["similarity"] > 0]
    options.sort(key=lambda c: (-c["similarity"], c["tier"], Decimal(c["unit_price"]), c["item_id"]))
    return options[:3]


def select(db: Database, item_id: int, actor: str, query: str | None = None, rank: int | None = None) -> dict[str, Any]:
    with db.connect() as conn:
        item = _current(conn, item_id)
        policy = _policy(conn)
        card = _card(item, policy)
        log_event(conn, "item_selected", actor, catalog_id=item["catalog_id"], version_id=item["version_id"],
                  item_id=item_id, payload={"is_preferred": card["is_preferred"], "is_contracted": card["is_contracted"],
                                            "tier": card["tier"], "query": (query or "")[:MAX_QUERY] or None,
                                            "rank": rank if isinstance(rank, int) else None})
        return {"item": card, "preferred_alternatives": _alternatives(conn, item, policy)}


def preview_request(db: Database, item_id: int, quantity: Any) -> dict[str, Any]:
    quantity = _quantity(quantity)
    with db.connect() as conn:
        item = _current(conn, item_id)
        policy = _policy(conn)
        return {"item": _card(item, policy), "decision": decide(item, quantity, policy),
                "preferred_alternatives": _alternatives(conn, item, policy)}


def submit_request(db: Database, item_id: int, quantity: Any, seen_token: str | None, actor: str) -> dict[str, Any]:
    """Recompute everything from the stored item and policy; nothing priced comes from the browser."""
    quantity = _quantity(quantity)
    with db.connect() as conn:
        item = _current(conn, item_id)
        policy = _policy(conn)
        card = _card(item, policy)
        if not seen_token or seen_token != card["item_token"]:
            current = {"item": card, "decision": decide(item, quantity, policy)}
            raise StaleItem("This item changed since you selected it. Check the current details and submit again.",
                            "changed", current)
        decision = decide(item, quantity, policy)
        cur = conn.execute(
            "INSERT INTO purchase_requests (created_at, actor_role, item_id, catalog_id, version_id, supplier_id,"
            " supplier_part_id, description, unit_price, quantity, line_total, currency, threshold, threshold_scope,"
            " status, is_preferred, is_contracted) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (now_iso(), actor, item_id, item["catalog_id"], item["version_id"], item["supplier_id"],
             item["supplier_part_id"], item["description"], decision["unit_price"], quantity, decision["line_total"],
             decision["currency"], decision["threshold"], decision["threshold_scope"], decision["status"],
             int(card["is_preferred"]), int(card["is_contracted"])))
        alternatives = _alternatives(conn, item, policy)
        log_event(conn, "request_submitted", actor, catalog_id=item["catalog_id"], version_id=item["version_id"],
                  item_id=item_id,
                  payload={"request_id": cur.lastrowid, "line_total": decision["line_total"],
                           "threshold": decision["threshold"], "threshold_scope": decision["threshold_scope"],
                           "status": decision["status"], "currency": decision["currency"],
                           "is_preferred": card["is_preferred"], "is_contracted": card["is_contracted"],
                           "preferred_alternative_available": bool(alternatives)})
        return {"request_id": cur.lastrowid, "item": card, "decision": decision}


def list_requests(db: Database) -> list[dict[str, Any]]:
    with db.connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM purchase_requests ORDER BY id DESC LIMIT 50")]
