"""Data Access Layer for ``tblTemplateEffects`` and ``tblResourceEffects``."""
from __future__ import annotations

import sqlite3

_TEMPLATE_TABLE = "tblTemplateEffects"
_RESOURCE_TABLE = "tblResourceEffects"


def _table(kind: str) -> str:
    if kind == "template":
        return _TEMPLATE_TABLE
    if kind == "resource":
        return _RESOURCE_TABLE
    raise ValueError(f"Unknown effect kind: {kind}")


def _fk_column(kind: str) -> str:
    return "template_id" if kind == "template" else "template_resource_id"


def insert(
    conn: sqlite3.Connection,
    kind: str,
    fk_id: int,
    effect_name: str,
    params: list[str],
    now: str,
) -> int:
    table = _table(kind)
    fk = _fk_column(kind)
    padded = (list(params) + [None, None, None, None])[:4]
    cur = conn.execute(
        f"INSERT INTO {table} ({fk}, effect_name, parameter_1, parameter_2, parameter_3, parameter_4, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (fk_id, effect_name, *padded, now),
    )
    return cur.lastrowid


def list_by(conn: sqlite3.Connection, kind: str, fk_id: int) -> list[dict]:
    table = _table(kind)
    fk = _fk_column(kind)
    rows = conn.execute(
        f"SELECT * FROM {table} WHERE {fk} = ? ORDER BY id ASC", (fk_id,)
    ).fetchall()
    return [dict(row) for row in rows]


def get_by_id(conn: sqlite3.Connection, kind: str, effect_id: int) -> dict | None:
    table = _table(kind)
    row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (effect_id,)).fetchone()
    return dict(row) if row else None


def delete(conn: sqlite3.Connection, kind: str, effect_id: int) -> bool:
    table = _table(kind)
    cur = conn.execute(f"DELETE FROM {table} WHERE id = ?", (effect_id,))
    return cur.rowcount > 0
