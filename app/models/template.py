"""Pydantic schemas for templates."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.models.resource import ResourceRead


class _BaseTemplate(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class TemplateCreate(_BaseTemplate):
    name: str
    type: int
    duration: Optional[float] = None
    prompt: str = ""
    transparency: int = 100
    size_x: Optional[int] = None
    size_y: Optional[int] = None
    keep_audio: int = 1
    keep_video: int = 1


class TemplateUpdate(_BaseTemplate):
    name: Optional[str] = None
    type: Optional[int] = None
    duration: Optional[float] = None
    prompt: Optional[str] = None
    transparency: Optional[int] = None
    size_x: Optional[int] = None
    size_y: Optional[int] = None
    keep_audio: Optional[int] = None
    keep_video: Optional[int] = None


class TemplateRead(_BaseTemplate):
    id: int
    project_id: Optional[int] = None
    name: str
    type: int
    duration: Optional[float] = None
    prompt: str
    transparency: int
    size_x: Optional[int] = None
    size_y: Optional[int] = None
    keep_audio: int
    keep_video: int
    created_at: str
    updated_at: str
    resources: list[ResourceRead] = []
    effects: list[dict] = []


class TemplateSummary(_BaseTemplate):
    id: int
    project_id: Optional[int] = None
    name: str
    type: int
    duration: Optional[float] = None
    transparency: int
    resource_count: int = 0
    effect_count: int = 0
    created_at: str
    updated_at: str
