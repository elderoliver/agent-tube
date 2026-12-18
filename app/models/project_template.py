"""Pydantic schemas for project template selections and process settings."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class _BaseProjectTemplate(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ProjectSettingsUpdate(_BaseProjectTemplate):
    video_prompt: Optional[str] = None
    audio_prompt: Optional[str] = None
    cut_duration: Optional[int] = None
    output_width: Optional[int] = None
    output_height: Optional[int] = None
    keep_audio: Optional[bool] = None
    export_fps: Optional[int] = None
    export_codec: Optional[str] = None
    export_audio_codec: Optional[str] = None
    export_bitrate: Optional[str] = None


class GroupSelectionCreate(_BaseProjectTemplate):
    group_id: int
    template_ids: list[int]


class ProjectTemplateRead(_BaseProjectTemplate):
    id: int
    project_id: int
    template_id: int
    phase: int
    approved: int = 0
    removed: int = 0
    sort_order: int = 0
