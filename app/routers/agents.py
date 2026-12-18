"""Agent CRUD endpoints and provider catalog."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from app.dal import agent_dal
from app.database import get_db
from app.errors import ApiError
from app.models.agent import AgentCreate, AgentRead, AgentUpdate
from app.services import llm_service
from app.utils import utc_now_iso

router = APIRouter(prefix="/api/agents", tags=["agents"])

VENDORS = ("openai", "deepseek")

PROVIDERS = [
    {"value": "openai", "label": "OpenAI", "models": ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo"]},
    {"value": "deepseek", "label": "DeepSeek", "models": ["deepseek-chat", "deepseek-reasoner"]},
]


def _validate(name: str, api_vendor: str, model: str, prompt: str) -> dict:
    name = (name or "").strip()
    if not name:
        raise ApiError(400, "VALIDATION_ERROR", "Agent name is required.")
    if len(name) > 100:
        raise ApiError(400, "VALIDATION_ERROR", "Agent name must be at most 100 characters.")
    if api_vendor not in VENDORS:
        raise ApiError(400, "VALIDATION_ERROR", "apiVendor must be 'openai' or 'deepseek'.")
    model = (model or "").strip()
    if not model:
        raise ApiError(400, "VALIDATION_ERROR", "Model is required.")
    if len(model) > 100:
        raise ApiError(400, "VALIDATION_ERROR", "Model must be at most 100 characters.")
    if len(prompt or "") > 10000:
        raise ApiError(400, "VALIDATION_ERROR", "Prompt must be at most 10000 characters.")
    # The prompt is only usable when every standard variable placeholder exists.
    llm_service.validate_agent_prompt(prompt or "")
    return {"name": name, "api_vendor": api_vendor, "model": model, "prompt": prompt or ""}


def _agent_or_404(conn, agent_id: int) -> dict:
    row = agent_dal.get_by_id(conn, agent_id)
    if row is None:
        raise ApiError(404, "AGENT_NOT_FOUND", "Agent not found.")
    return row


@router.get("/providers")
def list_providers() -> dict:
    return {"data": PROVIDERS}


@router.get("")
def list_agents(conn=Depends(get_db)) -> dict:
    rows = agent_dal.list_all(conn)
    data = [AgentRead.model_validate(row).model_dump(by_alias=True) for row in rows]
    return {"data": data}


@router.post("", status_code=201)
def create_agent(payload: AgentCreate, conn=Depends(get_db)) -> dict:
    fields = _validate(payload.name, payload.api_vendor, payload.model, payload.prompt)
    if agent_dal.get_by_name(conn, fields["name"]) is not None:
        raise ApiError(409, "AGENT_NAME_EXISTS", "An agent with this name already exists.")
    agent_id = agent_dal.create(
        conn, fields["name"], fields["api_vendor"], fields["model"], fields["prompt"], utc_now_iso()
    )
    row = agent_dal.get_by_id(conn, agent_id)
    return {"data": AgentRead.model_validate(row).model_dump(by_alias=True)}


@router.get("/{agent_id}")
def get_agent(agent_id: int, conn=Depends(get_db)) -> dict:
    row = _agent_or_404(conn, agent_id)
    return {"data": AgentRead.model_validate(row).model_dump(by_alias=True)}


@router.put("/{agent_id}")
def update_agent(agent_id: int, payload: AgentUpdate, conn=Depends(get_db)) -> dict:
    current = _agent_or_404(conn, agent_id)
    data = payload.model_dump(exclude_unset=True, exclude_none=True)
    fields = _validate(
        data.get("name", current["name"]),
        data.get("api_vendor", current["api_vendor"]),
        data.get("model", current["model"]),
        data.get("prompt", current["prompt"]),
    )
    existing = agent_dal.get_by_name(conn, fields["name"])
    if existing is not None and existing["id"] != agent_id:
        raise ApiError(409, "AGENT_NAME_EXISTS", "An agent with this name already exists.")
    row = agent_dal.update(conn, agent_id, fields)
    return {"data": AgentRead.model_validate(row).model_dump(by_alias=True)}


@router.delete("/{agent_id}", status_code=204)
def delete_agent(agent_id: int, conn=Depends(get_db)):
    _agent_or_404(conn, agent_id)
    agent_dal.delete(conn, agent_id)
    return Response(status_code=204)
