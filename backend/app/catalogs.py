"""Catalogs, versions, issues and dismissals (PRD F1 and F2).

- Uploading a file to an existing catalog creates a new active version; old versions are kept.
- Issues are matched across runs and versions by fingerprint, so a re-run on unchanged data
  changes nothing, dismissals carry over, and `issue_flagged` is logged once per fingerprint.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import sqlite3
from typing import Any

from app.config import ALL_COLUMNS, RuleConfig, UploadLimits
from app.db import Database
from app.events import log_event, now_iso
from app.ingest import ParsedCatalog, SchemaError, parse_catalog
from app.rules import DISMISSIBLE_RULES, Finding, item_keys, parse_price, run_rules
from app.text_checks import neutralise_cell


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


class InvalidRequest(Exception):
    pass


def fingerprint(item_key: str, finding: Finding) -> str:
    """Hash of the item key, the rule, the field and the values the rule read."""
    raw = json.dumps([item_key, finding.rule_code, finding.field, list(finding.evidence)])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


# --- uploads ----------------------------------------------------------------


def create_catalog(db: Database, name: str, filename: str, content: bytes,
                   limits: UploadLimits, config: RuleConfig, actor: str) -> dict[str, Any]:
    name = (name or "").strip() or filename or "Untitled catalog"
    with db.connect() as conn:
        parsed = _parse_or_log(conn, content, limits, filename, actor, catalog_id=None)
        cur = conn.execute("INSERT INTO catalogs (name, created_at) VALUES (?, ?)", (name, now_iso()))
        return _store_version(conn, cur.lastrowid, parsed, filename, config, actor, _sha256(content))


def add_version(db: Database, catalog_id: int, filename: str, content: bytes,
                limits: UploadLimits, config: RuleConfig, actor: str) -> dict[str, Any]:
    with db.connect() as conn:
        _get_catalog_row(conn, catalog_id)
        parsed = _parse_or_log(conn, content, limits, filename, actor, catalog_id=catalog_id)
        return _store_version(conn, catalog_id, parsed, filename, config, actor, _sha256(content))


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _parse_or_log(conn: sqlite3.Connection, content: bytes, limits: UploadLimits, filename: str,
                  actor: str, catalog_id: int | None) -> ParsedCatalog:
    try:
        return parse_catalog(content, limits)
    except SchemaError as exc:
        # Nothing has been written yet, so commit the rejection event before the error propagates.
        log_event(conn, "upload", actor, catalog_id=catalog_id,
                  payload={"filename": filename, "outcome": "rejected", "error_code": exc.code})
        conn.commit()
        raise


def _store_version(conn: sqlite3.Connection, catalog_id: int, parsed: ParsedCatalog, filename: str,
                   config: RuleConfig, actor: str, content_sha256: str) -> dict[str, Any]:
    previous_version_id = _get_catalog_row(conn, catalog_id)["active_version_id"]
    number = conn.execute(
        "SELECT COALESCE(MAX(version_number), 0) + 1 FROM catalog_versions WHERE catalog_id = ?", (catalog_id,)
    ).fetchone()[0]
    cur = conn.execute(
        "INSERT INTO catalog_versions (catalog_id, version_number, filename, uploaded_at, row_count, currency, status,"
        " content_sha256) VALUES (?, ?, ?, ?, ?, ?, 'active', ?)",
        (catalog_id, number, filename, now_iso(), len(parsed.rows), parsed.currency, content_sha256),
    )
    version_id = cur.lastrowid

    keys = item_keys(parsed.rows)
    columns = ", ".join("unit_price_raw" if c == "unit_price" else c for c in ALL_COLUMNS)
    placeholders = ", ".join("?" for _ in ALL_COLUMNS)
    for row, line, key in zip(parsed.rows, parsed.line_numbers, keys):
        conn.execute(
            f"INSERT INTO items (version_id, line_number, item_key, unit_price, {columns})"
            f" VALUES (?, ?, ?, ?, {placeholders})",
            (version_id, line, key, parse_price(row["unit_price"]), *(row[c] for c in ALL_COLUMNS)),
        )

    carried = 0
    if previous_version_id is not None:
        carried = _carry_over_corrections(conn, previous_version_id, version_id)
        conn.execute("UPDATE catalog_versions SET status = 'superseded' WHERE id = ?", (previous_version_id,))
    conn.execute("UPDATE catalogs SET active_version_id = ? WHERE id = ?", (version_id, catalog_id))

    _sync_issues(conn, catalog_id, version_id, config, actor)
    changes = _diff(conn, previous_version_id, version_id) if previous_version_id else None
    log_event(conn, "upload", actor, catalog_id=catalog_id, version_id=version_id,
              payload={"filename": filename, "outcome": "accepted", "rows": len(parsed.rows),
                       "version_number": number, "changes": changes["counts"] if changes else None})

    summary = {
        "catalog_id": catalog_id,
        "version_id": version_id,
        "version_number": number,
        "rows_read": len(parsed.rows),
        "items_stored": len(parsed.rows),
        "currency": parsed.currency,
        "ignored_columns": parsed.ignored_columns,
        "carried_over_fixes": carried,
        **version_stats(conn, version_id),
        "changes": changes,
    }
    return summary


# --- rule runs --------------------------------------------------------------


def _row_from_item(item: sqlite3.Row, overrides: dict[str, str] | None = None) -> dict[str, str]:
    """The item's current values: the uploaded row with any accepted corrections applied."""
    row = {c: item["unit_price_raw"] if c == "unit_price" else item[c] for c in ALL_COLUMNS}
    row.update(overrides or {})
    return row


