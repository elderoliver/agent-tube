"""Background job tracking for long-running operations (Step 8).

Jobs are persisted in ``tblJob`` so the UI can poll their status/progress. The
actual work runs in a daemon thread that owns its own SQLite connection; every
progress update is committed immediately so polling sees live values.
"""
from __future__ import annotations

import logging
import sqlite3
import threading
from typing import Callable

from app import database
from app.dal import job_dal
from app.utils import utc_now_iso

logger = logging.getLogger("agenttube")

ACTIVE_STATUSES = ("PENDING", "RUNNING")

JobWork = Callable[[sqlite3.Connection, int], None]


def create_job(conn: sqlite3.Connection, project_id: int, job_type: str) -> dict:
    """Insert a new PENDING job row and return it."""
    now = utc_now_iso()
    job_id = job_dal.create(conn, project_id, job_type, now)
    return job_dal.get_by_id(conn, job_id)


def create_completed_job(
    conn: sqlite3.Connection,
    project_id: int,
    job_type: str,
    message: str,
) -> dict:
    """Insert a job row that is already SUCCESS (used when work is already done)."""
    now = utc_now_iso()
    job = create_job(conn, project_id, job_type)
    updated = job_dal.update(
        conn,
        job["id"],
        {
            "status": "SUCCESS",
            "progress": 100,
            "message": message,
            "started_at": now,
            "finished_at": now,
        },
    )
    conn.commit()
    return updated or job


def get_job(conn: sqlite3.Connection, job_id: int) -> dict | None:
    return job_dal.get_by_id(conn, job_id)


def latest_job(
    conn: sqlite3.Connection,
    project_id: int,
    job_type: str | None = None,
) -> dict | None:
    return job_dal.latest_for_project(conn, project_id, job_type)


def update_job(conn: sqlite3.Connection, job_id: int, fields: dict) -> dict | None:
    """Update a job row and commit immediately."""
    updated = job_dal.update(conn, job_id, fields)
    conn.commit()
    return updated


def set_progress(
    conn: sqlite3.Connection,
    job_id: int,
    progress: int,
    message: str | None = None,
) -> None:
    """Persist a job's progress (0..100) and optional status message."""
    fields: dict = {"progress": max(0, min(100, int(progress)))}
    if message is not None:
        fields["message"] = message
    update_job(conn, job_id, fields)


def run_in_background(job_id: int, work: JobWork) -> None:
    """Run ``work(conn, job_id)`` in a daemon thread and track its outcome."""
    thread = threading.Thread(
        target=_run_job,
        args=(job_id, work),
        name=f"agenttube-job-{job_id}",
        daemon=True,
    )
    thread.start()


def _run_job(job_id: int, work: JobWork) -> None:
    conn = database.connect()
    try:
        update_job(
            conn,
            job_id,
            {"status": "RUNNING", "started_at": utc_now_iso(), "message": "Starting..."},
        )
        work(conn, job_id)
        update_job(
            conn,
            job_id,
            {"status": "SUCCESS", "progress": 100, "finished_at": utc_now_iso(), "error": None},
        )
    except Exception as exc:  # noqa: BLE001 - every failure must land in tblJob.error
        logger.exception("Background job %s failed: %s", job_id, exc)
        try:
            conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        try:
            update_job(
                conn,
                job_id,
                {
                    "status": "ERROR",
                    "error": str(exc) or exc.__class__.__name__,
                    "message": "Job failed.",
                    "finished_at": utc_now_iso(),
                },
            )
        except Exception:  # noqa: BLE001
            logger.exception("Could not record failure for background job %s", job_id)
    finally:
        conn.close()


def recover_interrupted_jobs() -> None:
    """Mark jobs left PENDING/RUNNING by a previous process as ERROR on startup."""
    conn = database.connect()
    try:
        now = utc_now_iso()
        for job in job_dal.list_active(conn):
            job_dal.update(
                conn,
                job["id"],
                {
                    "status": "ERROR",
                    "error": "Job interrupted by server restart.",
                    "message": "Job interrupted.",
                    "finished_at": now,
                },
            )
        conn.commit()
    except Exception as exc:  # noqa: BLE001 - startup must never fail because of this
        logger.warning("Could not recover interrupted jobs: %s", exc)
    finally:
        conn.close()
