"""Metrics page (PRD F6, section 8). Every number comes from the event log or the current item and issue state.

Each metric carries its definition, numerator, denominator, time window and source. A zero denominator
gives "no data yet", never 0%. Eval-based metrics come from the held-out test set of the synthetic eval set
(docs/evals.json, written by `python -m app.evals`) and say so.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from app import costs, evals
from app.db import Database

WINDOWS = {"all": ("All time", None), "30d": ("Last 30 days", 30), "7d": ("Last 7 days", 7)}
CURRENT = "Current state"
SAMPLE_DIR = Path(__file__).resolve().parents[2] / "data"
EVAL_LABEL = "Synthetic eval set"


def _sample_hashes() -> dict[str, str]:
    """sha256 of each bundled synthetic catalog, so uploads of them can be recognised as demo data."""
    if not SAMPLE_DIR.is_dir():
        return {}
    files = sorted(SAMPLE_DIR.glob("*.csv")) + sorted(SAMPLE_DIR.glob("eval/*.csv"))
    return {hashlib.sha256(p.read_bytes()).hexdigest(): p.name for p in files}


def _ratio(metric_id: str, name: str, group: str, definition: str, numerator: tuple[str, int],
           denominator: tuple[str, int], window: str, source: str, **extra: Any) -> dict[str, Any]:
    num, den = numerator[1], denominator[1]
    value = num / den if den else None
    return {"id": metric_id, "name": name, "group": group, "kind": "ratio", "definition": definition,
            "numerator": {"label": numerator[0], "value": num}, "denominator": {"label": denominator[0], "value": den},
            "value": round(value, 4) if value is not None else None,
            "display": f"{value * 100:.1f}%" if value is not None else "no data yet",
            "window": window, "source": source, **extra}


def _planned(metric_id: str, name: str, group: str, definition: str) -> dict[str, Any]:
    return {"id": metric_id, "name": name, "group": group, "kind": "planned", "definition": definition,
            "numerator": None, "denominator": None, "value": None,
            "display": "no data yet: run python -m app.evals --split test", "window": "Eval run",
            "source": "eval script"}


def _eval_run() -> dict[str, Any] | None:
    """The latest held-out test run on the baseline, or None before one exists."""
    try:
        return evals.for_metrics(evals.load_results())
    except (OSError, ValueError, KeyError):
        return None


def _of(num: int, den: int) -> str:
    return f"{num / den:.0%} ({num} of {den})" if den else "no data (0 of 0)"


def _eval_window(run: dict[str, Any]) -> str:
    return (f"{EVAL_LABEL}, held-out test set ({run['items']} items), {run['provider']} / {run['model']}, "
            f"run {run['run_at'][:10]} at commit {run['commit'] or 'unknown'}")


def _events(conn: sqlite3.Connection, event_type: str, since: str | None) -> list[dict[str, Any]]:
    sql, params = "SELECT * FROM events WHERE event_type = ?", [event_type]
    if since:
        sql += " AND ts >= ?"
        params.append(since)
    return [{**dict(r), "payload": json.loads(r["payload"])} for r in conn.execute(sql, params)]


def compute(db: Database, window: str = "all") -> dict[str, Any]:
    if window not in WINDOWS:
        window = "all"
    label, days = WINDOWS[window]
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat() if days else None
    with db.connect() as conn:
        metrics = [
            *_north_star(conn),
            *_inputs(conn, since, label),
            *_guardrails(conn, since, label),
        ]
        return {"window": window, "window_label": label, "metrics": metrics,
                "ai_spend": _ai_spend(conn, since, label), "data_source": _data_source(conn)}


# --- north star ---------------------------------------------------------------------------


def _north_star(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    per_catalog = []
    total = ready = 0
    for r in conn.execute(
            "SELECT c.id, c.name, COUNT(i.id) AS items,"
            " SUM(CASE WHEN NOT EXISTS (SELECT 1 FROM issues s WHERE s.item_id = i.id AND s.status = 'open'"
            "  AND s.severity = 'error') THEN 1 ELSE 0 END) AS ready"
            " FROM catalogs c JOIN items i ON i.version_id = c.active_version_id GROUP BY c.id ORDER BY c.id"):
        total += r["items"]
        ready += r["ready"] or 0
        per_catalog.append({"catalog": r["name"], "buy_ready": r["ready"] or 0, "items": r["items"],
                            "rate": f"{(r['ready'] or 0) / r['items'] * 100:.1f}%" if r["items"] else "no data yet"})
    return [_ratio("buy_ready_rate", "Buy-ready item rate", "north_star",
                   "Items with zero open error issues ÷ all items, in active catalog versions",
                   ("buy-ready items", ready), ("items in active versions", total), CURRENT, "items and issues",
                   breakdown=per_catalog)]


# --- inputs -----------------------------------------------------------------------------------


def _inputs(conn: sqlite3.Connection, since: str | None, label: str) -> list[dict[str, Any]]:
    out = []
    accepted = _events(conn, "suggestion_accepted", since)
    rejected = _events(conn, "suggestion_rejected", since)
    by_kind = []
    for kind in ("unspsc", "description"):
        a = sum(1 for e in accepted if e["payload"].get("kind") == kind)
        r = sum(1 for e in rejected if e["payload"].get("kind") == kind)
        by_kind.append({"type": kind, "accepted": a, "rejected": r,
                        "rate": f"{a / (a + r) * 100:.1f}%" if a + r else "no data yet"})
    out.append(_ratio("suggestion_acceptance_rate", "Suggestion acceptance rate", "input",
                      "Accepted ÷ (accepted + rejected) suggestions, split by suggestion type",
                      ("accepted", len(accepted)), ("accepted + rejected", len(accepted) + len(rejected)),
                      label, "events", breakdown=by_kind))

    issue_rows = [dict(r) for r in conn.execute(
        "SELECT s.issue_type, s.severity, SUM(s.status = 'open') AS open, SUM(s.status = 'dismissed') AS dismissed,"
        " SUM(s.status = 'resolved') AS resolved FROM issues s"
        " JOIN catalogs c ON c.active_version_id = s.version_id GROUP BY s.issue_type, s.severity"
        " ORDER BY s.severity, s.issue_type")]
    out.append({"id": "issues_by_type", "name": "Issues by type", "group": "input", "kind": "table",
                "definition": "Open, dismissed and resolved issues per issue type and severity, in active versions",
                "numerator": None, "denominator": None, "value": sum(r["open"] for r in issue_rows),
                "display": f"{sum(r['open'] for r in issue_rows)} open" if issue_rows else "no data yet",
                "window": CURRENT, "source": "issues table", "breakdown": issue_rows})

    selected = _events(conn, "item_selected", since)
    n = len(selected)
    pref = sum(1 for e in selected if e["payload"].get("is_preferred"))
    contr = sum(1 for e in selected if e["payload"].get("is_contracted"))
    either = sum(1 for e in selected if e["payload"].get("is_preferred") or e["payload"].get("is_contracted"))
    out.append(_ratio("preferred_or_contracted_selection_rate", "Preferred or contracted selection rate", "input",
                      "item_selected events where the item is preferred or contracted ÷ all item_selected events",
                      ("preferred or contracted selections", either), ("selections", n), label, "events"))
    out.append(_ratio("preferred_selection_rate", "Preferred selection rate", "input",
                      "item_selected events where the item is preferred ÷ all item_selected events",
                      ("preferred selections", pref), ("selections", n), label, "events"))
    out.append(_ratio("contracted_selection_rate", "Contracted selection rate", "input",
                      "item_selected events where the item is contracted ÷ all item_selected events",
                      ("contracted selections", contr), ("selections", n), label, "events"))

    reuploads = [e for e in _events(conn, "upload", since) if (e["payload"].get("changes") or None)]
    resolved = sum(e["payload"]["changes"]["resolved"] for e in reuploads)
    remaining = sum(e["payload"]["changes"]["remaining"] for e in reuploads)
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM catalogs")}
    per_version = [{"catalog": names.get(e["catalog_id"], e["catalog_id"]), "version": e["payload"].get("version_number"),
                    **e["payload"]["changes"]} for e in reuploads]
    out.append(_ratio("issues_resolved_per_reupload", "Issues resolved per re-upload", "input",
                      "Open issues resolved by a new version ÷ (resolved + remaining), over all re-uploads",
                      ("resolved", resolved), ("resolved + remaining", resolved + remaining), label,
                      "upload events", breakdown=per_version))
    definition = ("Correct top-1 UNSPSC suggestions ÷ labelled items with a fitting code, at 8-digit and 6-digit "
                  "level, with no-match answers counted separately")
    run = _eval_run()
    if run is None:
        out.append(_planned("unspsc_suggestion_accuracy", "UNSPSC suggestion accuracy", "input", definition))
        return out
    u = run["unspsc"]
    compare = run.get("compare", [])
    runs = [("baseline", u, None)] + [(c["model"], c["unspsc"], c) for c in compare]

    def row(measure: str, pick: Callable[[dict[str, Any]], tuple[int, int]], cost: bool = False) -> dict[str, str]:
        return {"measure": measure, **{name: _of(*pick(x)) for name, x, _ in runs}}

    rows = [
        row("Right 8-digit code", lambda x: (x["top1_8digit"]["correct"], x["with_code"])),
        row("Right 6-digit class", lambda x: (x["top1_6digit"]["correct"], x["with_code"])),
        row("Wrong code", lambda x: (x["wrong_code"]["count"], x["with_code"])),
        row("\"No match\" although a code fits", lambda x: (x["no_match_when_code_fits"]["count"], x["with_code"])),
        row("Right \"no match\" (no code fits)", lambda x: (x["no_match_correct"]["correct"], x["no_code_fits"])),
        row("A code although none fits", lambda x: (x["code_when_none"]["count"], x["no_code_fits"])),
        row("Overall correct", lambda x: (x["overall_correct"]["correct"], x["overall_correct"]["of"])),
    ]
    if compare:
        rows.append({"measure": "Cost per correct answer", "baseline": "$0 (offline)",
                     **{c["model"]: c["cost_per_correct"] for c in compare}})
        rows.append({"measure": "Beats the baseline on both (PRD target)", "baseline": "",
                     **{c["model"]: "yes" if c["target_met"] else "no" for c in compare}})
    display = _of(u["top1_8digit"]["correct"], u["with_code"]).split(" ")[0] + " baseline"
    for c in compare:
        display += f" · {_of(c['unspsc']['top1_8digit']['correct'], c['unspsc']['with_code']).split(' ')[0]} {c['model']}"
    window = _eval_window(run) + "".join(f"; {c['model']} run {c['run_at'][:10]} at commit {c['commit']}"
                                         for c in compare)
    metric = _ratio("unspsc_suggestion_accuracy", "UNSPSC suggestion accuracy", "input", definition,
                    ("baseline: right 8-digit code", u["top1_8digit"]["correct"]),
                    ("labelled items with a fitting code", u["top1_8digit"]["of"]), window,
                    "eval script (synthetic data, not usage)", eval_label=EVAL_LABEL, breakdown=rows,
                    wide=bool(compare))
    if compare:
        metric["display"] = display
    out.append(metric)
    return out


# --- guardrails ---------------------------------------------------------------------------------


def _guardrails(conn: sqlite3.Connection, since: str | None, label: str) -> list[dict[str, Any]]:
    flagged = [e for e in _events(conn, "issue_flagged", since) if e["payload"].get("dismissible")]
    dismissed = _events(conn, "issue_dismissed", since)
    out = [_ratio("false_flag_rate_online", "False-flag rate (online)", "guardrail",
                  "issue_dismissed ÷ issue_flagged, for dismissible rules only (issue_flagged is logged once per "
                  "fingerprint)", ("dismissed", len(dismissed)), ("dismissible flags raised", len(flagged)),
                  label, "events"),
           _offline_false_flags()]

    accepted_ids = {e["payload"].get("suggestion_id") for e in _events(conn, "suggestion_accepted", None)}
    corrections = conn.execute(
        "SELECT c.id, c.suggestion_id, s.status FROM corrections c LEFT JOIN suggestions s ON s.id = c.suggestion_id"
    ).fetchall()
    unreviewed = sum(1 for c in corrections if c["status"] != "accepted" or c["suggestion_id"] not in accepted_ids)
    out.append({"id": "unreviewed_ai_changes", "name": "Unreviewed AI changes", "group": "guardrail", "kind": "count",
                "definition": "Item changes from a suggestion without an accepted suggestion and its "
                              "suggestion_accepted event. Must be 0",
                "numerator": {"label": "unreviewed changes", "value": unreviewed},
                "denominator": {"label": "applied changes", "value": len(corrections)}, "value": unreviewed,
                "display": f"{unreviewed} (target 0)", "window": CURRENT, "source": "corrections and events",
                "ok": unreviewed == 0})

    searches = _events(conn, "search", since)
    zero = sum(1 for e in searches if e["payload"].get("result_count") == 0)
    out.append(_ratio("zero_result_search_rate", "Zero-result search rate", "guardrail",
                      "Searches with 0 results ÷ all searches", ("zero-result searches", zero),
                      ("searches", len(searches)), label, "events"))
    return out


def _offline_false_flags() -> dict[str, Any]:
    definition = "False flags ÷ all flags raised by the dismissible (warning) rules on the labelled eval set (1 − precision)"
    run = _eval_run()
    if run is None:
        return _planned("false_flag_rate_offline", "False-flag rate (offline)", "guardrail", definition)
    rows = [{"rule": code, "flags": m["flagged"], "false": m["fp"], "traps_hit": f"{m['near_misses_flagged']}/{m['near_misses']}"}
            for code, m in run["rules"].items() if m["severity"] == "warning"]
    return _ratio("false_flag_rate_offline", "False-flag rate (offline)", "guardrail", definition,
                  ("false flags", run["false_flags"]["fp"]), ("flags raised", run["false_flags"]["flagged"]),
                  _eval_window(run), "eval script (synthetic data, not usage)", eval_label=EVAL_LABEL,
                  breakdown=rows)


# --- AI spend and data source ----------------------------------------------------------------------


def _ai_spend(conn: sqlite3.Connection, since: str | None, label: str) -> dict[str, Any]:
    sql, params = "SELECT * FROM llm_calls", []
    if since:
        sql += " WHERE ts >= ?"
        params.append(since)
    rows = conn.execute(sql, params).fetchall()
    by_model: dict[str, dict[str, Any]] = defaultdict(lambda: {"calls": 0, "input_tokens": 0, "output_tokens": 0,
                                                               "estimated": Decimal(0), "counted": Decimal(0)})
    for r in rows:
        m = by_model[r["model"]]
        m["calls"] += 1
        m["input_tokens"] += r["input_tokens"] or 0
        m["output_tokens"] += r["output_tokens"] or 0
        m["estimated"] += Decimal(r["estimated_cost_usd"] or 0)
        m["counted"] += Decimal(r["counted_usd"])
    models = [{"model": k, "calls": v["calls"], "input_tokens": v["input_tokens"], "output_tokens": v["output_tokens"],
               "estimated_cost_usd": costs.money(v["estimated"]), "charged_to_budget_usd": costs.money(v["counted"])}
              for k, v in sorted(by_model.items())]
    return {
        "window": label,
        "calls": len(rows),
        "outcomes": dict(Counter(r["outcome"] for r in rows)),
        "input_tokens": sum(m["input_tokens"] for m in models),
        "output_tokens": sum(m["output_tokens"] for m in models),
        "estimated_cost_usd": costs.money(sum((v["estimated"] for v in by_model.values()), Decimal(0))),
        "charged_to_budget_usd": costs.money(sum((v["counted"] for v in by_model.values()), Decimal(0))),
        "by_model": models,
        "budget": costs.budget_status(conn),  # all time: the budget is a running total
        "prices_checked_on": costs.PRICES_CHECKED_ON,
        "prices_source": costs.PRICES_SOURCE,
        "note": "Estimated cost uses reported token usage and the configured prices. A timeout is charged to the "
                "budget at its worst case because it may still be billed.",
    }


def _data_source(conn: sqlite3.Connection) -> dict[str, Any]:
    samples = _sample_hashes()
    demo_catalogs = []
    for r in conn.execute(
            "SELECT c.name, v.content_sha256 FROM catalogs c JOIN catalog_versions v ON v.catalog_id = c.id"
            " AND v.version_number = 1 ORDER BY c.id"):
        if r["content_sha256"] in samples:
            demo_catalogs.append(f"{r['name']} (from data/{samples[r['content_sha256']]})")
    reasons = []
    if demo_catalogs:
        reasons.append("Catalogs loaded from the bundled synthetic samples: " + "; ".join(demo_catalogs))
    real_usage = os.getenv("BUYREADY_REAL_USAGE", "").strip() == "1"
    if not real_usage:
        reasons.append("Events come from the developer's own clicks, not from real users. Set BUYREADY_REAL_USAGE=1 "
                       "only for a database that holds real usability sessions")
    return {"demo": bool(reasons), "label": "Demo data, not real usage" if reasons else None, "reasons": reasons}
