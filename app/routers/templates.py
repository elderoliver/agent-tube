"""Template and template resource endpoints."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from fastapi.responses import FileResponse

from app.config import MAX_UPLOAD_SIZE_BYTES
from app.dal import effect_dal, resource_dal, template_dal
from app.database import get_db
from app.errors import ApiError
from app.models.effect import EffectRead
from app.models.resource import RESOURCE_TYPES, ResourceRead
from app.models.template import TemplateCreate, TemplateRead, TemplateSummary, TemplateUpdate
from app.services import storage_service
from app.utils import utc_now_iso

router = APIRouter(prefix="/api", tags=["templates"])

_FILE_TYPES = ("IMAGE", "VIDEO", "AUDIO")
_PROMPT_TYPES = ("PROMPT_VIDEO", "PROMPT_AUDIO")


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


def _validate_template_fields(
    name: str,
    type_: int,
    duration: Optional[float],
    prompt: str,
    transparency: Optional[int],
    size_x: Optional[int],
    size_y: Optional[int],
    keep_audio,
    keep_video,
) -> dict:
    name = (name or "").strip()
    if not name:
        raise ApiError(400, "VALIDATION_ERROR", "Template name is required.")
    if len(name) > 100:
        raise ApiError(400, "VALIDATION_ERROR", "Template name must be at most 100 characters.")
    if type_ not in (1, 2):
        raise ApiError(400, "VALIDATION_ERROR", "Template type must be 1 (pre-editing) or 2 (editing).")
    if duration is not None and duration <= 0:
        raise ApiError(400, "VALIDATION_ERROR", "Duration must be a positive number.")
    transparency = 100 if transparency is None else transparency
    if not (0 <= transparency <= 100):
        raise ApiError(400, "VALIDATION_ERROR", "Transparency must be between 0 and 100.")
    if size_x is not None and size_x <= 0:
        raise ApiError(400, "VALIDATION_ERROR", "Size X must be a positive integer.")
    if size_y is not None and size_y <= 0:
        raise ApiError(400, "VALIDATION_ERROR", "Size Y must be a positive integer.")
    return {
        "name": name,
        "type": type_,
        "duration": duration,
        "prompt": prompt or "",
        "transparency": transparency,
        "size_x": size_x,
        "size_y": size_y,
        "keep_audio": 1 if keep_audio else 0,
        "keep_video": 1 if keep_video else 0,
    }


def _effects_read(conn, kind: str, fk_id: int) -> list[dict]:
    """Load applied effects (camelCase) for a template or resource."""
    table = "tblTemplateEffects" if kind == "template" else "tblResourceEffects"
    if not template_dal.table_exists(conn, table):
        return []
    return [
        EffectRead.model_validate(row).model_dump(by_alias=True)
        for row in effect_dal.list_by(conn, kind, fk_id)
    ]


def _resource_read(conn, row: dict) -> ResourceRead:
    resource = ResourceRead.model_validate(row)
    resource.effects = _effects_read(conn, "resource", row["id"])
    return resource


def _template_read(conn, row: dict) -> dict:
    resources = [
        _resource_read(conn, r)
        for r in resource_dal.list_by_template(conn, row["id"])
    ]
    template = TemplateRead.model_validate(row)
    template.resources = resources
    template.effects = _effects_read(conn, "template", row["id"])
    return template.model_dump(by_alias=True)


def _resolve_keep_video(
    keep_video: Optional[int],
    cut_video: Optional[int],
    default: int = 1,
) -> int:
    """Resolve the stored ``keep_video`` flag from ``keepVideo`` / ``cutVideo``.

    ``cutVideo`` is the inverse of ``keepVideo``: cutting the video means
    ``keep_video = 0``.
    """
    if keep_video is not None:
        return 1 if keep_video else 0
    if cut_video is not None:
        return 0 if cut_video else 1
    return default


def _validate_type(type_: str) -> str:
    if type_ not in RESOURCE_TYPES:
        raise ApiError(400, "VALIDATION_ERROR", "Invalid resource type.")
    return type_


def _ext_ok(type_: str, filename: str) -> bool:
    ext = Path(filename or "").suffix.lower()
    return ext in storage_service.allowed_extensions(type_)


def _upload_size(upload_file: UploadFile) -> int:
    f = upload_file.file
    pos = f.tell()
    f.seek(0, 2)
    size = f.tell()
    f.seek(pos)
    return size


# --- Templates -----------------------------------------------------------------

@router.get("/templates")
def list_templates(type: Optional[int] = None, conn=Depends(get_db)) -> dict:
    if type is not None and type not in (1, 2):
        raise ApiError(400, "VALIDATION_ERROR", "type must be 1 or 2.")
    rows = template_dal.list_all(conn, type)
    data = [TemplateSummary.model_validate(row).model_dump(by_alias=True) for row in rows]
    return {"data": data}


@router.post("/templates", status_code=201)
def create_template(payload: TemplateCreate, conn=Depends(get_db)) -> dict:
    fields = _validate_template_fields(
        payload.name,
        payload.type,
        payload.duration,
        payload.prompt,
        payload.transparency,
        payload.size_x,
        payload.size_y,
        payload.keep_audio,
        _resolve_keep_video(payload.keep_video, payload.cut_video),
    )
    template_id = template_dal.create(conn, fields, utc_now_iso())
    return {"data": _template_read(conn, template_dal.get_by_id(conn, template_id))}


@router.get("/templates/{template_id}")
def get_template(template_id: int, conn=Depends(get_db)) -> dict:
    row = _template_or_404(conn, template_id)
    return {"data": _template_read(conn, row)}


@router.put("/templates/{template_id}")
def update_template(template_id: int, payload: TemplateUpdate, conn=Depends(get_db)) -> dict:
    current = _template_or_404(conn, template_id)
    data = payload.model_dump(exclude_unset=True, exclude_none=True)
    if "keep_video" not in data and "cut_video" in data:
        data["keep_video"] = _resolve_keep_video(None, data["cut_video"])
    fields = _validate_template_fields(
        data.get("name", current["name"]),
        data.get("type", current["type"]),
        data.get("duration", current["duration"]),
        data.get("prompt", current["prompt"]),
        data.get("transparency", current["transparency"]),
        data.get("size_x", current["size_x"]),
        data.get("size_y", current["size_y"]),
        data.get("keep_audio", current["keep_audio"]),
        data.get("keep_video", current["keep_video"]),
    )
    row = template_dal.update(conn, template_id, fields)
    return {"data": _template_read(conn, row)}


@router.delete("/templates/{template_id}", status_code=204)
def delete_template(template_id: int, conn=Depends(get_db)):
    _template_or_404(conn, template_id)
    template_dal.delete(conn, template_id)
    return Response(status_code=204)


# --- Resources -----------------------------------------------------------------

@router.get("/templates/{template_id}/resources")
def list_resources(template_id: int, conn=Depends(get_db)) -> dict:
    _template_or_404(conn, template_id)
    rows = resource_dal.list_by_template(conn, template_id)
    data = [_resource_read(conn, r).model_dump(by_alias=True) for r in rows]
    return {"data": data}


@router.get("/resources/{resource_id}")
def get_resource(resource_id: int, conn=Depends(get_db)) -> dict:
    row = _resource_or_404(conn, resource_id)
    return {"data": _resource_read(conn, row).model_dump(by_alias=True)}


@router.get("/resources/{resource_id}/file")
def get_resource_file(resource_id: int, conn=Depends(get_db)):
    """Serve a locally-stored resource file so the UI can preview it."""
    row = _resource_or_404(conn, resource_id)
    path = storage_service.resolve_template_resource_file(row["file_path"])
    if path is None:
        raise ApiError(404, "RESOURCE_FILE_NOT_FOUND", "Resource file not found.")
    return FileResponse(path)


@router.post("/templates/{template_id}/resources", status_code=201)
def create_resource(
    template_id: int,
    type: str = Form(...),
    prompt: Optional[str] = Form(None),
    url: Optional[str] = Form(None),
    size_x: Optional[int] = Form(None, alias="sizeX"),
    size_y: Optional[int] = Form(None, alias="sizeY"),
    position_x: Optional[float] = Form(None, alias="positionX"),
    position_y: Optional[float] = Form(None, alias="positionY"),
    sort_order: int = Form(0, alias="sortOrder"),
    file: Optional[UploadFile] = File(None),
    conn=Depends(get_db),
) -> dict:
    _template_or_404(conn, template_id)
    type_ = _validate_type(type)
    if sort_order < 0:
        raise ApiError(400, "VALIDATION_ERROR", "sortOrder must be >= 0.")
    if size_x is not None and size_x <= 0:
        raise ApiError(400, "VALIDATION_ERROR", "Size X must be a positive integer.")
    if size_y is not None and size_y <= 0:
        raise ApiError(400, "VALIDATION_ERROR", "Size Y must be a positive integer.")

    file_path: Optional[str] = None
    if type_ in _PROMPT_TYPES:
        prompt = (prompt or "").strip()
        if not prompt:
            raise ApiError(400, "VALIDATION_ERROR", "Prompt is required for PROMPT_* resources.")
    else:
        has_file = file is not None and bool(file.filename)
        has_url = bool((url or "").strip())
        if has_file == has_url:
            raise ApiError(400, "VALIDATION_ERROR", "Provide exactly one of file or url.")
        if has_file:
            if not _ext_ok(type_, file.filename):
                raise ApiError(400, "INVALID_FILE_TYPE", "File extension does not match the resource type.")
            if _upload_size(file) > MAX_UPLOAD_SIZE_BYTES:
                raise ApiError(400, "FILE_TOO_LARGE", "File exceeds the maximum allowed size.")
            file_path = storage_service.save_template_resource_file(template_id, file)
        else:
            file_path = (url or "").strip()

    resource_id = resource_dal.create(
        conn,
        template_id,
        type_,
        prompt,
        file_path,
        size_x,
        size_y,
        position_x,
        position_y,
        sort_order,
        utc_now_iso(),
    )
    row = resource_dal.get_by_id(conn, resource_id)
    return {"data": ResourceRead.model_validate(row).model_dump(by_alias=True)}


@router.put("/resources/{resource_id}")
def update_resource(
    resource_id: int,
    type: Optional[str] = Form(None),
    prompt: Optional[str] = Form(None),
    url: Optional[str] = Form(None),
    size_x: Optional[int] = Form(None, alias="sizeX"),
    size_y: Optional[int] = Form(None, alias="sizeY"),
    position_x: Optional[float] = Form(None, alias="positionX"),
    position_y: Optional[float] = Form(None, alias="positionY"),
    sort_order: Optional[int] = Form(None, alias="sortOrder"),
    file: Optional[UploadFile] = File(None),
    conn=Depends(get_db),
) -> dict:
    current = _resource_or_404(conn, resource_id)
    type_ = _validate_type(type) if type is not None else current["type"]

    fields: dict = {}
    if type is not None:
        fields["type"] = type_
    if prompt is not None:
        fields["prompt"] = prompt
    if size_x is not None:
        if size_x <= 0:
            raise ApiError(400, "VALIDATION_ERROR", "Size X must be a positive integer.")
        fields["size_x"] = size_x
    if size_y is not None:
        if size_y <= 0:
            raise ApiError(400, "VALIDATION_ERROR", "Size Y must be a positive integer.")
        fields["size_y"] = size_y
    if position_x is not None:
        fields["position_x"] = position_x
    if position_y is not None:
        fields["position_y"] = position_y
    if sort_order is not None:
        if sort_order < 0:
            raise ApiError(400, "VALIDATION_ERROR", "sortOrder must be >= 0.")
        fields["sort_order"] = sort_order

    has_file = file is not None and bool(file.filename)
    has_url = bool((url or "").strip())
    if has_file and has_url:
        raise ApiError(400, "VALIDATION_ERROR", "Provide at most one of file or url.")
    if has_file:
        if type_ not in _FILE_TYPES:
            raise ApiError(400, "VALIDATION_ERROR", "Files are not allowed for PROMPT_* resources.")
        if not _ext_ok(type_, file.filename):
            raise ApiError(400, "INVALID_FILE_TYPE", "File extension does not match the resource type.")
        if _upload_size(file) > MAX_UPLOAD_SIZE_BYTES:
            raise ApiError(400, "FILE_TOO_LARGE", "File exceeds the maximum allowed size.")
        new_path = storage_service.save_template_resource_file(current["template_id"], file)
        storage_service.delete_template_resource_file(current["file_path"])
        fields["file_path"] = new_path
    elif has_url:
        if type_ in _PROMPT_TYPES:
            raise ApiError(400, "VALIDATION_ERROR", "URL is not allowed for PROMPT_* resources.")
        fields["file_path"] = (url or "").strip()

    if type_ in _PROMPT_TYPES:
        if "file_path" not in fields and current["file_path"]:
            storage_service.delete_template_resource_file(current["file_path"])
            fields["file_path"] = None
        effective_prompt = fields.get("prompt", current["prompt"])
        if not (effective_prompt or "").strip():
            raise ApiError(400, "VALIDATION_ERROR", "Prompt is required for PROMPT_* resources.")

    row = resource_dal.update(conn, resource_id, fields)
    return {"data": ResourceRead.model_validate(row).model_dump(by_alias=True)}


@router.delete("/resources/{resource_id}", status_code=204)
def delete_resource(resource_id: int, conn=Depends(get_db)):
    row = _resource_or_404(conn, resource_id)
    storage_service.delete_template_resource_file(row["file_path"])
    resource_dal.delete(conn, resource_id)
    return Response(status_code=204)



