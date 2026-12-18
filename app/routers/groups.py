"""Template group and group item endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from app.dal import group_dal, group_item_dal, template_dal
from app.database import get_db
from app.errors import ApiError
from app.models.group import (
    GroupCreate,
    GroupItemCreate,
    GroupItemRead,
    GroupItemUpdate,
    GroupRead,
    GroupReadWithCount,
    GroupUpdate,
)
from app.services import template_view
from app.utils import utc_now_iso

router = APIRouter(prefix="/api/groups", tags=["groups"])


def _validate_name(name: str) -> str:
    name = (name or "").strip()
    if not name:
        raise ApiError(400, "VALIDATION_ERROR", "Group name is required.")
    if len(name) > 100:
        raise ApiError(400, "VALIDATION_ERROR", "Group name must be at most 100 characters.")
    return name


def _group_or_404(conn, group_id: int) -> dict:
    row = group_dal.get_by_id(conn, group_id)
    if row is None:
        raise ApiError(404, "GROUP_NOT_FOUND", "Template group not found.")
    return row


def _item_or_404(conn, item_id: int) -> dict:
    row = group_item_dal.get_by_id(conn, item_id)
    if row is None:
        raise ApiError(404, "GROUP_ITEM_NOT_FOUND", "Group item not found.")
    return row


def _template_exists(conn, template_id: int) -> bool:
    # tblTemplate is created in Step 4. Until then every template id is accepted
    # (the UI disables the "Add Template" action in Step 3).
    table = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'tblTemplate'"
    ).fetchone()
    if table is None:
        return True
    row = conn.execute("SELECT 1 FROM tblTemplate WHERE id = ?", (template_id,)).fetchone()
    return row is not None


def _dump_item(row: dict) -> dict:
    return GroupItemRead.model_validate(row).model_dump(by_alias=True)


@router.get("")
def list_groups(conn=Depends(get_db)) -> dict:
    rows = group_dal.list_all_with_counts(conn)
    data = [GroupReadWithCount.model_validate(row).model_dump(by_alias=True) for row in rows]
    return {"data": data}


@router.post("", status_code=201)
def create_group(payload: GroupCreate, conn=Depends(get_db)) -> dict:
    name = _validate_name(payload.name)
    if group_dal.get_by_name(conn, name) is not None:
        raise ApiError(409, "GROUP_NAME_EXISTS", "A template group with this name already exists.")
    group_id = group_dal.create(conn, name, payload.description, utc_now_iso())
    row = group_dal.get_by_id(conn, group_id)
    return {"data": GroupRead.model_validate(row).model_dump(by_alias=True)}


@router.get("/{group_id}")
def get_group(group_id: int, conn=Depends(get_db)) -> dict:
    group = _group_or_404(conn, group_id)
    items = group_item_dal.list_by_group(conn, group_id)
    payload = GroupRead.model_validate(group).model_dump(by_alias=True)
    payload["items"] = [_dump_item(item) for item in items]
    templates = []
    for item in items:
        template = template_dal.get_by_id(conn, item["template_id"])
        if template is not None:
            templates.append(template_view.template_read(conn, template))
    payload["templates"] = templates
    return {"data": payload}


@router.put("/{group_id}")
def update_group(group_id: int, payload: GroupUpdate, conn=Depends(get_db)) -> dict:
    current = _group_or_404(conn, group_id)
    data = payload.model_dump(exclude_unset=True, exclude_none=True)
    name = _validate_name(data.get("name", current["name"]))
    description = data.get("description", current["description"])
    existing = group_dal.get_by_name(conn, name)
    if existing is not None and existing["id"] != group_id:
        raise ApiError(409, "GROUP_NAME_EXISTS", "A template group with this name already exists.")
    row = group_dal.update(conn, group_id, {"name": name, "description": description})
    return {"data": GroupRead.model_validate(row).model_dump(by_alias=True)}


@router.delete("/{group_id}", status_code=204)
def delete_group(group_id: int, conn=Depends(get_db)):
    _group_or_404(conn, group_id)
    group_dal.delete(conn, group_id)
    return Response(status_code=204)


@router.get("/{group_id}/items")
def list_items(group_id: int, conn=Depends(get_db)) -> dict:
    _group_or_404(conn, group_id)
    items = group_item_dal.list_by_group(conn, group_id)
    return {"data": [_dump_item(item) for item in items]}


@router.post("/{group_id}/items", status_code=201)
def add_item(group_id: int, payload: GroupItemCreate, conn=Depends(get_db)) -> dict:
    _group_or_404(conn, group_id)
    if payload.template_id <= 0:
        raise ApiError(400, "VALIDATION_ERROR", "templateId must be a positive integer.")
    if payload.sort_order < 0:
        raise ApiError(400, "VALIDATION_ERROR", "sortOrder must be >= 0.")
    if not _template_exists(conn, payload.template_id):
        raise ApiError(404, "TEMPLATE_NOT_FOUND", "Template not found.")
    if group_item_dal.get_by_group_and_template(conn, group_id, payload.template_id) is not None:
        raise ApiError(409, "GROUP_ITEM_EXISTS", "This template is already in the group.")
    item_id = group_item_dal.create(
        conn, group_id, payload.template_id, payload.sort_order, utc_now_iso()
    )
    return {"data": _dump_item(group_item_dal.get_by_id(conn, item_id))}


@router.put("/{group_id}/items/{item_id}")
def update_item(group_id: int, item_id: int, payload: GroupItemUpdate, conn=Depends(get_db)) -> dict:
    _group_or_404(conn, group_id)
    item = _item_or_404(conn, item_id)
    if item["group_template_id"] != group_id:
        raise ApiError(404, "GROUP_ITEM_NOT_FOUND", "Group item not found.")
    if payload.sort_order < 0:
        raise ApiError(400, "VALIDATION_ERROR", "sortOrder must be >= 0.")
    row = group_item_dal.update_sort_order(conn, item_id, payload.sort_order)
    return {"data": _dump_item(row)}


@router.delete("/{group_id}/items/{item_id}", status_code=204)
def remove_item(group_id: int, item_id: int, conn=Depends(get_db)):
    _group_or_404(conn, group_id)
    item = _item_or_404(conn, item_id)
    if item["group_template_id"] != group_id:
        raise ApiError(404, "GROUP_ITEM_NOT_FOUND", "Group item not found.")
    group_item_dal.delete(conn, item_id)
    return Response(status_code=204)
