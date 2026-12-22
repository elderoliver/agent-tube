"""Data Access Layer for ``tblTemplateResource``."""
from __future__ import annotations

import sqlite3

from app.utils import utc_now_iso

_UPDATABLE_COLUMNS = [
    "type",
    "prompt",
    "file_path",
    "size_x",
    "size_y",
    "position_x",
    "position_y",
    "sort_order",
    "time_ini",
]


def create(
    conn: sqlite3.Connection,
    template_id: int,
    type_: str,
    prompt: str | None,
    file_path: str | None,
    size_x: int | None,
    size_y: int | None,
    position_x: float | None,
    position_y: float | None,
    sort_order: int | None,
    time_ini: str | None,
    now: str,
) -> int:
    cur = conn.execute(
        "INSERT INTO tblTemplateResource "
        "(template_id, type, prompt, file_path, size_x, size_y, position_x, position_y, sort_order, time_ini, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (template_id, type_, prompt, file_path, size_x, size_y, position_x, position_y, sort_order, time_ini, now, now),
    )
    return cur.lastrowid


def get_by_id(conn: sqlite3.Connection, resource_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM tblTemplateResource WHERE id = ?", (resource_id,)
    ).fetchone()
    return dict(row) if row else None


def list_by_template(conn: sqlite3.Connection, template_id: int) -> list[dict]:
    # sort_order is nullable: resources without an order are listed last.
    rows = conn.execute(
        "SELECT * FROM tblTemplateResource WHERE template_id = ? "
        "ORDER BY sort_order IS NULL, sort_order ASC, id ASC",
        (template_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def update(conn: sqlite3.Connection, resource_id: int, fields: dict) -> dict | None:
    if not fields:
        return get_by_id(conn, resource_id)
    clean = {k: v for k, v in fields.items() if k in _UPDATABLE_COLUMNS}
    if not clean:
        return get_by_id(conn, resource_id)
    clean["updated_at"] = utc_now_iso()
    assignments = ", ".join(f"{k} = ?" for k in clean)
    params = list(clean.values()) + [resource_id]
    cur = conn.execute(
        f"UPDATE tblTemplateResource SET {assignments} WHERE id = ?", params
    )
    if cur.rowcount == 0:
        return None
    return get_by_id(conn, resource_id)


def delete(conn: sqlite3.Connection, resource_id: int) -> bool:
    cur = conn.execute("DELETE FROM tblTemplateResource WHERE id = ?", (resource_id,))
    return cur.rowcount > 0
