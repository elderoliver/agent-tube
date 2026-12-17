"""Project CRUD endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from app.dal import project_dal
from app.database import get_db
from app.errors import ApiError
from app.models.project import ProjectCreate, ProjectRead, ProjectSummary, ProjectUpdate
from app.services import storage_service
from app.utils import utc_now_iso

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _project_or_404(conn, project_id: int) -> dict:
    row = project_dal.get_by_id(conn, project_id)
    if row is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "Project not found.")
    return row


@router.get("")
def list_projects(conn=Depends(get_db)) -> dict:
    rows = project_dal.list_all(conn)
    data = [ProjectSummary.model_validate(row).model_dump(by_alias=True) for row in rows]
    return {"data": data}


@router.post("", status_code=201)
def create_project(payload: ProjectCreate, conn=Depends(get_db)) -> dict:
    name = (payload.name or "").strip()
    if not name:
        raise ApiError(400, "VALIDATION_ERROR", "Project name is required.")
    project_id = project_dal.create(conn, name=name, now=utc_now_iso())
    try:
        folder_path = storage_service.create_project_folder(project_id)
    except Exception as exc:
        raise ApiError(500, "STORAGE_ERROR", f"Could not create project folder: {exc}") from exc
    row = project_dal.update(conn, project_id, {"folder_path": folder_path})
    return {"data": ProjectRead.model_validate(row).model_dump(by_alias=True)}


@router.get("/{project_id}")
def get_project(project_id: int, conn=Depends(get_db)) -> dict:
    row = _project_or_404(conn, project_id)
    return {"data": ProjectRead.model_validate(row).model_dump(by_alias=True)}


@router.put("/{project_id}")
def update_project(project_id: int, payload: ProjectUpdate, conn=Depends(get_db)) -> dict:
    fields = payload.model_dump(exclude_unset=True, exclude_none=True)
    if "name" in fields:
        name = (fields["name"] or "").strip()
        if not name:
            raise ApiError(400, "VALIDATION_ERROR", "Project name is required.")
        fields["name"] = name
    row = project_dal.update(conn, project_id, fields)
    if row is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "Project not found.")
    return {"data": ProjectRead.model_validate(row).model_dump(by_alias=True)}


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: int, conn=Depends(get_db)):
    _project_or_404(conn, project_id)
    project_dal.delete(conn, project_id)
    try:
        storage_service.delete_project_folder(project_id)
    except Exception:
        # Best-effort cleanup: the row is already removed from the database.
        pass
    return Response(status_code=204)
