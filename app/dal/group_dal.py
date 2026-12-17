"""Data Access Layer for ``tblGroupTemplate``."""
from __future__ import annotations

import sqlite3

from app.utils import utc_now_iso

_UPDATABLE_COLUMNS = ["name", "description"]


def create(conn: sqlite3.Connection, name: str, description: str | None, now: str) -> int:
    cur = conn.execute(
        "INSERT INTO tblGroupTemplate (name, description, created_at, updated_at) "
        "VALUES (?, ?, ?, ?)",
        (name, description, now, now),
    )
    return cur.lastrowid


def get_by_id(conn: sqlite3.Connection, group_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM tblGroupTemplate WHERE id = ?", (group_id,)
    ).fetchone()
    return dict(row) if row else None


def get_by_name(conn: sqlite3.Connection, name: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM tblGroupTemplate WHERE name = ?", (name,)
    ).fetchone()
    return dict(row) if row else None


def list_all_with_counts(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT g.*, COUNT(i.id) AS template_count
        FROM tblGroupTemplate g
        LEFT JOIN tblGroupTemplateItem i ON i.group_template_id = g.id
        GROUP BY g.id
        ORDER BY g.name ASC
        """
    ).fetchall()
    return [dict(row) for row in rows]


def update(conn: sqlite3.Connection, group_id: int, fields: dict) -> dict | None:
    """Update known columns only, always refreshing ``updated_at``."""
    if not fields:
        return get_by_id(conn, group_id)
    clean = {key: value for key, value in fields.items() if key in _UPDATABLE_COLUMNS}
    if not clean:
        return get_by_id(conn, group_id)
    clean["updated_at"] = utc_now_iso()
    assignments = ", ".join(f"{key} = ?" for key in clean)
    params = list(clean.values()) + [group_id]
    cur = conn.execute(
        f"UPDATE tblGroupTemplate SET {assignments} WHERE id = ?", params
    )
    if cur.rowcount == 0:
        return None
    return get_by_id(conn, group_id)


def delete(conn: sqlite3.Connection, group_id: int) -> bool:
    cur = conn.execute("DELETE FROM tblGroupTemplate WHERE id = ?", (group_id,))
    return cur.rowcount > 0
