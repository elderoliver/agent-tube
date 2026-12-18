"""Whisper transcription service for the Pre-Editing Process (Step 8).

Whisper and Torch are imported lazily so the API can boot even when the
transcription stack is not installed. The heavy work runs inside a background
job thread (see :mod:`app.services.job_service`).

Transcription granularity is selectable through ``mode``:
- ``word`` — Whisper runs with ``word_timestamps=True``; every word is
  timestamped and each segment carries a ``words`` list (the pre-editing
  process uses this mode).
- ``sentence`` — Whisper runs with ``word_timestamps=False``; only the
  sentence-level segments are timestamped.

Output written to ``data/projects/{id}/transcripts/``:
- ``transcript.txt`` — one line per word (``word`` mode) or per Whisper
  segment (``sentence`` mode):
  ``[HH:MM:SS.mmm --> HH:MM:SS.mmm] text``
- ``transcript.json`` — the structured transcript served to the UI.
"""
from __future__ import annotations

import importlib
import json
import logging
import os
import shutil
import sys
import threading
import types
from pathlib import Path
from typing import Callable

from app.config import FFMPEG_PATH, WHISPER_LANGUAGE, WHISPER_MODEL
from app.models.transcript import TranscriptRead
from app.services import job_service, storage_service
from app.utils import utc_now_iso

logger = logging.getLogger("agenttube")

ProgressCallback = Callable[[int, str], None]

# Transcription granularity options.
MODE_WORD = "word"
MODE_SENTENCE = "sentence"
TRANSCRIPTION_MODES = (MODE_WORD, MODE_SENTENCE)

# Progress milestones reported through tblJob (0..100).
_PROGRESS_MODEL = 10
_PROGRESS_TRANSCRIBE_START = 15
_PROGRESS_TRANSCRIBE_END = 90
_PROGRESS_SAVE = 95

# Whisper keeps global state (module-level tqdm patch, cached model, GPU memory),
# so transcriptions are serialised through this lock.
_transcribe_lock = threading.Lock()
_ffmpeg_ready = False
_timestamp_patched = False
_model_cache: dict[tuple[str, str], object] = {}


# --- Helpers -----------------------------------------------------------------


def format_timestamp(seconds: float) -> str:
    """Convert seconds into ``HH:MM:SS.mmm`` format (negative values clamp to 0)."""
    seconds = max(0.0, float(seconds))
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours:02}:{minutes:02}:{secs:06.3f}"


def normalize_mode(mode: str | None) -> str:
    """Validate a transcription mode, returning ``word`` or ``sentence``."""
    value = (mode or "").strip().lower()
    if value not in TRANSCRIPTION_MODES:
        raise ValueError(
            f"Invalid transcription mode {mode!r}; expected 'word' or 'sentence'."
        )
    return value


def _language_label(code: str | None) -> str:
    """Return a display label (e.g. ``Portuguese``) for a Whisper language code."""
    if not code:
        return ""
    try:
        from whisper.tokenizer import LANGUAGES

        return LANGUAGES.get(code, code).title()
    except Exception:  # noqa: BLE001 - display only
        return code


def _ensure_ffmpeg_on_path() -> None:
    """Make sure the ffmpeg binary required by Whisper is on PATH."""
    global _ffmpeg_ready
    if _ffmpeg_ready:
        return
    configured = FFMPEG_PATH.strip()
    if configured:
        path = Path(configured)
        if path.is_file():
            path = path.parent
        if path.is_dir():
            os.environ["PATH"] = str(path) + os.pathsep + os.environ.get("PATH", "")
    if shutil.which("ffmpeg") is None and sys.platform == "win32":
        _add_winget_ffmpeg_to_path()
    if shutil.which("ffmpeg") is None:
        logger.warning("ffmpeg was not found on PATH; Whisper may fail to load audio.")
    _ffmpeg_ready = True


