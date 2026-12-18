"""Project CRUD endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from app.dal import group_dal, group_item_dal, project_dal, project_template_dal, template_dal
from app.database import get_db
from app.errors import ApiError
from app.models.project import ProjectCreate, ProjectRead, ProjectSummary, ProjectUpdate
from app.models.project_template import GroupSelectionCreate, ProjectSettingsUpdate
from app.services import storage_service, template_view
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


@router.put("/{project_id}/settings")
def save_settings(project_id: int, payload: ProjectSettingsUpdate, conn=Depends(get_db)) -> dict:
    """Save process settings (Step 7)."""
    _project_or_404(conn, project_id)
    data = payload.model_dump(exclude_unset=True)
    fields: dict = {}

    if data.get("cut_duration") is not None:
        if data["cut_duration"] <= 0:
            raise ApiError(400, "VALIDATION_ERROR", "cutDuration must be a positive integer.")
        fields["cut_duration"] = data["cut_duration"]

    if data.get("export_fps") is not None:
        if not (1 <= data["export_fps"] <= 60):
            raise ApiError(400, "VALIDATION_ERROR", "exportFps must be between 1 and 60.")
        fields["export_fps"] = data["export_fps"]

    if data.get("output_width") is not None:
        if data["output_width"] <= 0:
            raise ApiError(400, "VALIDATION_ERROR", "outputWidth must be a positive integer.")
        fields["output_width"] = data["output_width"]

    if data.get("output_height") is not None:
        if data["output_height"] <= 0:
            raise ApiError(400, "VALIDATION_ERROR", "outputHeight must be a positive integer.")
        fields["output_height"] = data["output_height"]

    if data.get("keep_audio") is not None:
        fields["keep_audio"] = 1 if data["keep_audio"] else 0

    for key in ("video_prompt", "audio_prompt", "export_bitrate"):
        if data.get(key) is not None:
            fields[key] = data[key] or None

    for key in ("export_codec", "export_audio_codec"):
        if data.get(key):
            fields[key] = data[key]

    fields["status"] = "SETTINGS_SAVED"
    row = project_dal.update(conn, project_id, fields)
    if row is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "Project not found.")
    return {"data": ProjectRead.model_validate(row).model_dump(by_alias=True)}


@router.post("/{project_id}/group")
def assign_group(project_id: int, payload: GroupSelectionCreate, conn=Depends(get_db)) -> dict:
    """Assign a template group and the selected templates to the project (Step 7)."""
    project = _project_or_404(conn, project_id)
    if not project.get("source_file"):
        raise ApiError(400, "SOURCE_FILE_REQUIRED", "Upload a video before selecting a template group.")

    group = group_dal.get_by_id(conn, payload.group_id)
    if group is None:
        raise ApiError(404, "GROUP_NOT_FOUND", "Template group not found.")

    template_ids = list(dict.fromkeys(payload.template_ids))
    if not template_ids:
        raise ApiError(400, "VALIDATION_ERROR", "Select at least one template.")
    if any(tid <= 0 for tid in template_ids):
        raise ApiError(400, "VALIDATION_ERROR", "templateIds must be positive integers.")

    group_items = group_item_dal.list_by_group(conn, payload.group_id)
    group_template_ids = {row["template_id"] for row in group_items}
    order_map = {row["template_id"]: row["sort_order"] for row in group_items}

    items: list[tuple[int, int, int]] = []
    for index, template_id in enumerate(template_ids):
        if template_id not in group_template_ids:
            raise ApiError(400, "TEMPLATE_NOT_IN_GROUP", f"Template {template_id} does not belong to the selected group.")
        template = template_dal.get_by_id(conn, template_id)
        if template is None:
            raise ApiError(400, "TEMPLATE_NOT_IN_GROUP", f"Template {template_id} not found.")
        items.append((template_id, template["type"], order_map.get(template_id, index)))

    project_template_dal.replace_selection(conn, project_id, items)
    fields = {"group_template_id": payload.group_id, "status": "SETTINGS_SAVED"}
    row = project_dal.update(conn, project_id, fields)
    if row is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "Project not found.")
    return {"data": ProjectRead.model_validate(row).model_dump(by_alias=True)}


@router.get("/{project_id}/selection")
def get_selection(project_id: int, conn=Depends(get_db)) -> dict:
    """Return the project's selected templates with nested resources/effects."""
    _project_or_404(conn, project_id)
    rows = project_template_dal.list_by_project(conn, project_id)
    data: list[dict] = []
    for pt in rows:
        template = template_dal.get_by_id(conn, pt["template_id"])
        if template is None:
            continue
        detail = template_view.template_read(conn, template)
        detail["projectTemplateId"] = pt["id"]
        detail["phase"] = pt["phase"]
        detail["approved"] = pt["approved"]
        detail["removed"] = pt["removed"]
        detail["sortOrder"] = pt["sort_order"]
        data.append(detail)
    return {"data": data}
