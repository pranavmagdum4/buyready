"""SQLite storage. Every item row has its own internal ID; the business key is not a DB key."""

from __future__ import annotations

import sqlite3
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


class Database:
    def __init__(self, path: str):
        self.path = path
        with self.connect() as conn:
            conn.executescript(SCHEMA)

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
