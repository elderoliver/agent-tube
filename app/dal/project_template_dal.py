"""Data Access Layer for ``tblProjectTemplate``."""
from __future__ import annotations

import sqlite3

from app.utils import utc_now_iso


def create(
    conn: sqlite3.Connection,
    project_id: int,
    template_id: int,
    phase: int,
    sort_order: int,
    now: str,
) -> int:
    cur = conn.execute(
        "INSERT INTO tblProjectTemplate "
        "(project_id, template_id, phase, approved, removed, sort_order, created_at) "
        "VALUES (?, ?, ?, 0, 0, ?, ?)",
        (project_id, template_id, phase, sort_order, now),
    )
    return cur.lastrowid


def list_by_project(conn: sqlite3.Connection, project_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM tblProjectTemplate WHERE project_id = ? "
        "ORDER BY sort_order ASC, id ASC",
        (project_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def delete_by_project(conn: sqlite3.Connection, project_id: int) -> int:
    cur = conn.execute("DELETE FROM tblProjectTemplate WHERE project_id = ?", (project_id,))
    return cur.rowcount


def replace_selection(
    conn: sqlite3.Connection,
    project_id: int,
    items: list[tuple[int, int, int]],
) -> None:
    """Replace the project's selection.

    ``items`` is an ordered list of ``(template_id, phase, sort_order)`` tuples.
    """
    delete_by_project(conn, project_id)
    now = utc_now_iso()
    for template_id, phase, sort_order in items:
        create(conn, project_id, template_id, phase, sort_order, now)


def update_approval(
    conn: sqlite3.Connection,
    project_template_id: int,
    approved: bool,
    removed: bool,
) -> dict | None:
    cur = conn.execute(
        "UPDATE tblProjectTemplate SET approved = ?, removed = ? WHERE id = ?",
        (1 if approved else 0, 1 if removed else 0, project_template_id),
    )
    if cur.rowcount == 0:
        return None
    row = conn.execute(
        "SELECT * FROM tblProjectTemplate WHERE id = ?", (project_template_id,)
    ).fetchone()
    return dict(row) if row else None
