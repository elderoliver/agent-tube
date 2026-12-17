"""Pydantic schemas for projects."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class _BaseProject(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ProjectCreate(_BaseProject):
    name: str


class ProjectUpdate(_BaseProject):
    name: Optional[str] = None
    step: Optional[int] = None
    status: Optional[str] = None


class ProjectRead(_BaseProject):
    id: int
    name: str
    source_file: Optional[str] = None
    folder_path: str
    original_file_name: Optional[str] = None
    file_size: Optional[int] = None
    poster_path: Optional[str] = None
    step: int = 0
    status: str = "CREATED"
    agent_id: Optional[int] = None
    group_template_id: Optional[int] = None
    video_prompt: Optional[str] = None
    audio_prompt: Optional[str] = None
    cut_duration: int = 6
    output_width: Optional[int] = None
    output_height: Optional[int] = None
    keep_audio: int = 1
    export_fps: int = 24
    export_codec: str = "libx264"
    export_audio_codec: str = "aac"
    export_bitrate: Optional[str] = None
    duration: Optional[float] = None
    width: Optional[int] = None
    height: Optional[int] = None
    fps: Optional[float] = None
    has_audio: int = 0
    created_at: str
    updated_at: str


class ProjectSummary(_BaseProject):
    id: int
    name: str
    step: int
    status: str
    updated_at: str
    poster_path: Optional[str] = None
    source_file: Optional[str] = None