def _add_winget_ffmpeg_to_path() -> None:
    """Best-effort discovery of a Winget-installed ffmpeg on Windows."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        return
    packages = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
    if not packages.is_dir():
        return
    for candidate in packages.glob("*FFmpeg*/**/bin/ffmpeg.exe"):
        os.environ["PATH"] = str(candidate.parent) + os.pathsep + os.environ.get("PATH", "")
        return


def _patch_whisper_timestamps() -> None:
    """Guard Whisper's timestamp formatter against negative timestamps."""
    global _timestamp_patched
    if _timestamp_patched:
        return
    import whisper.utils

    original = whisper.utils.format_timestamp

    def safe_format_timestamp(seconds, always_include_hours=False, decimal_marker="."):
        return original(
            max(0.0, float(seconds)),
            always_include_hours=always_include_hours,
            decimal_marker=decimal_marker,
        )

    whisper.utils.format_timestamp = safe_format_timestamp
    _timestamp_patched = True


def _install_progress_hook(callback: Callable[[float], None]) -> Callable[[], None]:
    """Patch the tqdm bar used by Whisper to report transcription progress.

    ``callback`` receives a fraction between 0 and 1 based on processed frames.
    Returns a callable that restores the original module attribute.
    """
    # ``whisper.transcribe`` is shadowed by the function of the same name in the
    # package namespace, so the module must be looked up via importlib.
    transcribe_module = importlib.import_module("whisper.transcribe")
    original_module = transcribe_module.tqdm

    class _HookedTqdm(original_module.tqdm):
        def update(self, n=1):
            result = super().update(n)
            total = self.total or 0
            if total > 0:
                callback(min(1.0, max(0.0, self.n / total)))
            return result

    transcribe_module.tqdm = types.SimpleNamespace(tqdm=_HookedTqdm)

    def restore() -> None:
        transcribe_module.tqdm = original_module

    return restore


def _load_model(model_name: str, device: str):
    """Load (and cache) a Whisper model for the given device."""
    key = (model_name, device)
    model = _model_cache.get(key)
    if model is None:
        import whisper

        model = whisper.load_model(model_name, device=device)
        _model_cache[key] = model
    return model


# --- Transcript files --------------------------------------------------------


def _transcript_lines(transcript: dict) -> list[str]:
    """Render timestamped lines for ``transcript.txt`` according to the mode."""
    mode = transcript.get("mode", MODE_SENTENCE)
    lines: list[str] = []
    for segment in transcript["segments"]:
        words = segment.get("words") or []
        if mode == MODE_WORD and words:
            for word in words:
                text = word["text"].strip()
                if not text:
                    continue
                start = format_timestamp(word["start"])
                end = format_timestamp(word["end"])
                lines.append(f"[{start} --> {end}] {text}")
            continue
        text = segment["text"].strip()
        if not text:
            continue
        start = format_timestamp(segment["start"])
        end = format_timestamp(segment["end"])
        lines.append(f"[{start} --> {end}] {text}")
    return lines


