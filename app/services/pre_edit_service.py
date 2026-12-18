"""Pre-editing analysis service (Step 8).

After Whisper finishes the transcription, the pre-editing process fills the
standard agent prompt variables and invokes the AI agent saved by the user.
The agent answer is stored next to the transcript
(``data/projects/{id}/transcripts/suggestion.json``) so the UI can display it
below the transcription.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Callable

from app.dal import agent_dal, project_dal
from app.errors import ApiError
from app.models.transcript import TranscriptRead
from app.services import job_service, llm_service, storage_service, transcription_service
from app.utils import utc_now_iso

logger = logging.getLogger("agenttube")

ProgressCallback = Callable[[int, str], None]
MessageCallback = Callable[[str], None]

SUGGESTION_FILENAME = "suggestion.json"
TRANSCRIPT_FILENAME = "transcript.txt"

# Share of the job progress (0..100) consumed by the Whisper transcription;
# the remaining progress is reserved for the LLM suggestion call.
_TRANSCRIPTION_PROGRESS_SHARE = 85
_SUGGESTION_PROGRESS_START = 90


# --- Prompt variables ---------------------------------------------------------


def _format_duration(seconds: float | None) -> str:
    """Format a duration in seconds as ``HH:MM:SS``."""
    total = int(max(0.0, float(seconds or 0)))
    hours = total // 3600
    minutes = (total % 3600) // 60
    secs = total % 60
    return f"{hours:02}:{minutes:02}:{secs:02}"


def _output_size(project: dict) -> str:
    """Return the project's output size as ``WIDTHxHEIGHT`` (or ``original``)."""
    width = project.get("output_width") or project.get("width")
    height = project.get("output_height") or project.get("height")
    if width and height:
        return f"{width}x{height}"
    return "original"


def transcription_text(project_id: int, transcript: TranscriptRead | None) -> str:
    """Return the saved ``transcript.txt`` content (or rebuild it from segments)."""
    path = storage_service.transcripts_dir(project_id) / TRANSCRIPT_FILENAME
    if path.is_file():
        try:
            text = path.read_text(encoding="utf-8").strip()
            if text:
                return text
        except OSError:
            pass
    if transcript is None:
        return ""
    lines: list[str] = []
    for segment in transcript.segments:
        start = transcription_service.format_timestamp(segment.start)
        end = transcription_service.format_timestamp(segment.end)
        lines.append(f"[{start} --> {end}] {segment.text}".rstrip())
    return "\n".join(lines)


def build_prompt_variables(
    project: dict,
    transcript: TranscriptRead | None,
) -> dict[str, str]:
    """Fill every standard agent prompt variable for the pre-editing step."""
    project_id = int(project["id"])
    source_file = project.get("source_file") or ""
    file_name = (
        project.get("original_file_name")
        or (Path(source_file).name if source_file else "")
        or (transcript.video if transcript is not None else "")
    )
    transcript_duration = transcript.duration if transcript is not None else 0.0
    language = (transcript.language if transcript is not None else "") or ""
    return {
        "language_name": language or "Unknown",
        "file_name": file_name or "unknown",
        "duration": _format_duration(project.get("duration") or transcript_duration),
        "output_size": _output_size(project),
        "video_transcription": transcription_text(project_id, transcript),
        # Pre-editing templates are not wired into the prompt yet.
        "templates": "",
    }


# --- Agent resolution ---------------------------------------------------------


def resolve_agent(conn: sqlite3.Connection, project: dict) -> dict:
    """Return the saved agent that answers the LLM call for the project.

    Uses the agent assigned to the project; when none is assigned, falls back to
    the most recently saved agent.
    """
    agent_id = project.get("agent_id")
    if agent_id:
        agent = agent_dal.get_by_id(conn, int(agent_id))
        if agent is None:
            raise ApiError(
                400,
                "AGENT_NOT_FOUND",
                "The agent assigned to this project no longer exists.",
            )
        return agent

    agents = agent_dal.list_all(conn)
    if not agents:
        raise ApiError(
            400,
            "AGENT_REQUIRED",
            "Create and save an AI agent before running the pre-editing process.",
        )
    return max(agents, key=lambda row: (row.get("updated_at") or "", row.get("id") or 0))


