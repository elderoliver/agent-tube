"""Pydantic schemas for template resources."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

RESOURCE_TYPES = ("IMAGE", "VIDEO", "AUDIO", "PROMPT_IMAGE", "PROMPT_VIDEO", "PROMPT_AUDIO")


class _BaseResource(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ResourceCreate(_BaseResource):
    type: str
    prompt: Optional[str] = None
    url: Optional[str] = None
    size_x: Optional[int] = None
    size_y: Optional[int] = None
    position_x: Optional[float] = None
    position_y: Optional[float] = None
    sort_order: Optional[int] = None
    time_ini: Optional[str] = None


class ResourceUpdate(_BaseResource):
    type: Optional[str] = None
    prompt: Optional[str] = None
    url: Optional[str] = None
    size_x: Optional[int] = None
    size_y: Optional[int] = None
    position_x: Optional[float] = None
    position_y: Optional[float] = None
    sort_order: Optional[int] = None
    time_ini: Optional[str] = None


class ResourceRead(_BaseResource):
    id: int
    template_id: int
    type: str
    prompt: Optional[str] = None
    file_path: Optional[str] = None
    size_x: Optional[int] = None
    size_y: Optional[int] = None
    position_x: Optional[float] = None
    position_y: Optional[float] = None
    sort_order: Optional[int] = None
    time_ini: Optional[str] = None
    created_at: str
    updated_at: str
    effects: list[dict] = []