def load_corrections(conn: sqlite3.Connection, version_id: int) -> dict[int, dict[str, str]]:
    corrections: dict[int, dict[str, str]] = {}
    for r in conn.execute(
            "SELECT c.item_id, c.field, c.value FROM corrections c JOIN items i ON i.id = c.item_id"
            " WHERE i.version_id = ?", (version_id,)):
        corrections.setdefault(r["item_id"], {})[r["field"]] = r["value"]
    return corrections


def current_rows(conn: sqlite3.Connection, version_id: int) -> tuple[list[sqlite3.Row], list[dict[str, str]]]:
    items = conn.execute("SELECT * FROM items WHERE version_id = ? ORDER BY id", (version_id,)).fetchall()
    corrections = load_corrections(conn, version_id)
    return items, [_row_from_item(i, corrections.get(i["id"])) for i in items]


def _carry_over_corrections(conn: sqlite3.Connection, previous_version_id: int, version_id: int) -> int:
    """Carry an accepted fix to the new version when the supplier's value is still the one it replaced."""
    new_items = {r["item_key"]: r for r in conn.execute("SELECT * FROM items WHERE version_id = ?", (version_id,))}
    carried = 0
    for c in conn.execute(
            "SELECT c.*, i.item_key FROM corrections c JOIN items i ON i.id = c.item_id"
            " WHERE i.version_id = ? ORDER BY c.id", (previous_version_id,)).fetchall():
        item = new_items.get(c["item_key"])
        if item is None or _row_from_item(item)[c["field"]] != c["original_value"]:
            continue
        conn.execute(
            "INSERT INTO corrections (item_id, field, original_value, value, suggestion_id, carried_from_item_id,"
            " created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (item["id"], c["field"], c["original_value"], c["value"], c["suggestion_id"], c["item_id"], now_iso()))
        carried += 1
    return carried


def _sync_issues(conn: sqlite3.Connection, catalog_id: int, version_id: int,
                 config: RuleConfig, actor: str) -> dict[str, int]:
    """Run the rules on a version and reconcile stored issues by fingerprint."""
    items, rows = current_rows(conn, version_id)
    findings = run_rules(rows, config, [i["line_number"] for i in items])

    existing = {r["fingerprint"]: r for r in conn.execute(
        "SELECT id, fingerprint, status FROM issues WHERE version_id = ?", (version_id,))}
    dismissed = {r["fingerprint"] for r in conn.execute(
        "SELECT fingerprint FROM dismissals WHERE catalog_id = ?", (catalog_id,))}
    flagged = {r["fingerprint"] for r in conn.execute(
        "SELECT fingerprint FROM flagged_fingerprints WHERE catalog_id = ?", (catalog_id,))}

    counts = {"new": 0, "reopened": 0, "unchanged": 0, "resolved": 0, "flagged_events": 0}
    ts = now_iso()
    seen: set[str] = set()
    for finding in findings:
        item = items[finding.row_index]
        fp = fingerprint(item["item_key"], finding)
        seen.add(fp)
        status = "dismissed" if fp in dismissed and finding.dismissible else "open"
        if fp not in existing:
            conn.execute(
                "INSERT INTO issues (version_id, item_id, issue_type, rule_code, severity, field, message,"
                " fingerprint, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (version_id, item["id"], finding.issue_type, finding.rule_code, finding.severity,
                 finding.field, finding.message, fp, status, ts, ts),
            )
            counts["new"] += 1
        elif existing[fp]["status"] == "resolved":
            conn.execute("UPDATE issues SET status = ?, message = ?, updated_at = ? WHERE id = ?",
                         (status, finding.message, ts, existing[fp]["id"]))
            counts["reopened"] += 1
        else:
            counts["unchanged"] += 1

        if fp not in flagged:
            conn.execute(
                "INSERT INTO flagged_fingerprints (catalog_id, fingerprint, first_version_id, first_flagged_at)"
                " VALUES (?, ?, ?, ?)", (catalog_id, fp, version_id, ts))
            flagged.add(fp)
            log_event(conn, "issue_flagged", actor, catalog_id=catalog_id, version_id=version_id,
                      item_id=item["id"],
                      payload={"issue_type": finding.issue_type, "rule_code": finding.rule_code,
                               "severity": finding.severity, "field": finding.field, "fingerprint": fp,
                               "dismissible": finding.dismissible})
            counts["flagged_events"] += 1

    for fp, row in existing.items():
        if fp not in seen and row["status"] != "resolved":
            conn.execute("UPDATE issues SET status = 'resolved', updated_at = ? WHERE id = ?", (ts, row["id"]))
            counts["resolved"] += 1
    return counts


