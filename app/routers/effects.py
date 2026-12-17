"""Effect catalog and applied-effect attachment endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from app.dal import effect_dal, resource_dal, template_dal
from app.database import get_db
from app.effects.list_effects import EFFECTS, get_effect as get_effect_def, resolve_parameters
from app.errors import ApiError
from app.models.effect import EffectCreate, EffectDefinition, EffectRead
from app.utils import utc_now_iso

router = APIRouter(prefix="/api", tags=["effects"])


def _template_or_404(conn, template_id: int) -> dict:
    row = template_dal.get_by_id(conn, template_id)
    if row is None:
        raise ApiError(404, "TEMPLATE_NOT_FOUND", "Template not found.")
    return row


def _resource_or_404(conn, resource_id: int) -> dict:
    row = resource_dal.get_by_id(conn, resource_id)
    if row is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "Resource not found.")
    return row


def _fk_column(kind: str) -> str:
    return "template_id" if kind == "template" else "template_resource_id"


def _effect_or_404(conn, kind: str, effect_id: int, fk_id: int) -> dict:
    row = effect_dal.get_by_id(conn, kind, effect_id)
    if row is None or row[_fk_column(kind)] != fk_id:
        raise ApiError(404, "EFFECT_NOT_FOUND", "Effect not found.")
    return row


def _collect_params(payload: EffectCreate) -> list[str]:
    raw = [payload.parameter_1, payload.parameter_2, payload.parameter_3, payload.parameter_4]
    while raw and raw[-1] is None:
        raw.pop()
    return [str(value) for value in raw if value is not None]


def _validate_effect(effect_name: str, params: list[str]) -> tuple[str, list[str]]:
    name = (effect_name or "").strip().upper()
    try:
        values = resolve_parameters(name, params)
    except ValueError as exc:
        message = str(exc)
        if message.startswith("Unknown effect"):
            raise ApiError(400, "UNKNOWN_EFFECT", message)
        raise ApiError(400, "INVALID_EFFECT_PARAMETERS", message)
    return name, values


def _add_effect(conn, kind: str, fk_id: int, payload: EffectCreate) -> dict:
    name, values = _validate_effect(payload.effect_name, _collect_params(payload))
    effect_id = effect_dal.insert(conn, kind, fk_id, name, values, utc_now_iso())
    row = effect_dal.get_by_id(conn, kind, effect_id)
    return {"data": EffectRead.model_validate(row).model_dump(by_alias=True)}


def _list_effects(conn, kind: str, fk_id: int) -> dict:
    rows = effect_dal.list_by(conn, kind, fk_id)
    data = [EffectRead.model_validate(row).model_dump(by_alias=True) for row in rows]
    return {"data": data}


# --- Catalog -------------------------------------------------------------------

@router.get("/effects")
def list_effect_catalog() -> dict:
    data = [EffectDefinition.model_validate(effect).model_dump(by_alias=True) for effect in EFFECTS]
    return {"data": data}


@router.get("/effects/{effect_name}")
def get_effect_catalog_entry(effect_name: str) -> dict:
    effect = get_effect_def(effect_name)
    if effect is None:
        raise ApiError(404, "EFFECT_NOT_FOUND", "Effect not found.")
    return {"data": EffectDefinition.model_validate(effect).model_dump(by_alias=True)}


# --- Template effects ----------------------------------------------------------

@router.get("/templates/{template_id}/effects")
def list_template_effects(template_id: int, conn=Depends(get_db)) -> dict:
    _template_or_404(conn, template_id)
    return _list_effects(conn, "template", template_id)


@router.post("/templates/{template_id}/effects", status_code=201)
def add_template_effect(template_id: int, payload: EffectCreate, conn=Depends(get_db)) -> dict:
    _template_or_404(conn, template_id)
    return _add_effect(conn, "template", template_id, payload)


@router.delete("/templates/{template_id}/effects/{effect_id}", status_code=204)
def remove_template_effect(template_id: int, effect_id: int, conn=Depends(get_db)):
    _template_or_404(conn, template_id)
    _effect_or_404(conn, "template", effect_id, template_id)
    effect_dal.delete(conn, "template", effect_id)
    return Response(status_code=204)


# --- Resource effects ----------------------------------------------------------

@router.get("/resources/{resource_id}/effects")
def list_resource_effects(resource_id: int, conn=Depends(get_db)) -> dict:
    _resource_or_404(conn, resource_id)
    return _list_effects(conn, "resource", resource_id)


@router.post("/resources/{resource_id}/effects", status_code=201)
def add_resource_effect(resource_id: int, payload: EffectCreate, conn=Depends(get_db)) -> dict:
    _resource_or_404(conn, resource_id)
    return _add_effect(conn, "resource", resource_id, payload)


@router.delete("/resources/{resource_id}/effects/{effect_id}", status_code=204)
def remove_resource_effect(resource_id: int, effect_id: int, conn=Depends(get_db)):
    _resource_or_404(conn, resource_id)
    _effect_or_404(conn, "resource", effect_id, resource_id)
    effect_dal.delete(conn, "resource", effect_id)
    return Response(status_code=204)
