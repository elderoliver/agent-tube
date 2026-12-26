"""Final render orchestration (Step 9 apply / Step 10 Job Done).

This service glues the MoviePy renderer (:mod:`app.services.moviepy_service`)
to the database: it loads the project's generated templates, runs the render in
a background ``EDIT_RENDER`` job, keeps the render log available for the live
log pane and stores the produced MP4 as the project's ``source_file``. The
Job Done step then finalizes the project (``step = 3``, ``status = 'DONE'``).
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

from app.dal import effect_dal, project_dal, resource_dal, template_dal
from app.errors import ApiError
from app.services import job_service, media_service, moviepy_service, storage_service

logger = logging.getLogger("agenttube")

#: ``tblJob.job_type`` used for the final render (Step 9 apply and Step 10).
JOB_TYPE = "EDIT_RENDER"

#: Maximum number of render log entries kept per project.
_LOG_LIMIT = 500

#: In-memory render logs keyed by project id (``{projectId: [entry, ...]}``).
_logs: dict[int, list[dict]] = {}
_log_lock = threading.Lock()

ProgressCallback = Callable[[int, str], None]


# --- Templates ----------------------------------------------------------------


def load_project_templates(conn: sqlite3.Connection, project_id: int) -> list[dict]:
    """Return the project's generated templates (id order) with nested rows.

    Every template dict carries its ``tblTemplateEffects`` rows as ``effects``
    and its ``tblTemplateResource`` rows (each with its ``tblResourceEffects``
    rows as ``effects``) as ``resources``.
    """
    templates: list[dict] = []
    for row in template_dal.list_by_project(conn, project_id):
        template = dict(row)
        template["effects"] = effect_dal.list_by(conn, "template", template["id"])
        resources: list[dict] = []
        for resource in resource_dal.list_by_template(conn, template["id"]):
            item = dict(resource)
            item["effects"] = effect_dal.list_by(conn, "resource", item["id"])
            resources.append(item)
        template["resources"] = resources
        templates.append(template)
    return templates


# --- Render log ---------------------------------------------------------------


def _log_file(project_id: int) -> Path:
    return storage_service.exports_dir(project_id) / "render_log.json"


def _stamp(entry: dict) -> dict:
    """Return ``entry`` with a wall-clock ``time`` (``HH:MM:SS``) filled in."""
    item = dict(entry)
    if not item.get("time"):
        item["time"] = datetime.now().strftime("%H:%M:%S")
    return item


def clear_render_log(project_id: int) -> None:
    """Drop the in-memory render log of ``project_id`` (a new render started)."""
    with _log_lock:
        _logs[int(project_id)] = []


def append_render_log(project_id: int, entry: dict) -> dict:
    """Append one entry to the in-memory render log of ``project_id``."""
    stamped = _stamp(entry)
    with _log_lock:
        entries = _logs.setdefault(int(project_id), [])
        entries.append(stamped)
        if len(entries) > _LOG_LIMIT:
            del entries[:-_LOG_LIMIT]
    return stamped


def _persist_render_log(project_id: int) -> None:
    """Best-effort save of the render log next to the exported video."""
    with _log_lock:
        entries = list(_logs.get(int(project_id)) or [])
    if not entries:
        return
    try:
        target = _log_file(project_id)
        target.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001 - logging must never fail a render
        logger.warning("Could not persist the render log of project %s: %s", project_id, exc)


def render_log(project_id: int) -> list[dict]:
    """Return the render log of ``project_id`` (memory first, then the file)."""
    with _log_lock:
        entries = list(_logs.get(int(project_id)) or [])
    if entries:
        return entries
    try:
        path = _log_file(project_id)
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [item for item in data if isinstance(item, dict)]
    except Exception as exc:  # noqa: BLE001 - a broken log file is not an error
        logger.warning("Could not read the render log of project %s: %s", project_id, exc)
    return []


def _time_label(stamp: str | None) -> str | None:
    """Return ``HH:MM:SS`` (local time) for an ISO timestamp of ``tblJob``."""
    if not stamp:
        return None
    try:
        moment = datetime.fromisoformat(str(stamp))
    except ValueError:
        return None
    if moment.tzinfo is not None:
        moment = moment.astimezone()
    return moment.strftime("%H:%M:%S")


def job_log_entry(job: dict) -> dict:
    """Build a render log entry from a job row.

    Fallback used when the persisted render log is gone (a cleaned exports
    folder, a fresh server, ...) so the job history pane still shows how the
    last final render ended.
    """
    status = str(job.get("status") or "").upper()
    message = str(job.get("message") or "Final render")
    return moviepy_service.log_entry(
        "JOB",
        "Final render finished" if status == "SUCCESS" else message,
        str(job.get("error") or message),
        level="ERROR" if status == "ERROR" else "INFO",
        status="FAILED" if status == "ERROR" else ("APPLIED" if status == "SUCCESS" else "PROCESSING"),
        chips=[f"{int(job.get('progress') or 0)}%"],
        time=_time_label(job.get("finished_at") or job.get("started_at")),
    )


# --- Final file ---------------------------------------------------------------


def final_file_path(project: dict) -> Path | None:
    """Return the rendered final video of ``project`` when it exists on disk.

    The project ``source_file`` is the final video after a render; otherwise the
    newest export of the project ``exports`` folder is used.
    """
    project_id = int(project["id"])
    exports = storage_service.exports_dir(project_id).resolve()
    current = project.get("source_file")
    if current:
        try:
            candidate = Path(current).resolve()
        except Exception:  # noqa: BLE001 - unreadable stored path
            candidate = None
        if candidate is not None and candidate.is_file() and candidate.is_relative_to(exports):
            return candidate
    candidates = sorted(exports.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0] if candidates else None


def final_file_summary(project: dict) -> dict | None:
    """Return ``{path, name, size, duration, width, height, fps}`` or ``None``."""
    path = final_file_path(project)
    if path is None:
        return None
    info = storage_service.get_file_info(path)
    values = {
        "duration": project.get("duration"),
        "width": project.get("width"),
        "height": project.get("height"),
        "fps": project.get("fps"),
    }
    if not all(values[key] for key in ("duration", "width", "height")):
        try:
            values.update({k: v for k, v in media_service.extract_metadata(path).items() if v})
        except Exception as exc:  # noqa: BLE001 - metadata is best-effort
            logger.warning("Could not read the metadata of %s: %s", path, exc)
    return {
        "path": path,
        "name": info.get("name") or path.name,
        "size": int(info.get("size") or 0),
        "duration": float(values["duration"] or 0.0),
        "width": int(values["width"] or 0),
        "height": int(values["height"] or 0),
        "fps": float(values["fps"] or 0.0),
    }


# --- Background job -----------------------------------------------------------


def _progress_reporter(conn: sqlite3.Connection, job_id: int) -> ProgressCallback:
    """Build a deduplicating progress callback that writes to ``tblJob``."""
    last: tuple[int, str] | None = None

    def report(percent: int, message: str) -> None:
        nonlocal last
        percent = max(0, min(100, int(percent)))
        key = (percent, message)
        if key == last:
            return
        last = key
        job_service.set_progress(conn, job_id, percent, message)

    return report


def run_render_job(conn: sqlite3.Connection, job_id: int, project_id: int) -> None:
    """Background job: render the final video and store it as the source file."""
    project = project_dal.get_by_id(conn, project_id)
    if project is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "Project not found.")
    source = project.get("source_file")
    if not source or not Path(source).is_file():
        raise ApiError(
            400,
            "SOURCE_FILE_MISSING",
            "The project source video could not be found on disk.",
        )

    reporter = _progress_reporter(conn, job_id)
    clear_render_log(project_id)
    templates = load_project_templates(conn, project_id)
    output = storage_service.exports_dir(project_id) / f"final_{int(time.time())}.mp4"

    reporter(1, "Preparing the final render...")
    append_render_log(
        project_id,
        moviepy_service.log_entry(
            "JOB",
            "Render started",
            f"{len(templates)} generated template(s) queued for {Path(source).name}",
            status="PROCESSING",
            chips=[f"{len(templates)} template(s)"],
        ),
    )

    try:
        summary = moviepy_service.render_final_video(
            source,
            output,
            settings=project,
            templates=templates,
            notify=lambda entry: append_render_log(project_id, entry),
            progress=reporter,
        )
    except Exception as exc:  # noqa: BLE001 - recorded in the render log before bubbling up
        append_render_log(
            project_id,
            moviepy_service.log_entry(
                "JOB",
                "Render failed",
                str(exc) or exc.__class__.__name__,
                level="ERROR",
                status="FAILED",
            ),
        )
        _persist_render_log(project_id)
        raise

    reporter(99, "Saving the final video...")
    poster_path = None
    try:
        poster_path = media_service.generate_poster(output, project_id)
    except Exception as exc:  # noqa: BLE001 - the poster is optional
        logger.warning("Could not generate the final poster of project %s: %s", project_id, exc)

    fields: dict = {
        "source_file": str(output),
        "file_size": summary.get("size"),
        "duration": summary.get("duration"),
        "width": summary.get("width"),
        "height": summary.get("height"),
        "fps": summary.get("fps"),
        "step": 2,
        "status": "EDIT_DONE",
    }
    if poster_path:
        fields["poster_path"] = poster_path
    project_dal.update(conn, project_id, fields)
    conn.commit()

    size = int(summary.get("size") or 0)
    append_render_log(
        project_id,
        moviepy_service.log_entry(
            "JOB",
            "Final video saved",
            f"{output.name} - {size / (1024 * 1024):.1f} MB",
            chips=[
                f"{summary.get('width')}x{summary.get('height')}",
                moviepy_service.format_time_label(summary.get("duration")),
                f"{size / (1024 * 1024):.1f} MB",
            ],
        ),
    )
    _persist_render_log(project_id)
    reporter(100, "Final video ready.")


# --- Start / finalize ---------------------------------------------------------


def start_render_job(conn: sqlite3.Connection, project_id: int, force: bool = False) -> dict:
    """Start (or resume) the final render and return ``{jobId, status}``.

    Idempotent: returns the active job when a render is already running and the
    completed job when the final video already exists (unless ``force`` is set,
    which always re-encodes the video).
    """
    project = project_dal.get_by_id(conn, project_id)
    if project is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "Project not found.")

    latest = job_service.latest_job(conn, project_id, JOB_TYPE)
    if latest is not None and latest["status"] in job_service.ACTIVE_STATUSES:
        return {"jobId": latest["id"], "status": latest["status"]}

    source = project.get("source_file")
    if not source or not Path(source).is_file():
        raise ApiError(
            400,
            "SOURCE_FILE_MISSING",
            "The project source video could not be found on disk.",
        )

    if not force and final_file_path(project) is not None:
        if latest is not None and latest["status"] == "SUCCESS":
            return {"jobId": latest["id"], "status": latest["status"]}
        job = job_service.create_completed_job(
            conn,
            project_id,
            JOB_TYPE,
            "The final video is already available.",
        )
        return {"jobId": job["id"], "status": job["status"]}

    job = job_service.create_job(conn, project_id, JOB_TYPE)
    # Commit before the worker thread starts so it always finds the job row.
    conn.commit()
    job_service.run_in_background(
        job["id"],
        lambda worker_conn, job_id: run_render_job(worker_conn, job_id, project_id),
    )
    return {"jobId": job["id"], "status": job["status"]}


def finalize_project(conn: sqlite3.Connection, project_id: int) -> dict:
    """Finalize the project: ``step = 3`` and ``status = 'DONE'``.

    Requires the rendered final video to exist (Step 9 finished). Idempotent.
    """
    project = project_dal.get_by_id(conn, project_id)
    if project is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "Project not found.")
    if final_file_path(project) is None:
        raise ApiError(
            404,
            "FINAL_FILE_NOT_FOUND",
            "Render the final video before completing the project.",
        )
    if int(project.get("step") or 0) == 3 and project.get("status") == "DONE":
        return project
    updated = project_dal.update(conn, project_id, {"step": 3, "status": "DONE"})
    conn.commit()
    return updated or project
