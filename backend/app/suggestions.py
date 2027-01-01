"""AI suggestions and the review queue (PRD F3). The model suggests, code decides.

- Suggestions are generated only by an explicit action, never during upload.
- Provider calls happen outside any database transaction; each result is a short write of its own,
  so a slow or failing provider can't lock the database or lose data.
- Every provider answer is validated here, whatever the provider claims.
- Nothing changes an item except `accept`, which stores a correction and re-runs the rules on the
  whole version.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app import costs
from app.catalogs import Conflict, InvalidRequest, NotFound, _sync_issues, current_rows, version_stats
from app.config import RuleConfig
from app.db import Database
from app.events import log_event, now_iso
from app.providers import CodeOption, ItemContext, ProviderError, RawProposal, SuggestionProvider, Usage
from app.text_checks import preservation_problem

KINDS = ("unspsc", "description")
# Which open issue makes an item a target for each kind, and which field the suggestion replaces.
TARGETS = {
    "unspsc": {"issue_type": "unspsc_not_accepted", "field": "unspsc_code"},
    "description": {"rule_code": "description_hard_to_read", "field": "description"},
}
MAX_RATIONALE = 500
MAX_DESCRIPTION = 250
DEFAULT_LIMIT = 100       # free providers (the baseline)
PAID_DEFAULT_LIMIT = 10   # paid providers: a small run by default
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class ProviderUnavailable(Exception):
    """The provider could not be created (no key, unknown provider). Nothing was changed."""


@dataclass
class Checked:
    status: str                      # pending, no_match or invalid
    value: str | None = None
    label: str | None = None
    confidence: float | None = None
    rationale: str = ""
    invalid_reason: str | None = None


# --- generate ---------------------------------------------------------------


class ConfirmationRequired(Exception):
    """A paid run needs the caller to confirm the item count, model and maximum cost first."""

    def __init__(self, preview: dict[str, Any], message: str):
        super().__init__(message)
        self.preview = preview


_paid_run = threading.Lock()  # one paid run at a time, so two runs can't both pass the budget check


def _build(provider_factory: Callable[[], SuggestionProvider]) -> SuggestionProvider:
    try:
        return provider_factory()
    except ProviderError as exc:
        raise ProviderUnavailable(str(exc)) from None


def _plan(db: Database, provider: SuggestionProvider, catalog_id: int, config: RuleConfig,
          kinds: tuple[str, ...], limit: int | None, only: list[tuple[int, str]] | None = None) -> dict[str, Any]:
    """Work out what a run would do, without writing anything or calling the provider.

    only: specific (line number, kind) pairs to ask about. Each must be flagged for that kind in the
    active version; anything else is refused, so a targeted run never asks about more than was named.
    """
    options = [CodeOption(c, config.unspsc_title(c)) for c in sorted(config.accepted_unspsc)]
    list_hash = hashlib.sha256(json.dumps([[o.code, o.title] for o in options]).encode()).hexdigest()[:16]
    limit = limit or (PAID_DEFAULT_LIMIT if provider.paid else DEFAULT_LIMIT)
    with db.connect() as conn:
        catalog = conn.execute("SELECT * FROM catalogs WHERE id = ?", (catalog_id,)).fetchone()
        if catalog is None:
            raise NotFound(f"Catalog {catalog_id} not found")
        version_id = catalog["active_version_id"]
        targets = _targets(conn, version_id, kinds, provider, list_hash)
        if only is not None:
            available = {(t["line_number"], t["kind"]) for t in targets}
            missing = [pair for pair in only if pair not in available]
            if missing:
                raise InvalidRequest("Not flagged for that suggestion type in the active version: "
                                     + ", ".join(f"line {line} ({kind})" for line, kind in missing))
            targets = [t for t in targets if (t["line_number"], t["kind"]) in set(only)]
        for t in targets:
            t["action"], t["reuse_from"] = _dedupe(conn, catalog_id, version_id, t)
        budget = costs.budget_status(conn)
    requests = [t for t in targets if t["action"] == "request"]
    to_run, over_limit = requests[:limit], requests[limit:]
    estimate = sum((provider.worst_case_usd(t["kind"], t["context"], options) for t in to_run), Decimal(0))
    preview = {
        "catalog_id": catalog_id, "version_id": version_id, "provider": provider.name, "model": provider.model,
        "paid": provider.paid, "targets": len(targets), "items_to_request": len(to_run), "limit": limit,
        "over_limit": len(over_limit), "already_answered": len(targets) - len(requests),
        "estimated_max_cost_usd": costs.money(estimate), **budget,
        "within_budget": estimate <= Decimal(budget["remaining_usd"]),
        "requires_confirmation": provider.paid,
        "prices_checked_on": costs.PRICES_CHECKED_ON if provider.paid else None,
        "selected": [{"line_number": t["line_number"], "kind": t["kind"], "action": t["action"]} for t in targets]
        if only is not None else None,
    }
    return {"options": options, "targets": targets, "to_run": to_run, "over_limit": over_limit,
            "estimate": estimate, "preview": preview, "version_id": version_id}


def preview(db: Database, provider_factory: Callable[[], SuggestionProvider], catalog_id: int, config: RuleConfig,
            kinds: tuple[str, ...] = KINDS, limit: int | None = None,
            only: list[tuple[int, str]] | None = None) -> dict[str, Any]:
    return _plan(db, _build(provider_factory), catalog_id, config, kinds, limit, only)["preview"]


def generate(db: Database, provider_factory: Callable[[], SuggestionProvider], catalog_id: int,
             config: RuleConfig, actor: str, kinds: tuple[str, ...] = KINDS, limit: int | None = None,
             confirm_max_cost_usd: str | None = None, only: list[tuple[int, str]] | None = None) -> dict[str, Any]:
    provider = _build(provider_factory)
    if not provider.paid:
        return _run(db, provider, catalog_id, config, actor, kinds, limit, None, only)
    if not _paid_run.acquire(blocking=False):
        raise Conflict("Another paid suggestion run is in progress")
    try:
        return _run(db, provider, catalog_id, config, actor, kinds, limit, confirm_max_cost_usd, only)
    finally:
        _paid_run.release()


def _run(db: Database, provider: SuggestionProvider, catalog_id: int, config: RuleConfig, actor: str,
         kinds: tuple[str, ...], limit: int | None, confirm_max_cost_usd: str | None = None,
         only: list[tuple[int, str]] | None = None) -> dict[str, Any]:
    plan = _plan(db, provider, catalog_id, config, kinds, limit, only)
    preview_, version_id, options = plan["preview"], plan["version_id"], plan["options"]
    if provider.paid:
        # The caller must have seen and confirmed an estimate at least as high as this one.
        try:
            confirmed = Decimal(confirm_max_cost_usd) if confirm_max_cost_usd is not None else None
        except ArithmeticError:
            confirmed = None
        if confirmed is None or not confirmed.is_finite():
            raise ConfirmationRequired(preview_, "Confirm the item count, model and maximum cost before running")
        if plan["estimate"] > confirmed:
            raise ConfirmationRequired(preview_, "The estimate changed since it was confirmed; confirm again")

    summary: dict[str, Any] = {"catalog_id": catalog_id, "version_id": version_id, "provider": provider.name,
                               "model": provider.model, "paid": provider.paid, "targets": len(plan["targets"]),
                               "requested": 0, "created": {"pending": 0, "no_match": 0, "invalid": 0},
                               "reused": 0, "skipped": 0, "not_run_over_limit": len(plan["over_limit"]),
                               "not_run_budget": 0, "budget_stopped": False, "errors": [],
                               "stopped_on_error": None, "not_run_after_error": 0,
                               "estimated_max_cost_usd": preview_["estimated_max_cost_usd"]}
    run_cost = Decimal(0)
    for target in plan["targets"]:
        if target["action"] == "skip":
            summary["skipped"] += 1
        elif target["action"] == "reuse":
            with db.connect() as conn:
                _copy_answer(conn, catalog_id, version_id, target)
            summary["reused"] += 1

    for index, target in enumerate(plan["to_run"]):
        worst = provider.worst_case_usd(target["kind"], target["context"], options) if provider.paid else Decimal(0)
        if provider.paid:
            # Budget check before every call, from the stored total, so it holds across restarts.
            with db.connect() as conn:
                remaining = costs.budget_usd() - costs.spent_usd(conn)
            if worst > remaining:
                summary["budget_stopped"] = True
                summary["not_run_budget"] = len(plan["to_run"]) - index
                break

        summary["requested"] += 1
        try:
            if target["kind"] == "unspsc":
                raw = provider.suggest_unspsc(target["context"], options)
            else:
                raw = provider.clean_description(target["context"])
        except Exception as exc:  # ProviderError or anything unexpected: record it, keep going
            if isinstance(exc, ProviderError):
                message, usage, billing, outcome = str(exc), exc.usage, exc.billing, exc.outcome
            else:  # an unexpected failure may have happened after the request was sent
                message, usage, billing, outcome = f"Provider failed: {type(exc).__name__}", None, "worst_case", "error"
            with db.connect() as conn:
                if provider.paid:
                    run_cost += _record_call(conn, provider, catalog_id, target, outcome, usage, billing, worst,
                                             message)
                log_event(conn, "suggestion_error", actor, catalog_id=catalog_id, version_id=version_id,
                          item_id=target["item_id"], payload={"kind": target["kind"], "provider": provider.name,
                                                             "model": provider.model, "error": message,
                                                             "outcome": outcome})
            summary["errors"].append({"item_id": target["item_id"], "line_number": target["line_number"],
                                      "kind": target["kind"], "message": message, "outcome": outcome})
            if isinstance(exc, ProviderError) and exc.fatal:
                # Bad credentials, a malformed request or a rate limit: the next call would fail too.
                summary["stopped_on_error"] = message
                summary["not_run_after_error"] = len(plan["to_run"]) - index - 1
                break
            continue

        # Code decides: validate, then one short write.
        checked = _validate(target["kind"], raw, target["based_on_value"], config)
        with db.connect() as conn:
            if provider.paid:
                billing = "usage" if raw.usage is not None else "worst_case"
                run_cost += _record_call(conn, provider, catalog_id, target, "ok", raw.usage, billing, worst, None)
            sid = _insert(conn, catalog_id, version_id, target, checked, provider, raw)
            if checked.status == "invalid":
                log_event(conn, "suggestion_invalid", actor, catalog_id=catalog_id, version_id=version_id,
                          item_id=target["item_id"],
                          payload={"suggestion_id": sid, "kind": target["kind"], "provider": provider.name,
                                   "reason": checked.invalid_reason})
        summary["created"][checked.status] += 1

    if provider.paid:
        with db.connect() as conn:
            summary.update({"run_cost_usd": costs.money(run_cost), **costs.budget_status(conn)})
    return summary


def _record_call(conn: sqlite3.Connection, provider: SuggestionProvider, catalog_id: int, target: dict[str, Any],
                 outcome: str, usage: Usage | None, billing: str, worst: Decimal, error: str | None) -> Decimal:
    """Store one paid call and return what it charged to the budget."""
    estimated = provider.price(usage) if usage is not None else None
    if estimated is not None:
        counted = estimated
    elif billing == "worst_case":
        counted = worst  # a timeout may still be billed
    else:
        counted = Decimal(0)
    conn.execute(
        "INSERT INTO llm_calls (ts, catalog_id, item_id, kind, provider, model, served_model, outcome, billing,"
        " input_tokens, output_tokens, estimated_cost_usd, worst_case_usd, counted_usd, error)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (now_iso(), catalog_id, target["item_id"], target["kind"], provider.name, provider.model,
         usage.model if usage else None, outcome, billing if usage is None else "usage",
         usage.input_tokens if usage else None, usage.output_tokens if usage else None,
         costs.money(estimated) if estimated is not None else None, costs.money(worst), str(counted),
         (error or "")[:300] or None))
    return counted


def _prompt_version(provider: SuggestionProvider, kind: str) -> str:
    return provider.unspsc_prompt_version if kind == "unspsc" else provider.description_prompt_version


def _targets(conn: sqlite3.Connection, version_id: int, kinds: tuple[str, ...],
             provider: SuggestionProvider, list_hash: str) -> list[dict[str, Any]]:
    items, rows = current_rows(conn, version_id)
    by_id = {item["id"]: (item, row) for item, row in zip(items, rows)}
    targets = []
    for kind in kinds:
        spec = TARGETS[kind]
        column, value = ("issue_type", spec["issue_type"]) if "issue_type" in spec else ("rule_code", spec["rule_code"])
        item_ids = [r["item_id"] for r in conn.execute(
            f"SELECT DISTINCT s.item_id FROM issues s JOIN items i ON i.id = s.item_id"
            f" WHERE s.version_id = ? AND s.status = 'open' AND s.{column} = ? ORDER BY i.line_number",
            (version_id, value))]
        for item_id in item_ids:
            item, row = by_id[item_id]
            context = ItemContext(row["description"], row["short_name"], row["manufacturer"],
                                  row["manufacturer_part_id"], row["uom"], row["unspsc_code"])
            prompt_version = _prompt_version(provider, kind)
            fingerprint_input = [kind, provider.name, provider.model, prompt_version, context.as_data(),
                                 list_hash if kind == "unspsc" else None]
            targets.append({
                "kind": kind, "field": spec["field"], "item_id": item_id, "item_key": item["item_key"],
                "line_number": item["line_number"], "context": context, "based_on_value": row[spec["field"]],
                "prompt_version": prompt_version,
                "input_hash": hashlib.sha256(json.dumps(fingerprint_input, sort_keys=True).encode()).hexdigest()[:24],
            })
    return targets


def _dedupe(conn: sqlite3.Connection, catalog_id: int, version_id: int,
            target: dict[str, Any]) -> tuple[str, sqlite3.Row | None]:
    """('request', None), ('skip', None) if already answered for this input, or ('reuse', row) to copy."""
    earlier = conn.execute(
        "SELECT * FROM suggestions WHERE catalog_id = ? AND item_key = ? AND kind = ? AND input_hash = ?"
        " ORDER BY id DESC", (catalog_id, target["item_key"], target["kind"], target["input_hash"])).fetchall()
    if not earlier:
        return "request", None
    if any(s["version_id"] == version_id for s in earlier):
        return "skip", None
    if earlier[0]["status"] in ("pending", "no_match"):
        return "reuse", earlier[0]  # same input, older version: copy the answer, no new call
    return "skip", None  # rejected, invalid or accepted for this exact input: don't ask again


def _copy_answer(conn: sqlite3.Connection, catalog_id: int, version_id: int, target: dict[str, Any]) -> None:
    latest = target["reuse_from"]
    conn.execute(
        "INSERT INTO suggestions (catalog_id, version_id, item_id, item_key, kind, field, based_on_value,"
        " input_hash, status, suggested_value, suggested_label, confidence, confidence_kind, rationale,"
        " invalid_reason, provider, model, prompt_version, created_at, shown_at, reused_from_id)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (catalog_id, version_id, target["item_id"], latest["item_key"], latest["kind"], latest["field"],
         target["based_on_value"], latest["input_hash"], latest["status"], latest["suggested_value"],
         latest["suggested_label"], latest["confidence"], latest["confidence_kind"], latest["rationale"],
         latest["invalid_reason"], latest["provider"], latest["model"], latest["prompt_version"], now_iso(),
         latest["shown_at"], latest["id"]))


def _clean_text(value: str, limit: int) -> str:
    return " ".join(_CONTROL.sub(" ", value).split())[:limit]


def _validate(kind: str, raw: RawProposal, current: str, config: RuleConfig) -> Checked:
    def invalid(reason: str) -> Checked:
        return Checked("invalid", invalid_reason=reason)

    confidence = raw.confidence
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not math.isfinite(confidence):
        return invalid("confidence is not a number")
    if not 0 <= confidence <= 1:
        return invalid(f"confidence {confidence} is outside 0 to 1")
    if not isinstance(raw.rationale, str) or not raw.rationale.strip():
        return invalid("rationale is missing")
    rationale = _clean_text(raw.rationale, MAX_RATIONALE)
    confidence = round(float(confidence), 4)

    if raw.value is None:
        return Checked("no_match", confidence=confidence, rationale=rationale)
    if not isinstance(raw.value, str):
        return invalid("suggested value is not text")

    if kind == "unspsc":
        code = raw.value.strip()
        if code not in config.accepted_unspsc:
            return invalid(f"code '{code[:20]}' is not on the buyer's accepted list")
        if code == current:
            return Checked("no_match", confidence=confidence, rationale=rationale)
        return Checked("pending", code, config.unspsc_title(code), confidence, rationale)

    if _CONTROL.search(raw.value.strip()):
        return invalid("description contains control characters")
    description = " ".join(raw.value.split())
    if not description:
        return invalid("description is empty")
    if len(description) > MAX_DESCRIPTION:
        return invalid(f"description is longer than {MAX_DESCRIPTION} characters")
    if description == " ".join(current.split()):
        return Checked("no_match", confidence=confidence, rationale=rationale)
    problem = preservation_problem(current, description)
    if problem:
        return invalid(problem)
    return Checked("pending", description, None, confidence, rationale)


def _insert(conn: sqlite3.Connection, catalog_id: int, version_id: int, target: dict[str, Any], checked: Checked,
            provider: SuggestionProvider, raw: RawProposal) -> int:
    served_model = raw.model if isinstance(raw.model, str) and raw.model else provider.model
    cur = conn.execute(
        "INSERT INTO suggestions (catalog_id, version_id, item_id, item_key, kind, field, based_on_value, input_hash,"
        " status, suggested_value, suggested_label, confidence, confidence_kind, rationale, invalid_reason, provider,"
        " model, prompt_version, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (catalog_id, version_id, target["item_id"], target["item_key"], target["kind"], target["field"],
         target["based_on_value"], target["input_hash"], checked.status, checked.value, checked.label,
         checked.confidence, provider.confidence_kind, checked.rationale, checked.invalid_reason, provider.name,
         served_model[:100], target["prompt_version"], now_iso()))
    return cur.lastrowid


# --- decisions --------------------------------------------------------------


def _load_for_decision(conn: sqlite3.Connection, suggestion_id: int) -> sqlite3.Row:
    s = conn.execute(
        "SELECT s.*, v.status AS version_status FROM suggestions s JOIN catalog_versions v ON v.id = s.version_id"
        " WHERE s.id = ?", (suggestion_id,)).fetchone()
    if s is None:
        raise NotFound(f"Suggestion {suggestion_id} not found")
    if s["status"] == "no_match":
        raise Conflict(f"Suggestion {suggestion_id} is a no-match: there is no value to decide on")
    if s["status"] == "invalid":
        raise Conflict(f"Suggestion {suggestion_id} failed validation and cannot be decided")
    if s["status"] != "pending":
        raise Conflict(f"Suggestion {suggestion_id} was already {s['status']}")
    if s["version_status"] != "active":
        raise Conflict(f"Suggestion {suggestion_id} belongs to a superseded version of the catalog")
    return s


def _current_value(conn: sqlite3.Connection, item_id: int, field: str) -> tuple[str, str]:
    """(uploaded value, current value) for one field of one item."""
    item = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    uploaded = item["unit_price_raw"] if field == "unit_price" else item[field]
    corrected = conn.execute("SELECT value FROM corrections WHERE item_id = ? AND field = ?",
                             (item_id, field)).fetchone()
    return uploaded, corrected["value"] if corrected else uploaded


def accept(db: Database, suggestion_id: int, config: RuleConfig, actor: str) -> dict[str, Any]:
    with db.connect() as conn:
        s = _load_for_decision(conn, suggestion_id)
        uploaded, current = _current_value(conn, s["item_id"], s["field"])
        if current != s["based_on_value"]:
            raise Conflict(f"The item's {s['field']} has changed since suggestion {suggestion_id} was made")
        ts = now_iso()
        # The status guard makes the decision atomic: a second accept of the same suggestion changes nothing.
        if conn.execute("UPDATE suggestions SET status = 'accepted', decided_at = ?, decided_by = ?"
                        " WHERE id = ? AND status = 'pending'", (ts, actor, suggestion_id)).rowcount != 1:
            raise Conflict(f"Suggestion {suggestion_id} was already decided")

        before = version_stats(conn, s["version_id"])["buy_ready"]
        item_before = _item_buy_ready(conn, s["item_id"])
        conn.execute(
            "INSERT INTO corrections (item_id, field, original_value, value, suggestion_id, carried_from_item_id,"
            " created_at) VALUES (?, ?, ?, ?, ?, NULL, ?) ON CONFLICT (item_id, field) DO UPDATE SET"
            " value = excluded.value, suggestion_id = excluded.suggestion_id, carried_from_item_id = NULL,"
            " created_at = excluded.created_at",
            (s["item_id"], s["field"], uploaded, s["suggested_value"], suggestion_id, ts))
        # Whole version, not just this item: a new code can change another item's price-outlier peer group.
        counts = _sync_issues(conn, s["catalog_id"], s["version_id"], config, actor)
        after = version_stats(conn, s["version_id"])
        log_event(conn, "suggestion_accepted", actor, catalog_id=s["catalog_id"], version_id=s["version_id"],
                  item_id=s["item_id"],
                  payload={"suggestion_id": suggestion_id, "kind": s["kind"], "field": s["field"],
                           "provider": s["provider"], "model": s["model"], "prompt_version": s["prompt_version"],
                           "confidence": s["confidence"], "confidence_kind": s["confidence_kind"],
                           "buy_ready_before": before["buy_ready_items"],
                           "buy_ready_after": after["buy_ready"]["buy_ready_items"],
                           "item_buy_ready_before": item_before,
                           "item_buy_ready_after": _item_buy_ready(conn, s["item_id"])})
        return {"suggestion": _suggestion_dict(conn, suggestion_id, config), "rule_run": counts, **after}


def reject(db: Database, suggestion_id: int, reason: str | None, actor: str) -> dict[str, Any]:
    reason = (reason or "").strip()[:MAX_RATIONALE] or None
    with db.connect() as conn:
        s = _load_for_decision(conn, suggestion_id)
        if conn.execute("UPDATE suggestions SET status = 'rejected', decided_at = ?, decided_by = ?,"
                        " decision_reason = ? WHERE id = ? AND status = 'pending'",
                        (now_iso(), actor, reason, suggestion_id)).rowcount != 1:
            raise Conflict(f"Suggestion {suggestion_id} was already decided")
        log_event(conn, "suggestion_rejected", actor, catalog_id=s["catalog_id"], version_id=s["version_id"],
                  item_id=s["item_id"],
                  payload={"suggestion_id": suggestion_id, "kind": s["kind"], "provider": s["provider"],
                           "model": s["model"], "confidence": s["confidence"], "reason": reason})
        return _suggestion_dict(conn, suggestion_id)


def mark_shown(db: Database, suggestion_ids: list[int], actor: str) -> dict[str, int]:
    """Log suggestion_shown the first time the queue displays a suggestion, never again."""
    logged = 0
    with db.connect() as conn:
        for sid in dict.fromkeys(suggestion_ids):
            if conn.execute("UPDATE suggestions SET shown_at = ? WHERE id = ? AND shown_at IS NULL",
                            (now_iso(), sid)).rowcount:
                s = conn.execute("SELECT * FROM suggestions WHERE id = ?", (sid,)).fetchone()
                log_event(conn, "suggestion_shown", actor, catalog_id=s["catalog_id"], version_id=s["version_id"],
                          item_id=s["item_id"],
                          payload={"suggestion_id": sid, "kind": s["kind"], "status": s["status"],
                                   "provider": s["provider"], "confidence": s["confidence"],
                                   "confidence_kind": s["confidence_kind"]})
                logged += 1
    return {"logged": logged}


# --- queue ------------------------------------------------------------------


def list_queue(db: Database, catalog_id: int, config: RuleConfig, status: str | None = "open",
               kind: str | None = None, sort: str = "confidence_desc") -> dict[str, Any]:
    with db.connect() as conn:
        catalog = conn.execute("SELECT * FROM catalogs WHERE id = ?", (catalog_id,)).fetchone()
        if catalog is None:
            raise NotFound(f"Catalog {catalog_id} not found")
        version_id = catalog["active_version_id"]
        rows = conn.execute("SELECT id FROM suggestions WHERE version_id = ?", (version_id,)).fetchall()
        all_items = [_suggestion_dict(conn, r["id"], config) for r in rows]

    counts: dict[str, int] = {}
    for s in all_items:
        counts[s["status"]] = counts.get(s["status"], 0) + 1
    wanted = {"open": {"pending", "no_match"}}.get(status or "", None)
    items = [s for s in all_items
             if (status in (None, "all") or (wanted and s["status"] in wanted) or s["status"] == status)
             and (kind is None or s["kind"] == kind)]
    reverse = sort != "confidence_asc"
    items.sort(key=lambda s: (s["status"] != "pending",                       # actionable first
                              -(s["confidence"] or 0) if reverse else (s["confidence"] or 0),
                              s["item"]["line_number"]))
    return {"catalog_id": catalog_id, "version_id": version_id, "counts": counts, "suggestions": items}


def _item_buy_ready(conn: sqlite3.Connection, item_id: int) -> bool:
    return conn.execute("SELECT COUNT(*) FROM issues WHERE item_id = ? AND status = 'open' AND severity = 'error'",
                        (item_id,)).fetchone()[0] == 0


def _suggestion_dict(conn: sqlite3.Connection, suggestion_id: int,
                     config: RuleConfig | None = None) -> dict[str, Any]:
    s = conn.execute("SELECT * FROM suggestions WHERE id = ?", (suggestion_id,)).fetchone()
    item = conn.execute("SELECT * FROM items WHERE id = ?", (s["item_id"],)).fetchone()
    uploaded, current = _current_value(conn, s["item_id"], s["field"])
    current_label = None
    if s["kind"] == "unspsc" and config is not None and current in config.accepted_unspsc:
        current_label = config.unspsc_title(current)
    _, description = _current_value(conn, s["item_id"], "description")
    result = {k: s[k] for k in s.keys() if k not in ("input_hash",)}
    result.update({
        "original_value": uploaded,
        "current_value": current,
        "current_label": current_label,
        "stale": current != s["based_on_value"],
        "low_confidence": s["suggested_value"] is not None and s["confidence"] is not None and s["confidence"] < 0.5,
        "item": {"id": item["id"], "line_number": item["line_number"], "supplier_id": item["supplier_id"],
                 "supplier_part_id": item["supplier_part_id"], "description": description},
    })
    return result
