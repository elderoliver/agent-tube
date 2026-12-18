"""Data Access Layer for ``tblJob``."""
from __future__ import annotations

import sqlite3

from app.utils import utc_now_iso

_UPDATABLE_COLUMNS = ("status", "progress", "message", "error", "started_at", "finished_at")


def create(conn: sqlite3.Connection, project_id: int, job_type: str, now: str) -> int:
    cur = conn.execute(
        "INSERT INTO tblJob (project_id, job_type, status, progress, created_at, updated_at) "
        "VALUES (?, ?, 'PENDING', 0, ?, ?)",
        (project_id, job_type, now, now),
    )
    return cur.lastrowid


def get_by_id(conn: sqlite3.Connection, job_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM tblJob WHERE id = ?", (job_id,)).fetchone()
    return dict(row) if row else None


def latest_for_project(
    conn: sqlite3.Connection,
    project_id: int,
    job_type: str | None = None,
) -> dict | None:
    """Return the most recent job for a project (optionally filtered by type)."""
    if job_type is None:
        row = conn.execute(
            "SELECT * FROM tblJob WHERE project_id = ? ORDER BY id DESC LIMIT 1",
            (project_id,),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM tblJob WHERE project_id = ? AND job_type = ? "
            "ORDER BY id DESC LIMIT 1",
            (project_id, job_type),
        ).fetchone()
    return dict(row) if row else None


def latest_with_status(
    conn: sqlite3.Connection,
    project_id: int,
    job_type: str,
    status: str,
) -> dict | None:
    """Return the most recent job of a type that finished with ``status``."""
    row = conn.execute(
        "SELECT * FROM tblJob WHERE project_id = ? AND job_type = ? AND status = ? "
        "ORDER BY id DESC LIMIT 1",
        (project_id, job_type, status),
    ).fetchone()
    return dict(row) if row else None


def list_active(conn: sqlite3.Connection) -> list[dict]:
    """Return every job still marked PENDING or RUNNING."""
    rows = conn.execute(
        "SELECT * FROM tblJob WHERE status IN ('PENDING', 'RUNNING') ORDER BY id ASC"
    ).fetchall()
    return [dict(row) for row in rows]


def update(conn: sqlite3.Connection, job_id: int, fields: dict) -> dict | None:
    """Update whitelisted columns of a job and return the refreshed row."""
    updates: list[str] = []
    values: list = []
    for column in _UPDATABLE_COLUMNS:
        if column in fields:
            updates.append(f"{column} = ?")
            values.append(fields[column])
    if not updates:
        return get_by_id(conn, job_id)
    updates.append("updated_at = ?")
    values.append(utc_now_iso())
    values.append(job_id)
    cur = conn.execute(f"UPDATE tblJob SET {', '.join(updates)} WHERE id = ?", values)
    if cur.rowcount == 0:
        return None
    return get_by_id(conn, job_id)
