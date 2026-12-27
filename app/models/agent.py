"""Pydantic schemas for AI agents."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class _BaseAgent(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class AgentCreate(_BaseAgent):
    name: str
    api_vendor: str
    model: str
    effort: str = ""
    prompt: str = ""


class AgentUpdate(_BaseAgent):
    name: Optional[str] = None
    api_vendor: Optional[str] = None
    model: Optional[str] = None
    effort: Optional[str] = None
    prompt: Optional[str] = None


class AgentRead(_BaseAgent):
    id: int
    name: str
    api_vendor: str
    model: str
    effort: str = ""
    prompt: str
    created_at: str
    updated_at: str