def recheck(db: Database, version_id: int, config: RuleConfig, actor: str) -> dict[str, Any]:
    """Re-run the rules on a version, for example after the buyer's accepted lists change."""
    with db.connect() as conn:
        version = _get_version_row(conn, version_id)
        counts = _sync_issues(conn, version["catalog_id"], version_id, config, actor)
        return {"version_id": version_id, "counts": counts, **version_stats(conn, version_id)}


def _diff(conn: sqlite3.Connection, previous_version_id: int, version_id: int) -> dict[str, Any]:
    """Open issues matched by fingerprint: resolved, remaining and new since the previous version."""
    def open_issues(vid: int) -> dict[str, dict[str, Any]]:
        rows = conn.execute(
            "SELECT s.fingerprint, s.issue_type, s.rule_code, s.severity, s.field, s.message,"
            " i.line_number, i.supplier_part_id FROM issues s JOIN items i ON i.id = s.item_id"
            " WHERE s.version_id = ? AND s.status = 'open' ORDER BY i.line_number, s.id", (vid,))
        return {r["fingerprint"]: dict(r) for r in rows}

    before, after = open_issues(previous_version_id), open_issues(version_id)
    resolved = [v for fp, v in before.items() if fp not in after]
    remaining = [v for fp, v in after.items() if fp in before]
    new = [v for fp, v in after.items() if fp not in before]
    return {
        "previous_version_id": previous_version_id,
        "counts": {"resolved": len(resolved), "remaining": len(remaining), "new": len(new)},
        "resolved": resolved,
        "remaining": remaining,
        "new": new,
    }


# --- dismissals -------------------------------------------------------------


