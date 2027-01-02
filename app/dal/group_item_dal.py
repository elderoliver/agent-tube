"""Data Access Layer for ``tblGroupTemplateItem``."""
from __future__ import annotations

import sqlite3


def create(conn: sqlite3.Connection, group_template_id: int, template_id: int, sort_order: int, now: str) -> int:
    cur = conn.execute(
        "INSERT INTO tblGroupTemplateItem (group_template_id, template_id, sort_order, created_at) "
        "VALUES (?, ?, ?, ?)",
        (group_template_id, template_id, sort_order, now),
    )
    return cur.lastrowid


def get_by_id(conn: sqlite3.Connection, item_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM tblGroupTemplateItem WHERE id = ?", (item_id,)
    ).fetchone()
    return dict(row) if row else None


def get_by_group_and_template(conn: sqlite3.Connection, group_template_id: int, template_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM tblGroupTemplateItem "
        "WHERE group_template_id = ? AND template_id = ?",
        (group_template_id, template_id),
    ).fetchone()
    return dict(row) if row else None


def list_by_group(conn: sqlite3.Connection, group_template_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM tblGroupTemplateItem WHERE group_template_id = ? "
        "ORDER BY sort_order ASC, id ASC",
        (group_template_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def update_sort_order(conn: sqlite3.Connection, item_id: int, sort_order: int) -> dict | None:
    cur = conn.execute(
        "UPDATE tblGroupTemplateItem SET sort_order = ? WHERE id = ?",
        (sort_order, item_id),
    )
    if cur.rowcount == 0:
        return None
    return get_by_id(conn, item_id)


def delete(conn: sqlite3.Connection, item_id: int) -> bool:
    cur = conn.execute("DELETE FROM tblGroupTemplateItem WHERE id = ?", (item_id,))
    return cur.rowcount > 0
