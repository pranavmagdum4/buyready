"""Event log (PRD US-6.1). Every key action is written here; metrics are computed from it."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def log_event(
    conn: sqlite3.Connection,
    event_type: str,
    actor_role: str,
    *,
    catalog_id: int | None = None,
    version_id: int | None = None,
    item_id: int | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        "INSERT INTO events (ts, event_type, actor_role, catalog_id, version_id, item_id, payload)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (now_iso(), event_type, actor_role, catalog_id, version_id, item_id,
         json.dumps(payload or {}, sort_keys=True)),
    )