def dismiss_issue(db: Database, issue_id: int, reason: str, actor: str) -> dict[str, Any]:
    reason = (reason or "").strip()
    if not reason:
        raise InvalidRequest("A reason is required to dismiss an issue")
    with db.connect() as conn:
        issue = conn.execute(
            "SELECT s.*, v.catalog_id FROM issues s JOIN catalog_versions v ON v.id = s.version_id"
            " WHERE s.id = ?", (issue_id,)).fetchone()
        if issue is None:
            raise NotFound(f"Issue {issue_id} not found")
        if issue["rule_code"] not in DISMISSIBLE_RULES:
            raise Conflict(
                f"'{issue['rule_code']}' is a fact-based check and cannot be dismissed. "
                "Fix the data, or the buyer's accepted list if that is what is wrong")
        if issue["status"] != "open":
            raise Conflict(f"Issue {issue_id} is {issue['status']}, not open")
        ts = now_iso()
        conn.execute(
            "INSERT OR IGNORE INTO dismissals (catalog_id, fingerprint, rule_code, reason, actor_role, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (issue["catalog_id"], issue["fingerprint"], issue["rule_code"], reason, actor, ts))
        conn.execute("UPDATE issues SET status = 'dismissed', updated_at = ? WHERE id = ?", (ts, issue_id))
        log_event(conn, "issue_dismissed", actor, catalog_id=issue["catalog_id"],
                  version_id=issue["version_id"], item_id=issue["item_id"],
                  payload={"issue_type": issue["issue_type"], "rule_code": issue["rule_code"],
                           "fingerprint": issue["fingerprint"], "reason": reason})
        return _issue_dict(conn.execute("SELECT * FROM issues WHERE id = ?", (issue_id,)).fetchone())


# --- queries ----------------------------------------------------------------


def version_stats(conn: sqlite3.Connection, version_id: int) -> dict[str, Any]:
    total, buy_ready = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(CASE WHEN NOT EXISTS (SELECT 1 FROM issues s WHERE s.item_id = i.id"
        " AND s.severity = 'error' AND s.status = 'open') THEN 1 ELSE 0 END), 0)"
        " FROM items i WHERE i.version_id = ?", (version_id,)).fetchone()
    counts = {f"{r['status']}_{r['severity']}s": r["n"] for r in conn.execute(
        "SELECT status, severity, COUNT(*) AS n FROM issues WHERE version_id = ? GROUP BY status, severity",
        (version_id,))}
    return {
        "buy_ready": {"items": total, "buy_ready_items": buy_ready,
                      "rate": round(buy_ready / total, 4) if total else None},
        "issues": {"open_errors": counts.get("open_errors", 0),
                   "open_warnings": counts.get("open_warnings", 0),
                   "dismissed": counts.get("dismissed_errors", 0) + counts.get("dismissed_warnings", 0),
                   "resolved": counts.get("resolved_errors", 0) + counts.get("resolved_warnings", 0)},
    }


def list_catalogs(db: Database) -> list[dict[str, Any]]:
    with db.connect() as conn:
        catalogs = conn.execute("SELECT * FROM catalogs ORDER BY id").fetchall()
        return [_catalog_summary(conn, c) for c in catalogs]


def get_catalog(db: Database, catalog_id: int) -> dict[str, Any]:
    with db.connect() as conn:
        catalog = _get_catalog_row(conn, catalog_id)
        versions = conn.execute(
            "SELECT id, version_number, filename, uploaded_at, row_count, currency, status"
            " FROM catalog_versions WHERE catalog_id = ? ORDER BY version_number", (catalog_id,)).fetchall()
        return {**_catalog_summary(conn, catalog), "versions": [dict(v) for v in versions]}


def list_issues(db: Database, catalog_id: int, version_id: int | None = None, issue_type: str | None = None,
                severity: str | None = None, status: str | None = "open") -> list[dict[str, Any]]:
    with db.connect() as conn:
        version_id = _resolve_version(conn, catalog_id, version_id)
        sql = ("SELECT s.*, i.line_number, i.supplier_id, i.supplier_part_id, i.description"
               " FROM issues s JOIN items i ON i.id = s.item_id WHERE s.version_id = ?")
        params: list[Any] = [version_id]
        for column, value in (("s.issue_type", issue_type), ("s.severity", severity), ("s.status", status)):
            if value:
                sql += f" AND {column} = ?"
                params.append(value)
        sql += " ORDER BY CASE s.severity WHEN 'error' THEN 0 ELSE 1 END, i.line_number, s.id"
        return [_issue_dict(r) for r in conn.execute(sql, params)]


def list_items(db: Database, catalog_id: int, version_id: int | None = None) -> list[dict[str, Any]]:
    with db.connect() as conn:
        version_id = _resolve_version(conn, catalog_id, version_id)
        rows = conn.execute(
            "SELECT i.*,"
            " (SELECT COUNT(*) FROM issues s WHERE s.item_id = i.id AND s.status = 'open' AND s.severity = 'error')"
            "   AS open_errors,"
            " (SELECT COUNT(*) FROM issues s WHERE s.item_id = i.id AND s.status = 'open' AND s.severity = 'warning')"
            "   AS open_warnings"
            " FROM items i WHERE i.version_id = ? ORDER BY i.line_number", (version_id,)).fetchall()
        corrections = load_corrections(conn, version_id)
        original: dict[int, dict[str, str]] = {}
        for c in conn.execute(
                "SELECT c.item_id, c.field, c.original_value FROM corrections c"
                " JOIN items i ON i.id = c.item_id WHERE i.version_id = ?", (version_id,)):
            original.setdefault(c["item_id"], {})[c["field"]] = c["original_value"]
        result = []
        for r in rows:
            # Top-level fields are current values; original_values holds the supplier's value for corrected fields.
            current = _row_from_item(r, corrections.get(r["id"]))
            item = {**dict(r), **{k: v for k, v in current.items() if k != "unit_price"}}
            item["unit_price_raw"] = current["unit_price"]
            item["original_values"] = original.get(r["id"], {})
            item["buy_ready"] = r["open_errors"] == 0
            result.append(item)
        return result


# --- corrected CSV export (US-1.4) ------------------------------------------


def export_corrected_csv(db: Database, catalog_id: int, actor: str) -> tuple[str, str]:
    with db.connect() as conn:
        catalog = _get_catalog_row(conn, catalog_id)
        version_id = catalog["active_version_id"]
        version = _get_version_row(conn, version_id)
        items, rows = current_rows(conn, version_id)
        order = sorted(range(len(items)), key=lambda i: items[i]["line_number"])
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(ALL_COLUMNS)
        for i in order:
            writer.writerow([neutralise_cell(rows[i][c]) for c in ALL_COLUMNS])
        corrected = sum(1 for _ in conn.execute(
            "SELECT 1 FROM corrections c JOIN items i ON i.id = c.item_id WHERE i.version_id = ?", (version_id,)))
        log_event(conn, "corrected_csv_downloaded", actor, catalog_id=catalog_id, version_id=version_id,
                  payload={"rows": len(items), "corrected_values": corrected})
        filename = f"catalog_{catalog_id}_v{version['version_number']}_corrected.csv"
        return filename, out.getvalue()


def list_events(db: Database, event_type: str | None = None) -> list[dict[str, Any]]:
    with db.connect() as conn:
        sql, params = "SELECT * FROM events", []
        if event_type:
            sql += " WHERE event_type = ?"
            params.append(event_type)
        rows = conn.execute(sql + " ORDER BY id", params).fetchall()
        return [{**dict(r), "payload": json.loads(r["payload"])} for r in rows]


def _catalog_summary(conn: sqlite3.Connection, catalog: sqlite3.Row) -> dict[str, Any]:
    summary = {"id": catalog["id"], "name": catalog["name"], "created_at": catalog["created_at"],
               "active_version_id": catalog["active_version_id"]}
    if catalog["active_version_id"]:
        summary.update(version_stats(conn, catalog["active_version_id"]))
    return summary


def _issue_dict(row: sqlite3.Row) -> dict[str, Any]:
    issue = dict(row)
    issue["dismissible"] = issue["rule_code"] in DISMISSIBLE_RULES
    return issue


def _get_catalog_row(conn: sqlite3.Connection, catalog_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM catalogs WHERE id = ?", (catalog_id,)).fetchone()
    if row is None:
        raise NotFound(f"Catalog {catalog_id} not found")
    return row


def _get_version_row(conn: sqlite3.Connection, version_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM catalog_versions WHERE id = ?", (version_id,)).fetchone()
    if row is None:
        raise NotFound(f"Version {version_id} not found")
    return row


def _resolve_version(conn: sqlite3.Connection, catalog_id: int, version_id: int | None) -> int:
    catalog = _get_catalog_row(conn, catalog_id)
    if version_id is None:
        return catalog["active_version_id"]
    version = _get_version_row(conn, version_id)
    if version["catalog_id"] != catalog_id:
        raise NotFound(f"Version {version_id} does not belong to catalog {catalog_id}")
    return version_id