def _write_transcript_files(project_id: int, transcript: dict) -> None:
    """Persist ``transcript.txt`` and ``transcript.json`` in the project folder."""
    folder = storage_service.transcripts_dir(project_id)

    json_path = folder / "transcript.json"
    json_path.write_text(
        json.dumps(transcript, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    mode = transcript.get("mode", MODE_SENTENCE)
    lines = [
        "VIDEO TRANSCRIPTION",
        "=" * 60,
        "",
        f"Video: {transcript['video']}",
        f"Model: {transcript['model']}",
        f"Language: {transcript['language']}",
        f"Mode: {mode}",
        "",
        "=" * 60,
        "",
    ]
    lines.extend(_transcript_lines(transcript))
    (folder / "transcript.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_transcript(project_id: int) -> TranscriptRead | None:
    """Load the saved structured transcript, or ``None`` when not generated yet."""
    path = storage_service.transcripts_dir(project_id) / "transcript.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return TranscriptRead.model_validate(data)
    except Exception as exc:  # noqa: BLE001 - corrupt file should behave as missing
        logger.warning("Could not read transcript for project %s: %s", project_id, exc)
        return None


# --- Transcription -----------------------------------------------------------


def _segment_words(segment: dict) -> list[dict]:
    """Normalise Whisper's word timestamps into ``{start, end, text}`` dicts."""
    words: list[dict] = []
    for word in segment.get("words") or []:
        text = str(word.get("word") or "").strip()
        if not text:
            continue
        words.append(
            {
                "start": round(max(0.0, float(word.get("start", 0.0))), 3),
                "end": round(max(0.0, float(word.get("end", 0.0))), 3),
                "text": text,
            }
        )
    return words


def transcribe_video(
    video_path: str | Path,
    project_id: int,
    mode: str = MODE_SENTENCE,
    progress: ProgressCallback | None = None,
) -> dict:
    """Transcribe ``video_path`` with Whisper and save the transcript files.

    ``mode`` selects the timestamp granularity: ``word`` enables Whisper word
    timestamps (each segment carries a ``words`` list) while ``sentence``
    timestamps whole segments only.

    Returns the structured transcript as a dict (camelCase keys). Raises on
    failure; the caller (``run_transcription_job``) records the error in tblJob.
    """
    video = Path(video_path)
    if not video.is_file():
        raise FileNotFoundError(f"Video not found: {video}")

    mode = normalize_mode(mode)
    report = progress or (lambda percent, message: None)

    _ensure_ffmpeg_on_path()
    _patch_whisper_timestamps()

    import torch
    import whisper  # noqa: F401 - fail fast when Whisper is not installed

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model_name = WHISPER_MODEL
    language = (WHISPER_LANGUAGE or "").strip()
    if language.lower() in {"auto", "none", "detect"}:
        language = ""

    report(_PROGRESS_MODEL, f"Loading Whisper model ({model_name}) on {device}...")

    with _transcribe_lock:
        model = _load_model(model_name, device)
        report(_PROGRESS_TRANSCRIBE_START, "Transcribing audio...")

        def on_fraction(fraction: float) -> None:
            span = _PROGRESS_TRANSCRIBE_END - _PROGRESS_TRANSCRIBE_START
            percent = _PROGRESS_TRANSCRIBE_START + int(fraction * span)
            report(min(percent, _PROGRESS_TRANSCRIBE_END), "Transcribing audio...")

        restore = _install_progress_hook(on_fraction)
        try:
            result = model.transcribe(
                str(video),
                language=language or None,
                task="transcribe",
                word_timestamps=mode == MODE_WORD,
                verbose=False,
                fp16=False,
                temperature=0,
                condition_on_previous_text=True,
            )
        finally:
            restore()

    report(_PROGRESS_SAVE, "Saving transcript...")

    segments: list[dict] = []
    for segment in result.get("segments", []):
        text = (segment.get("text") or "").strip()
        words = _segment_words(segment) if mode == MODE_WORD else []
        if not text and not words:
            continue
        entry = {
            "start": round(max(0.0, float(segment.get("start", 0.0))), 3),
            "end": round(max(0.0, float(segment.get("end", 0.0))), 3),
            "text": text,
        }
        if words:
            entry["words"] = words
        segments.append(entry)

    duration = round(max((s["end"] for s in segments), default=0.0), 3)
    transcript = {
        "video": video.name,
        "sourceFile": str(video),
        "model": model_name,
        "language": _language_label(result.get("language")),
        "mode": mode,
        "duration": duration,
        "generatedAt": utc_now_iso(),
        "segments": segments,
    }

    _write_transcript_files(project_id, transcript)
    report(100, "Transcription completed.")
    return transcript


def run_transcription_job(
    conn,
    job_id: int,
    project_id: int,
    video_path: str,
    mode: str = MODE_SENTENCE,
) -> None:
    """Background job entry point: transcribe and report progress to tblJob."""
    last_reported = -1

    def report(percent: int, message: str) -> None:
        nonlocal last_reported
        percent = max(0, min(100, int(percent)))
        if percent == last_reported:
            return
        last_reported = percent
        job_service.set_progress(conn, job_id, percent, message)

    transcribe_video(video_path, project_id, mode=mode, progress=report)
