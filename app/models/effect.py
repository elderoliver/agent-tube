"""Pydantic schemas for the effect catalog and applied effects."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class _BaseEffect(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class EffectParameter(_BaseEffect):
    key: str
    label: str
    type: str  # number | text | select
    default: Optional[str] = None
    min: Optional[float] = None
    max: Optional[float] = None
    options: Optional[list[str]] = None


class EffectDefinition(_BaseEffect):
    name: str
    label: str
    description: str
    category: str
    target: str
    parameters: list[EffectParameter] = []


class EffectCreate(_BaseEffect):
    effect_name: str
    parameter_1: Optional[str] = None
    parameter_2: Optional[str] = None
    parameter_3: Optional[str] = None
    parameter_4: Optional[str] = None


class EffectRead(_BaseEffect):
    id: int
    effect_name: str
    parameter_1: Optional[str] = None
    parameter_2: Optional[str] = None
    parameter_3: Optional[str] = None
    parameter_4: Optional[str] = None
