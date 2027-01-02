"""Pydantic schemas for Whisper transcripts."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class _BaseTranscript(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class TranscriptWord(_BaseTranscript):
    start: float
    end: float
    text: str


class TranscriptSegment(_BaseTranscript):
    start: float
    end: float
    text: str
    # Populated when the transcript was generated in ``word`` mode.
    words: list[TranscriptWord] = []


class TranscriptRead(_BaseTranscript):
    video: str
    source_file: Optional[str] = None
    model: str
    language: str
    # Timestamp granularity used for the transcription: ``word`` or ``sentence``.
    mode: str = "sentence"
    duration: float = 0.0
    generated_at: str
    segments: list[TranscriptSegment] = []
