"""Filesystem storage helpers for project folders and template resources."""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from app.config import ASSETS_DIR, PROJECTS_DIR

_SUBFOLDERS = ["source", "processed", "assets", "transcripts", "exports", "temp"]


def _project_dir(project_id: int) -> Path:
    return PROJECTS_DIR / str(project_id)


def source_dir(project_id: int) -> Path:
    """Return the project's ``source`` folder path (created if missing)."""
    base = _project_dir(project_id) / "source"
    base.mkdir(parents=True, exist_ok=True)
    return base


def transcripts_dir(project_id: int) -> Path:
    """Return the project's ``transcripts`` folder path (created if missing)."""
    base = _project_dir(project_id) / "transcripts"
    base.mkdir(parents=True, exist_ok=True)
    return base


def assets_dir(project_id: int) -> Path:
    """Return the project's ``assets`` folder path (created if missing).

    Downloaded media (for example SerpAPI results for ``PROMPT_*`` resources)
    is stored here.
    """
    base = _project_dir(project_id) / "assets"
    base.mkdir(parents=True, exist_ok=True)
    return base


def project_dir(project_id: int) -> Path:
    """Return the project's root folder path (created if missing)."""
    base = _project_dir(project_id)
    base.mkdir(parents=True, exist_ok=True)
    return base


def exports_dir(project_id: int) -> Path:
    """Return the project's ``exports`` folder path (created if missing).

    The final rendered video (Step 10) is written to this folder.
    """
    base = _project_dir(project_id) / "exports"
    base.mkdir(parents=True, exist_ok=True)
    return base


def temp_dir(project_id: int) -> Path:
    """Return the project's ``temp`` folder path (created if missing)."""
    base = _project_dir(project_id) / "temp"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _folder_size(path: Path) -> int:
    """Return the total size in bytes of every file inside ``path``."""
    total = 0
    for item in path.rglob("*"):
        if item.is_file():
            try:
                total += item.stat().st_size
            except OSError:
                continue
    return total


def cleanup_temp(project_id: int) -> int:
    """Delete everything inside the project's ``temp`` folder.

    Only the ``temp`` folder is touched: the source video, the generated assets
    and the rendered exports are never removed. Returns the number of bytes
    freed. Raises ``OSError`` when a file cannot be removed (the caller turns
    that into an ``CLEANUP_ERROR`` API error).
    """
    folder = _project_dir(project_id) / "temp"
    if not folder.exists():
        return 0
    removed = 0
    for item in list(folder.iterdir()):
        if item.is_dir():
            size = _folder_size(item)
            shutil.rmtree(item)
            removed += size
        else:
            size = item.stat().st_size
            item.unlink()
            removed += size
    return removed


def get_file_info(path: str | Path | None) -> dict:
    """Return ``{name, size}`` for ``path``; ``size`` is ``None`` if missing."""
    if not path:
        return {"name": None, "size": None}
    candidate = Path(path)
    name = candidate.name
    try:
        return {"name": name, "size": candidate.stat().st_size if candidate.is_file() else None}
    except OSError:
        return {"name": name, "size": None}


def clear_transcripts(project_id: int) -> None:
    """Delete every saved transcript file for a project.

    Used when the source video is replaced so stale transcripts are never served.
    """
    folder = _project_dir(project_id) / "transcripts"
    if not folder.exists():
        return
    for item in folder.iterdir():
        if item.is_file():
            item.unlink(missing_ok=True)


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


_EXTENSIONS = {
    "IMAGE": {".png", ".jpg", ".jpeg", ".webp", ".gif"},
    "VIDEO": {".mp4", ".mov", ".avi", ".mkv", ".webm"},
    "AUDIO": {".mp3", ".wav", ".m4a", ".flac", ".ogg"},
    "PROMPT_IMAGE": set(),
    "PROMPT_VIDEO": set(),
    "PROMPT_AUDIO": set(),
}
_ALL_EXTENSIONS = {ext for exts in _EXTENSIONS.values() for ext in exts}


def allowed_extensions(resource_type: str) -> set[str]:
    """Return the allowed file extensions for a template resource type."""
    return _EXTENSIONS.get(resource_type, set())


_VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".mpeg", ".mpg"}


def allowed_video_extension(filename: str) -> bool:
    """Return True when ``filename`` ends in a supported video extension."""
    return Path(filename or "").suffix.lower() in _VIDEO_EXTENSIONS


def save_template_resource_file(template_id: int, upload_file) -> str:
    """Save an uploaded template resource under ``data/assets/templates/{id}/``.

    Returns the absolute path. Raises ``ValueError`` for an unsupported extension.
    """
    filename = upload_file.filename or ""
    ext = Path(filename).suffix.lower()
    if ext not in _ALL_EXTENSIONS:
        raise ValueError(f"Unsupported file extension: {ext or '(none)'}")
    folder = ASSETS_DIR / "templates" / str(template_id)
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{uuid.uuid4().hex}{ext}"
    with dest.open("wb") as out:
        while True:
            chunk = upload_file.file.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
    return str(dest)


def save_upload(upload_file, destination) -> int:
    """Chunked copy of an uploaded file to ``destination``; returns bytes written."""
    dest = Path(destination)
    dest.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    with dest.open("wb") as out:
        while True:
            chunk = upload_file.file.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
            total += len(chunk)
    return total


def _is_resource_file_path(p: Path) -> bool:
    """True when ``p`` is inside the template assets tree or a project assets folder."""
    templates_root = (ASSETS_DIR / "templates").resolve()
    if p.is_relative_to(templates_root):
        return True
    projects_root = PROJECTS_DIR.resolve()
    if not p.is_relative_to(projects_root):
        return False
    parts = p.relative_to(projects_root).parts
    # data/projects/{projectId}/assets/...
    return len(parts) >= 3 and parts[1] == "assets"


def resolve_template_resource_file(path: str | None) -> Path | None:
    """Resolve a locally-stored template resource file for serving.

    Returns ``None`` for remote URLs, missing files, or paths outside the
    template assets tree and the project assets folders.
    """
    if not path or path.startswith(("http://", "https://")):
        return None
    try:
        p = Path(path).resolve()
    except Exception:
        return None
    if _is_resource_file_path(p) and p.is_file():
        return p
    return None


def delete_template_resource_file(path: str | None) -> None:
    """Delete a locally-stored resource file (ignores URLs and out-of-tree paths)."""
    if not path or path.startswith(("http://", "https://")):
        return
    try:
        p = Path(path).resolve()
    except Exception:
        return
    if _is_resource_file_path(p) and p.exists():
        p.unlink(missing_ok=True)


def delete_project_asset_file(project_id: int, path: str | None) -> None:
    """Delete a downloaded asset living inside the project's ``assets`` folder.

    Files outside that folder (for example uploads shared with the source
    template under ``data/assets/templates``) are left untouched.
    """
    if not path or path.startswith(("http://", "https://")):
        return
    try:
        p = Path(path).resolve()
    except Exception:
        return
    assets_root = (_project_dir(project_id) / "assets").resolve()
    if p.is_relative_to(assets_root) and p.exists():
        p.unlink(missing_ok=True)
