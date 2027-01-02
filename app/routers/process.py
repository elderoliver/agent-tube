"""Pre-editing process endpoints (Step 8)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi import APIRouter, Depends

from app.dal import project_dal
from app.database import get_db
from app.errors import ApiError
from app.models.job import JobRead
from app.services import job_service, pre_edit_service, transcription_service

router = APIRouter(prefix="/api/projects", tags=["process"])

ANALYSIS_JOB_TYPE = "PRE_EDIT_ANALYSIS"

# Granularity used by the pre-editing process: timestamp every word.
PRE_EDIT_TRANSCRIPTION_MODE = transcription_service.MODE_WORD

# Pre-editing can only start once the process settings have been saved. The
# later statuses keep those settings, so a project that already rendered or
# finished can run the pre-editing process again (and keep showing its result).
_STARTABLE_STATUSES = {
    "SETTINGS_SAVED",
    "PRE_EDIT_ANALYZING",
    "PRE_EDIT_REVIEW",
    "PRE_EDIT_RENDERING",
    "PRE_EDIT_DONE",
    "EDIT_ANALYZING",
    "EDIT_REVIEW",
    "EDIT_RENDERING",
    "EDIT_DONE",
    "DONE",
}


def _project_or_404(conn: sqlite3.Connection, project_id: int) -> dict:
    row = project_dal.get_by_id(conn, project_id)
    if row is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "Project not found.")
    return row


@router.post("/{project_id}/pre-edit/start")
def start_pre_edit(
    project_id: int,
    mode: str = PRE_EDIT_TRANSCRIPTION_MODE,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """Start the pre-editing analysis (Whisper transcription + AI suggestions).

    ``mode`` selects the timestamp granularity (``word`` by default for
    pre-editing, or ``sentence``).

    Idempotent: returns the active job when one is already running, and the
    completed job when both the transcript (with the requested mode) and the
    AI suggestion already exist. When the transcript exists but the AI
    suggestion is missing, only the suggestion is generated. Otherwise a new
    ``PRE_EDIT_ANALYSIS`` job is created and executed in the background.
    """
    try:
        transcription_mode = transcription_service.normalize_mode(mode)
    except ValueError as exc:
        raise ApiError(400, "INVALID_TRANSCRIPTION_MODE", str(exc)) from exc

    project = _project_or_404(conn, project_id)

    status = project.get("status") or ""
    if status not in _STARTABLE_STATUSES:
        raise ApiError(
            400,
            "SETTINGS_REQUIRED",
            "Save the process settings before starting the pre-editing process.",
        )

    source = project.get("source_file")
    if not source:
        raise ApiError(400, "SOURCE_FILE_REQUIRED", "Upload a video before starting pre-editing.")
    video = Path(source)
    if not video.is_file():
        raise ApiError(
            400,
            "SOURCE_FILE_MISSING",
            "The project source video could not be found on disk.",
        )

    latest = job_service.latest_job(conn, project_id, ANALYSIS_JOB_TYPE)
    if latest is not None and latest["status"] in job_service.ACTIVE_STATUSES:
        return {"data": {"jobId": latest["id"], "status": latest["status"]}}

    existing = transcription_service.read_transcript(project_id)
    if existing is not None and existing.mode == transcription_mode:
        suggestion = pre_edit_service.read_suggestion(project_id, existing, conn=conn)
        if suggestion is not None:
            if latest is not None and latest["status"] == "SUCCESS":
                job = latest
            else:
                job = job_service.create_completed_job(
                    conn,
                    project_id,
                    ANALYSIS_JOB_TYPE,
                    "Transcription and AI suggestions already available.",
                )
            return {"data": {"jobId": job["id"], "status": job["status"]}}

        # The transcript is already available; only the AI suggestion is missing.
        job = job_service.create_job(conn, project_id, ANALYSIS_JOB_TYPE)
        # Commit before the worker thread starts so it always finds the job row.
        conn.commit()
        job_service.run_in_background(
            job["id"],
            lambda worker_conn, job_id: pre_edit_service.run_suggestion_job(
                worker_conn,
                job_id,
                project_id,
            ),
        )
        return {"data": {"jobId": job["id"], "status": job["status"]}}

    job = job_service.create_job(conn, project_id, ANALYSIS_JOB_TYPE)
    # Commit before the worker thread starts so it always finds the job row.
    conn.commit()
    job_service.run_in_background(
        job["id"],
        lambda worker_conn, job_id: pre_edit_service.run_pre_edit_job(
            worker_conn,
            job_id,
            project_id,
            str(video),
            mode=transcription_mode,
        ),
    )
    return {"data": {"jobId": job["id"], "status": job["status"]}}


@router.get("/{project_id}/pre-edit/status")
def get_pre_edit_status(project_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """Return the latest pre-editing job state (polled by the UI)."""
    _project_or_404(conn, project_id)
    job = job_service.latest_job(conn, project_id, ANALYSIS_JOB_TYPE)
    if job is None:
        raise ApiError(404, "JOB_NOT_FOUND", "No pre-editing job has been started for this project.")
    data = JobRead.model_validate(job).model_dump(by_alias=True)
    data["jobId"] = job["id"]
    return {"data": data}


@router.get("/{project_id}/pre-edit/transcript")
def get_pre_edit_transcript(project_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """Return the saved Whisper transcript, or ``null`` when not generated yet."""
    _project_or_404(conn, project_id)
    transcript = transcription_service.read_transcript(project_id)
    data = transcript.model_dump(by_alias=True) if transcript is not None else None
    return {"data": data}


@router.get("/{project_id}/pre-edit/suggestion")
def get_pre_edit_suggestion(project_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """Return the saved AI suggestion for the current transcript, or ``null``."""
    _project_or_404(conn, project_id)
    suggestion = pre_edit_service.read_suggestion(project_id, conn=conn)
    return {"data": suggestion}
