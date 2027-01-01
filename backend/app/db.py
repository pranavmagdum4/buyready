"""SQLite storage. Every item row has its own internal ID; the business key is not a DB key."""

from __future__ import annotations

import sqlite3
import uuid
from contextlib import contextmanager
from typing import Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS catalogs (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    active_version_id INTEGER
);

CREATE TABLE IF NOT EXISTS catalog_versions (
    id INTEGER PRIMARY KEY,
    catalog_id INTEGER NOT NULL REFERENCES catalogs(id),
    version_number INTEGER NOT NULL,
    filename TEXT,
    uploaded_at TEXT NOT NULL,
    row_count INTEGER NOT NULL,
    currency TEXT,
    status TEXT NOT NULL CHECK (status IN ('active', 'superseded')),
    UNIQUE (catalog_id, version_number)
);

-- No unique constraint on (supplier_id, supplier_part_id): duplicate rows must be stored to be flagged.
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    version_id INTEGER NOT NULL REFERENCES catalog_versions(id),
    line_number INTEGER NOT NULL,
    item_key TEXT NOT NULL,
    supplier_id TEXT NOT NULL,
    supplier_name TEXT NOT NULL,
    supplier_part_id TEXT NOT NULL,
    description TEXT NOT NULL,
    unit_price_raw TEXT NOT NULL,
    unit_price REAL,
    currency TEXT NOT NULL,
    uom TEXT NOT NULL,
    unspsc_code TEXT NOT NULL,
    manufacturer TEXT NOT NULL,
    manufacturer_part_id TEXT NOT NULL,
    short_name TEXT NOT NULL,
    lead_time_days TEXT NOT NULL,
    contract_id TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_items_version ON items (version_id);

CREATE TABLE IF NOT EXISTS issues (
    id INTEGER PRIMARY KEY,
    version_id INTEGER NOT NULL REFERENCES catalog_versions(id),
    item_id INTEGER NOT NULL REFERENCES items(id),
    issue_type TEXT NOT NULL,
    rule_code TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('error', 'warning')),
    field TEXT,
    message TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('open', 'dismissed', 'resolved')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (version_id, fingerprint)
);
CREATE INDEX IF NOT EXISTS idx_issues_item ON issues (item_id);

-- A dismissal belongs to the catalog and the fingerprint, so it survives re-runs and re-uploads.
CREATE TABLE IF NOT EXISTS dismissals (
    id INTEGER PRIMARY KEY,
    catalog_id INTEGER NOT NULL REFERENCES catalogs(id),
    fingerprint TEXT NOT NULL,
    rule_code TEXT NOT NULL,
    reason TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (catalog_id, fingerprint)
);

-- issue_flagged is logged once per fingerprint per catalog; this table remembers which were logged.
CREATE TABLE IF NOT EXISTS flagged_fingerprints (
    catalog_id INTEGER NOT NULL REFERENCES catalogs(id),
    fingerprint TEXT NOT NULL,
    first_version_id INTEGER NOT NULL,
    first_flagged_at TEXT NOT NULL,
    PRIMARY KEY (catalog_id, fingerprint)
);

-- Model output is stored as a suggestion; only an accept turns it into a correction.
CREATE TABLE IF NOT EXISTS suggestions (
    id INTEGER PRIMARY KEY,
    catalog_id INTEGER NOT NULL REFERENCES catalogs(id),
    version_id INTEGER NOT NULL REFERENCES catalog_versions(id),
    item_id INTEGER NOT NULL REFERENCES items(id),
    item_key TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('unspsc', 'description')),
    field TEXT NOT NULL,
    based_on_value TEXT NOT NULL,      -- the item's current value when the suggestion was made
    input_hash TEXT NOT NULL,          -- provider, model, prompt version and inputs: never ask twice
    status TEXT NOT NULL CHECK (status IN ('pending', 'no_match', 'invalid', 'accepted', 'rejected')),
    suggested_value TEXT,
    suggested_label TEXT,
    confidence REAL,
    confidence_kind TEXT NOT NULL CHECK (confidence_kind IN ('match_score', 'model_confidence')),
    rationale TEXT NOT NULL,
    invalid_reason TEXT,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    created_at TEXT NOT NULL,
    shown_at TEXT,
    decided_at TEXT,
    decided_by TEXT,
    decision_reason TEXT,
    reused_from_id INTEGER REFERENCES suggestions(id)  -- copied from a superseded version, same input
);
CREATE INDEX IF NOT EXISTS idx_suggestions_lookup ON suggestions (catalog_id, item_key, kind, input_hash);
CREATE INDEX IF NOT EXISTS idx_suggestions_version ON suggestions (version_id, status);

