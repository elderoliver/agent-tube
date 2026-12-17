"""Video metadata extraction and poster generation via MoviePy v2.

MoviePy imports are intentionally lazy so the API can boot (and serve other
endpoints) even when MoviePy / ffmpeg is not fully configured. The functions
here always close clips in a ``finally`` block to release file locks.
"""
from __future__ import annotations

from pathlib import Path

from app.services import storage_service


def _open_clip(path: str | Path):
    from moviepy import VideoFileClip

    return VideoFileClip(str(path))


def extract_metadata(path: str | Path) -> dict:
    """Open ``path`` and return ``{duration, width, height, fps, has_audio}``."""
    clip = None
    try:
        clip = _open_clip(path)
        width, height = clip.size
        return {
            "duration": float(clip.duration),
            "width": int(width),
            "height": int(height),
            "fps": float(clip.fps),
            "has_audio": 1 if clip.audio is not None else 0,
        }
    finally:
        if clip is not None:
            try:
                clip.close()
            except Exception:
                pass


def generate_poster(path: str | Path, project_id: int) -> str:
    """Save a thumbnail frame to the project source folder and return its path.

    Prefers ``t=1`` and falls back to ``t=0`` for very short clips.
    """
    clip = None
    try:
        clip = _open_clip(path)
        poster_path = storage_service.source_dir(project_id) / "poster.jpg"
        t = 1.0 if clip.duration > 1.0 else 0.0
        try:
            clip.save_frame(str(poster_path), t=t)
        except Exception:
            clip.save_frame(str(poster_path), t=0)
        return str(poster_path)
    finally:
        if clip is not None:
            try:
                clip.close()
            except Exception:
                pass
