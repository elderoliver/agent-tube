"""Pydantic schemas for Whisper transcripts."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class _BaseTranscript(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class TranscriptSegment(_BaseTranscript):
    start: float
    end: float
    text: str


class TranscriptRead(_BaseTranscript):
    video: str
    source_file: Optional[str] = None
    model: str
    language: str
    duration: float = 0.0
    generated_at: str
    segments: list[TranscriptSegment] = []
