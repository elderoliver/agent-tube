"""Video upload endpoints (Step 6)."""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse

from app.config import MAX_UPLOAD_SIZE_BYTES
from app.dal import project_dal
from app.database import get_db
from app.errors import ApiError
from app.models.project import ProjectRead
from app.services import media_service, storage_service

logger = logging.getLogger("agenttube")

router = APIRouter(prefix="/api/projects", tags=["upload"])


def _project_or_404(conn, project_id: int) -> dict:
    row = project_dal.get_by_id(conn, project_id)
    if row is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "Project not found.")
    return row


def _upload_size(upload_file: UploadFile) -> int:
    f = upload_file.file
    pos = f.tell()
    f.seek(0, 2)
    size = f.tell()
    f.seek(pos)
    return size


def _remove_replaced(path: str | None, keep: set[str], root: Path) -> None:
    """Delete a previously stored file unless it is the newly saved one."""
    if not path:
        return
    try:
        p = Path(path).resolve()
    except Exception:
        return
    if str(p) in keep or not p.is_relative_to(root):
        return
    if p.exists():
        p.unlink(missing_ok=True)


@router.post("/{project_id}/upload", status_code=201)
def upload_video(project_id: int, file: UploadFile = File(...), conn=Depends(get_db)) -> dict:
    project = _project_or_404(conn, project_id)

    filename = file.filename or ""
    if not filename:
        raise ApiError(400, "VALIDATION_ERROR", "A file must be provided.")

    if not storage_service.allowed_video_extension(filename):
        raise ApiError(400, "INVALID_FILE_TYPE", "Unsupported video file type.")

    if _upload_size(file) > MAX_UPLOAD_SIZE_BYTES:
        raise ApiError(400, "FILE_TOO_LARGE", "File exceeds the maximum allowed size.")

    ext = Path(filename).suffix.lower()
    source_dir = storage_service.source_dir(project_id)
    destination = source_dir / f"original{ext}"

    try:
        bytes_written = storage_service.save_upload(file, destination)
    except Exception as exc:
        raise ApiError(500, "STORAGE_ERROR", f"Could not save upload: {exc}") from exc

    try:
        meta = media_service.extract_metadata(destination)
    except ImportError as ex:
        # A missing third-party dependency (e.g. MoviePy not installed in the
        # interpreter running the API) is a server misconfiguration, not a bad file.
        destination.unlink(missing_ok=True)
        logger.error("Media engine unavailable while reading %s: %s", destination, ex)
        raise ApiError(
            500,
            "MEDIA_ENGINE_UNAVAILABLE",
            f"Media engine is not available in this environment: {ex}",
        ) from ex
    except Exception as ex:
        destination.unlink(missing_ok=True)
        logger.warning("Could not read uploaded video %s: %s", destination, ex)
        raise ApiError(422, "UNREADABLE_VIDEO", "The uploaded file could not be read as a video.") from ex

    # Poster generation is best-effort; metadata extraction already succeeded.
    poster_path: str | None = None
    try:
        poster_path = media_service.generate_poster(destination, project_id)
    except Exception:
        poster_path = None

    keep: set[str] = {str(Path(destination).resolve())}
    if poster_path:
        keep.add(str(Path(poster_path).resolve()))
    root = source_dir.resolve()
    _remove_replaced(project["source_file"], keep, root)
    _remove_replaced(project["poster_path"], keep, root)

    # A new source video invalidates any transcript generated for the old one.
    try:
        storage_service.clear_transcripts(project_id)
    except OSError:
        pass

    fields = {
        "source_file": str(destination),
        "original_file_name": filename,
        "file_size": bytes_written,
        "poster_path": poster_path,
        "duration": meta["duration"],
        "width": meta["width"],
        "height": meta["height"],
        "fps": meta["fps"],
        "status": "UPLOADED",
    }
    row = project_dal.update(conn, project_id, fields)
    return {"data": ProjectRead.model_validate(row).model_dump(by_alias=True)}


@router.get("/{project_id}/poster")
def get_poster(project_id: int, conn=Depends(get_db)):
    """Serve the project poster image."""
    project = _project_or_404(conn, project_id)
    poster = project.get("poster_path")
    if not poster:
        raise ApiError(404, "POSTER_NOT_FOUND", "Poster not found.")
    try:
        p = Path(poster).resolve()
    except Exception:
        raise ApiError(404, "POSTER_NOT_FOUND", "Poster not found.")
    root = storage_service.source_dir(project_id).resolve()
    if not p.is_relative_to(root) or not p.is_file():
        raise ApiError(404, "POSTER_NOT_FOUND", "Poster not found.")
    return FileResponse(p, media_type="image/jpeg")