# --- Suggestion persistence ---------------------------------------------------


def _suggestion_path(project_id: int) -> Path:
    return storage_service.transcripts_dir(project_id) / SUGGESTION_FILENAME


def read_suggestion(
    project_id: int,
    transcript: TranscriptRead | None = None,
) -> dict | None:
    """Return the saved AI suggestion, or ``None`` when missing/stale."""
    path = _suggestion_path(project_id)
    if not path.is_file():
        return None
    current = transcript if transcript is not None else transcription_service.read_transcript(project_id)
    if current is None:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - corrupt file should behave as missing
        logger.warning("Could not read suggestion for project %s: %s", project_id, exc)
        return None
    if not isinstance(data, dict):
        return None
    if data.get("transcriptGeneratedAt") != current.generated_at:
        return None
    return data


def _write_suggestion(project_id: int, record: dict) -> None:
    path = _suggestion_path(project_id)
    path.write_text(
        json.dumps(record, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def generate_suggestion(
    conn: sqlite3.Connection,
    project: dict,
    transcript: TranscriptRead | None,
    progress: MessageCallback | None = None,
) -> dict:
    """Invoke the saved agent with the filled prompt variables and store the answer."""
    report = progress or (lambda message: None)
    agent = resolve_agent(conn, project)
    report(f"Generating suggestions with {agent['name']} ({agent['model']})...")
    variables = build_prompt_variables(project, transcript)
    content = llm_service.invoke_agent(agent, variables)
    if not content:
        raise ApiError(
            502,
            "EMPTY_LLM_RESPONSE",
            "The AI agent returned an empty response.",
        )
    record = {
        "agentId": agent.get("id"),
        "agentName": agent.get("name") or "",
        "apiVendor": agent.get("api_vendor") or "",
        "model": agent.get("model") or "",
        "content": content,
        "generatedAt": utc_now_iso(),
        "transcriptGeneratedAt": transcript.generated_at if transcript is not None else "",
    }
    _write_suggestion(int(project["id"]), record)
    return record


# --- Background jobs ----------------------------------------------------------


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


def run_pre_edit_job(
    conn: sqlite3.Connection,
    job_id: int,
    project_id: int,
    video_path: str,
    mode: str = transcription_service.MODE_WORD,
) -> None:
    """Background job: transcribe the video, then invoke the saved AI agent."""
    reporter = _progress_reporter(conn, job_id)

    def transcribe_report(percent: int, message: str) -> None:
        reporter(int(percent * _TRANSCRIPTION_PROGRESS_SHARE / 100), message)

    transcription_service.transcribe_video(
        video_path,
        project_id,
        mode=mode,
        progress=transcribe_report,
    )

    project = project_dal.get_by_id(conn, project_id)
    if project is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "Project not found.")
    transcript = transcription_service.read_transcript(project_id)
    reporter(_SUGGESTION_PROGRESS_START, "Generating suggestions...")
    generate_suggestion(
        conn,
        project,
        transcript,
        progress=lambda message: reporter(_SUGGESTION_PROGRESS_START, message),
    )
    reporter(100, "Pre-editing analysis completed.")


def run_suggestion_job(
    conn: sqlite3.Connection,
    job_id: int,
    project_id: int,
) -> None:
    """Background job: generate the AI suggestion for an existing transcript."""
    reporter = _progress_reporter(conn, job_id)

    project = project_dal.get_by_id(conn, project_id)
    if project is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "Project not found.")
    transcript = transcription_service.read_transcript(project_id)
    if transcript is None:
        raise ApiError(
            400,
            "TRANSCRIPT_REQUIRED",
            "Run the transcription before generating AI suggestions.",
        )

    reporter(10, "Generating suggestions...")
    generate_suggestion(
        conn,
        project,
        transcript,
        progress=lambda message: reporter(50, message),
    )
    reporter(100, "Pre-editing analysis completed.")
