"""Pydantic schemas for template groups and group items."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class _BaseGroup(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class GroupCreate(_BaseGroup):
    name: str
    description: Optional[str] = None


class GroupUpdate(_BaseGroup):
    name: Optional[str] = None
    description: Optional[str] = None


class GroupRead(_BaseGroup):
    id: int
    name: str
    description: Optional[str] = None
    created_at: str
    updated_at: str


class GroupReadWithCount(GroupRead):
    template_count: int = 0


class GroupItemCreate(_BaseGroup):
    template_id: int
    sort_order: int = 0


class GroupItemUpdate(_BaseGroup):
    sort_order: int


class GroupItemRead(_BaseGroup):
    id: int
    group_template_id: int
    template_id: int
    template_name: Optional[str] = None
    sort_order: int