-- Accepted fixes. The uploaded row keeps the supplier's original value; this holds the current value.
CREATE TABLE IF NOT EXISTS corrections (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES items(id),
    field TEXT NOT NULL,
    original_value TEXT NOT NULL,
    value TEXT NOT NULL,
    suggestion_id INTEGER NOT NULL REFERENCES suggestions(id),
    carried_from_item_id INTEGER REFERENCES items(id),
    created_at TEXT NOT NULL,
    UNIQUE (item_id, field)
);

-- Every paid LLM call, with tokens and cost. counted_usd is what it charged to LLM_BUDGET_USD:
-- the estimated cost when usage is known, the worst case when it may have been billed unseen (timeouts).
CREATE TABLE IF NOT EXISTS llm_calls (
    id INTEGER PRIMARY KEY,
    ts TEXT NOT NULL,
    catalog_id INTEGER,
    item_id INTEGER,
    kind TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    served_model TEXT,
    outcome TEXT NOT NULL,            -- ok, error, timeout, refused, max_tokens
    billing TEXT NOT NULL,            -- usage, worst_case, none
    input_tokens INTEGER,
    output_tokens INTEGER,
    estimated_cost_usd TEXT,          -- decimal strings: money is never a float
    worst_case_usd TEXT NOT NULL,
    counted_usd TEXT NOT NULL,
    error TEXT
);

-- This database's own ID, so spend copied between databases is never counted twice.
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

-- Guided buying policy (F4). One preferred supplier per UNSPSC class (6 digits).
CREATE TABLE IF NOT EXISTS preferred_suppliers (
    unspsc_class TEXT PRIMARY KEY,
    supplier_id TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    updated_by TEXT NOT NULL
);

-- Spend thresholds: scope is 'global' or a 6-digit UNSPSC class. Amounts are decimal strings.
CREATE TABLE IF NOT EXISTS spend_thresholds (
    scope TEXT PRIMARY KEY,
    amount TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    updated_by TEXT NOT NULL
);

-- Purchase requests (F4/F5). Every value here was computed by the server at submission.
CREATE TABLE IF NOT EXISTS purchase_requests (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    item_id INTEGER NOT NULL REFERENCES items(id),
    catalog_id INTEGER NOT NULL,
    version_id INTEGER NOT NULL,
    supplier_id TEXT NOT NULL,
    supplier_part_id TEXT NOT NULL,
    description TEXT NOT NULL,
    unit_price TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    line_total TEXT NOT NULL,
    currency TEXT NOT NULL,
    threshold TEXT NOT NULL,
    threshold_scope TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('within_policy', 'needs_approval')),
    is_preferred INTEGER NOT NULL,
    is_contracted INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    ts TEXT NOT NULL,
    event_type TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    catalog_id INTEGER,
    version_id INTEGER,
    item_id INTEGER,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_type ON events (event_type);
"""


# Columns added after a table first shipped: added to existing databases on start-up.
MIGRATIONS = [
    ("suggestions", "reused_from_id", "INTEGER REFERENCES suggestions(id)"),
    ("catalog_versions", "content_sha256", "TEXT"),
    # Where a call was first recorded ("<database id>:<row id>"), for calls copied from another database.
    ("llm_calls", "origin", "TEXT"),
]


class Database:
    def __init__(self, path: str):
        self.path = path
        with self.connect() as conn:
            conn.executescript(SCHEMA)
            for table, column, definition in MIGRATIONS:
                columns = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
                if column not in columns:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_llm_calls_origin ON llm_calls (origin)")
            conn.execute("INSERT OR IGNORE INTO meta (key, value) VALUES ('db_id', ?)", (uuid.uuid4().hex,))

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """One connection per unit of work; commits on success, rolls back on error."""
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
