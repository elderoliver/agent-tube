"""Filesystem storage helpers for project folders."""
from __future__ import annotations

import shutil
from pathlib import Path

from app.config import PROJECTS_DIR

_SUBFOLDERS = ["source", "processed", "assets", "transcripts", "exports", "temp"]


def _project_dir(project_id: int) -> Path:
    return PROJECTS_DIR / str(project_id)


def create_project_folder(project_id: int) -> str:
    """Create the full folder structure for a project and return its path."""
    base = _project_dir(project_id)
    for sub in _SUBFOLDERS:
        (base / sub).mkdir(parents=True, exist_ok=True)
    return str(base)


def ensure_folders(project_id: int) -> str:
    """Idempotent folder creation (safe to call repeatedly)."""
    return create_project_folder(project_id)


def delete_project_folder(project_id: int) -> None:
    """Remove a project folder, guarding against path traversal."""
    base = _project_dir(project_id)
    if not base.exists():
        return
    if base.resolve().parent != PROJECTS_DIR.resolve():
        raise ValueError("Refusing to delete a folder outside the projects directory.")
    shutil.rmtree(base)
