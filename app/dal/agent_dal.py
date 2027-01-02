"""Data Access Layer for ``tblAgent``."""
from __future__ import annotations

import sqlite3

from app.utils import utc_now_iso

# Columns that may be updated via the generic ``update`` helper.
_UPDATABLE_COLUMNS = ["name", "api_vendor", "model", "effort", "prompt"]


def create(
    conn: sqlite3.Connection,
    name: str,
    api_vendor: str,
    model: str,
    effort: str,
    prompt: str,
    now: str,
) -> int:
    """Insert a new agent row and return its id."""
    cur = conn.execute(
        "INSERT INTO tblAgent (name, api_vendor, model, effort, prompt, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (name, api_vendor, model, effort, prompt, now, now),
    )
    return cur.lastrowid


def get_by_id(conn: sqlite3.Connection, agent_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM tblAgent WHERE id = ?", (agent_id,)
    ).fetchone()
    return dict(row) if row else None


def get_by_name(conn: sqlite3.Connection, name: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM tblAgent WHERE name = ?", (name,)
    ).fetchone()
    return dict(row) if row else None


def list_all(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM tblAgent ORDER BY name ASC"
    ).fetchall()
    return [dict(row) for row in rows]


def update(conn: sqlite3.Connection, agent_id: int, fields: dict) -> dict | None:
    """Update known columns only, always refreshing ``updated_at``."""
    if not fields:
        return get_by_id(conn, agent_id)
    clean = {key: value for key, value in fields.items() if key in _UPDATABLE_COLUMNS}
    if not clean:
        return get_by_id(conn, agent_id)
    clean["updated_at"] = utc_now_iso()
    assignments = ", ".join(f"{key} = ?" for key in clean)
    params = list(clean.values()) + [agent_id]
    cur = conn.execute(
        f"UPDATE tblAgent SET {assignments} WHERE id = ?", params
    )
    if cur.rowcount == 0:
        return None
    return get_by_id(conn, agent_id)


def delete(conn: sqlite3.Connection, agent_id: int) -> bool:
    cur = conn.execute("DELETE FROM tblAgent WHERE id = ?", (agent_id,))
    return cur.rowcount > 0
