"""Data Access Layer for ``tblTemplate``."""
from __future__ import annotations

import sqlite3

from app.utils import utc_now_iso

_COLUMNS = [
    "project_id",
    "name",
    "duration",
    "prompt",
    "transparency",
    "size_x",
    "size_y",
    "keep_audio",
    "cut_video",
]
_UPDATABLE_COLUMNS = list(_COLUMNS)


def table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ).fetchone()
    return row is not None


def create(conn: sqlite3.Connection, fields: dict, now: str) -> int:
    clean = {k: v for k, v in fields.items() if k in _COLUMNS}
    clean["created_at"] = now
    clean["updated_at"] = now
    columns = ", ".join(clean.keys())
    placeholders = ", ".join("?" for _ in clean)
    cur = conn.execute(
        f"INSERT INTO tblTemplate ({columns}) VALUES ({placeholders})", list(clean.values())
    )
    return cur.lastrowid


def get_by_id(conn: sqlite3.Connection, template_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM tblTemplate WHERE id = ?", (template_id,)
    ).fetchone()
    return dict(row) if row else None


def list_all(conn: sqlite3.Connection) -> list[dict]:
    has_effects = table_exists(conn, "tblTemplateEffects")
    effect_expr = (
        "(SELECT COUNT(*) FROM tblTemplateEffects e WHERE e.template_id = t.id)"
        if has_effects
        else "0"
    )
    sql = (
        "SELECT t.*, "
        "(SELECT COUNT(*) FROM tblTemplateResource r WHERE r.template_id = t.id) AS resource_count, "
        f"{effect_expr} AS effect_count "
        "FROM tblTemplate t "
        "ORDER BY t.name ASC"
    )
    rows = conn.execute(sql).fetchall()
    return [dict(row) for row in rows]


def list_by_project(conn: sqlite3.Connection, project_id: int) -> list[dict]:
    """List the templates generated for ``project_id`` in id order."""
    rows = conn.execute(
        "SELECT * FROM tblTemplate WHERE project_id = ? ORDER BY id ASC", (project_id,)
    ).fetchall()
    return [dict(row) for row in rows]


def update(conn: sqlite3.Connection, template_id: int, fields: dict) -> dict | None:
    if not fields:
        return get_by_id(conn, template_id)
    clean = {k: v for k, v in fields.items() if k in _UPDATABLE_COLUMNS}
    if not clean:
        return get_by_id(conn, template_id)
    clean["updated_at"] = utc_now_iso()
    assignments = ", ".join(f"{k} = ?" for k in clean)
    params = list(clean.values()) + [template_id]
    cur = conn.execute(f"UPDATE tblTemplate SET {assignments} WHERE id = ?", params)
    if cur.rowcount == 0:
        return None
    return get_by_id(conn, template_id)


def delete(conn: sqlite3.Connection, template_id: int) -> bool:
    cur = conn.execute("DELETE FROM tblTemplate WHERE id = ?", (template_id,))
    return cur.rowcount > 0
