"""Data Access Layer for ``tblProject``."""
from __future__ import annotations

import sqlite3

from app.utils import utc_now_iso

# Columns that may be updated via the generic ``update`` helper.
_UPDATABLE_COLUMNS = [
    "name",
    "source_file",
    "folder_path",
    "original_file_name",
    "file_size",
    "poster_path",
    "step",
    "status",
    "agent_id",
    "group_template_id",
    "video_prompt",
    "audio_prompt",
    "cut_duration",
    "output_width",
    "output_height",
    "keep_audio",
    "export_fps",
    "export_codec",
    "export_audio_codec",
    "export_bitrate",
    "duration",
    "width",
    "height",
    "fps",
    "has_audio",
]


def create(conn: sqlite3.Connection, name: str, now: str) -> int:
    """Insert a new project row and return its id (folder_path is filled later)."""
    cur = conn.execute(
        "INSERT INTO tblProject (name, folder_path, created_at, updated_at) "
        "VALUES (?, ?, ?, ?)",
        (name, "", now, now),
    )
    return cur.lastrowid


def get_by_id(conn: sqlite3.Connection, project_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM tblProject WHERE id = ?", (project_id,)
    ).fetchone()
    return dict(row) if row else None


def list_all(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM tblProject ORDER BY updated_at DESC"
    ).fetchall()
    return [dict(row) for row in rows]


def update(conn: sqlite3.Connection, project_id: int, fields: dict) -> dict | None:
    """Update known columns only, always refreshing ``updated_at``."""
    if not fields:
        return get_by_id(conn, project_id)
    clean = {key: value for key, value in fields.items() if key in _UPDATABLE_COLUMNS}
    if not clean:
        return get_by_id(conn, project_id)
    clean["updated_at"] = utc_now_iso()
    assignments = ", ".join(f"{key} = ?" for key in clean)
    params = list(clean.values()) + [project_id]
    cur = conn.execute(
        f"UPDATE tblProject SET {assignments} WHERE id = ?", params
    )
    if cur.rowcount == 0:
        return None
    return get_by_id(conn, project_id)


def delete(conn: sqlite3.Connection, project_id: int) -> bool:
    cur = conn.execute("DELETE FROM tblProject WHERE id = ?", (project_id,))
    return cur.rowcount > 0
