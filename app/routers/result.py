"""Job Done endpoints (Step 10), including the final render trigger (Step 9).

The poster endpoint lives in :mod:`app.routers.upload`
(``GET /api/projects/{projectId}/poster``) and is reused by the result screen.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from app.dal import project_dal
from app.database import get_db
from app.errors import ApiError
from app.models.job import JobRead
from app.models.project import ProjectRead
from app.services import job_service, render_service, storage_service

router = APIRouter(prefix="/api/projects", tags=["result"])


def _project_or_404(conn: sqlite3.Connection, project_id: int) -> dict:
    row = project_dal.get_by_id(conn, project_id)
    if row is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "Project not found.")
    return row


def _final_file(path: Path, project: dict, summary: dict) -> dict:
    """Build the ``finalFile`` payload served by ``GET .../result``."""
    project_id = int(project["id"])
    try:
        version = int(path.stat().st_mtime)
    except OSError:
        version = 0
    base = f"/api/projects/{project_id}"
    return {
        "name": summary["name"],
        "size": summary["size"],
        "duration": round(float(summary["duration"]), 3),
        "width": int(summary["width"]),
        "height": int(summary["height"]),
        "fps": round(float(summary["fps"]), 3),
        "url": f"{base}/file",
        "downloadUrl": f"{base}/file?download=1",
        "posterUrl": f"{base}/poster?v={version}",
    }


@router.post("/{project_id}/job-done/start")
def start_job_done(
    project_id: int,
    force: bool = False,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """Start the final render of the project (idempotent).

    Returns the active job when a render is already running and the completed
    job when the final video already exists; ``force=true`` re-encodes the
    video even when a previous render is available.
    """
    _project_or_404(conn, project_id)
    data = render_service.start_render_job(conn, project_id, force=force)
    return {"data": data}


@router.get("/{project_id}/job-done/status")
def get_job_done_status(project_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """Return the latest ``EDIT_RENDER`` job state (polled by the UI)."""
    _project_or_404(conn, project_id)
    job = job_service.latest_job(conn, project_id, render_service.JOB_TYPE)
    if job is None:
        raise ApiError(404, "JOB_NOT_FOUND", "No render job has been started for this project.")
    data = JobRead.model_validate(job).model_dump(by_alias=True)
    data["jobId"] = job["id"]
    return {"data": data}


@router.get("/{project_id}/job-done/log")
def get_job_done_log(project_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """Return the render log entries of the last render (live log pane).

    When the persisted log is gone the latest render job is reported as a
    single history entry, so a reopened project still shows how it ended.
    """
    _project_or_404(conn, project_id)
    entries = render_service.render_log(project_id)
    if not entries:
        job = job_service.latest_job(conn, project_id, render_service.JOB_TYPE)
        if job is not None:
            entries = [render_service.job_log_entry(job)]
    return {"data": {"count": len(entries), "entries": entries}}


@router.post("/{project_id}/complete")
def complete_project(project_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """Finalize the project: ``step = 3`` and ``status = 'DONE'``."""
    _project_or_404(conn, project_id)
    project = render_service.finalize_project(conn, project_id)
    return {"data": ProjectRead.model_validate(project).model_dump(by_alias=True)}


@router.get("/{project_id}/result")
def get_result(project_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """Return the finalized project together with its final video details."""
    project = _project_or_404(conn, project_id)
    summary = render_service.final_file_summary(project)
    if summary is None:
        raise ApiError(
            404,
            "FINAL_FILE_NOT_FOUND",
            "The final video has not been rendered yet.",
        )
    return {
        "data": {
            "project": ProjectRead.model_validate(project).model_dump(by_alias=True),
            "finalFile": _final_file(summary["path"], project, summary),
        }
    }


@router.api_route("/{project_id}/file", methods=["GET", "HEAD"])
def get_final_file(
    project_id: int,
    download: bool = False,
    conn: sqlite3.Connection = Depends(get_db),
) -> FileResponse:
    """Stream the final video (HTTP Range is handled by Starlette's FileResponse).

    ``?download=1`` adds a ``Content-Disposition: attachment`` header so the
    browser saves the file instead of playing it inline.
    """
    project = _project_or_404(conn, project_id)
    path = render_service.final_file_path(project)
    if path is None or not path.is_file():
        raise ApiError(
            404,
            "FINAL_FILE_NOT_FOUND",
            "The final video has not been rendered yet.",
        )
    filename = f"{project.get('name') or f'project_{project_id}'}.mp4"
    if download:
        return FileResponse(path, media_type="video/mp4", filename=filename)
    return FileResponse(path, media_type="video/mp4")


@router.post("/{project_id}/cleanup")
def cleanup_temp(project_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """Delete the contents of the project ``temp`` folder only."""
    _project_or_404(conn, project_id)
    try:
        freed = storage_service.cleanup_temp(project_id)
    except Exception as exc:  # noqa: BLE001 - reported as a non-fatal warning
        raise ApiError(500, "CLEANUP_ERROR", f"Could not clean the temporary files: {exc}") from exc
    return {
        "data": {
            "freedBytes": int(freed),
            "freedMb": round(int(freed) / (1024 * 1024), 2),
            "message": (
                f"Removed {int(freed) / (1024 * 1024):.1f} MB of temporary files."
                if freed
                else "No temporary files to clean up."
            ),
        }
    }
