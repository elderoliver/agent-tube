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
from app.services import media_service, pre_edit_service, storage_service
from app.utils import normalize_time_ini, utc_now_iso

router = APIRouter(prefix="/api", tags=["templates"])

_FILE_TYPES = ("IMAGE", "VIDEO", "AUDIO")
_PROMPT_TYPES = ("PROMPT_IMAGE", "PROMPT_VIDEO", "PROMPT_AUDIO")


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


def _flag_or_none(value: Optional[int]) -> Optional[int]:
    """Normalize a nullable 0/1 flag: ``None`` stays ``None``, truthy is 1, falsy is 0."""
    if value is None:
        return None
    return 1 if value else 0


def _validate_template_fields(
    name: str,
    duration: Optional[float],
    prompt: str,
    transparency: Optional[int],
    size_x: Optional[int],
    size_y: Optional[int],
    keep_audio: Optional[int],
    cut_video: Optional[int],
) -> dict:
    name = (name or "").strip()
    if not name:
        raise ApiError(400, "VALIDATION_ERROR", "Template name is required.")
    if len(name) > 100:
        raise ApiError(400, "VALIDATION_ERROR", "Template name must be at most 100 characters.")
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
        "duration": duration,
        "prompt": prompt or "",
        "transparency": transparency,
        "size_x": size_x,
        "size_y": size_y,
        "keep_audio": _flag_or_none(keep_audio),
        "cut_video": _flag_or_none(cut_video),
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


def _resolve_cut_video(
    keep_video: Optional[int],
    cut_video: Optional[int],
) -> Optional[int]:
    """Resolve the stored ``cut_video`` flag from ``cutVideo`` / ``keepVideo``.

    ``keepVideo`` is the legacy inverse of ``cutVideo``: keeping the video means
    ``cut_video = 0``. ``None`` means the option is not set (stored as NULL).
    """
    if cut_video is not None:
        return 1 if cut_video else 0
    if keep_video is not None:
        return 0 if keep_video else 1
    return None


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


def _parse_optional_int(value: Optional[str], label: str) -> Optional[int]:
    """Parse an optional multipart integer field; blank values mean ``null``."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        raise ApiError(400, "VALIDATION_ERROR", f"{label} must be an integer.")


def _parse_optional_float(value: Optional[str], label: str) -> Optional[float]:
    """Parse an optional multipart number field; blank values mean ``null``."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        raise ApiError(400, "VALIDATION_ERROR", f"{label} must be a number.")


def _is_remote_url(value: Optional[str]) -> bool:
    text = (value or "").strip().lower()
    return text.startswith("http://") or text.startswith("https://")


# --- Templates -----------------------------------------------------------------

@router.get("/templates")
def list_templates(conn=Depends(get_db)) -> dict:
    rows = template_dal.list_all(conn)
    data = [TemplateSummary.model_validate(row).model_dump(by_alias=True) for row in rows]
    return {"data": data}


@router.post("/templates", status_code=201)
def create_template(payload: TemplateCreate, conn=Depends(get_db)) -> dict:
    fields = _validate_template_fields(
        payload.name,
        payload.duration,
        payload.prompt,
        payload.transparency,
        payload.size_x,
        payload.size_y,
        payload.keep_audio,
        _resolve_cut_video(payload.keep_video, payload.cut_video),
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
    # Keep explicit nulls so nullable options can be reset to NULL.
    data = payload.model_dump(exclude_unset=True)
    cut_video = current["cut_video"]
    if "cut_video" in data or "keep_video" in data:
        cut_video = _resolve_cut_video(data.get("keep_video"), data.get("cut_video"))
    fields = _validate_template_fields(
        data.get("name", current["name"]),
        data.get("duration", current["duration"]),
        data.get("prompt", current["prompt"]),
        data.get("transparency", current["transparency"]),
        data.get("size_x", current["size_x"]),
        data.get("size_y", current["size_y"]),
        data.get("keep_audio", current["keep_audio"]),
        cut_video,
    )
    row = template_dal.update(conn, template_id, fields)
    return {"data": _template_read(conn, row)}


@router.delete("/templates/{template_id}", status_code=204)
def delete_template(template_id: int, conn=Depends(get_db)):
    _template_or_404(conn, template_id)
    # Generated project templates only own downloaded assets; uploads shared
    # with the library template stay on disk.
    if not pre_edit_service.delete_generated_template(conn, template_id):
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


@router.get("/resources/{resource_id}/properties")
def get_resource_properties(resource_id: int, conn=Depends(get_db)) -> dict:
    """Return the technical properties of a resource file.

    Size, format, codecs and bitrates are probed on demand (see
    ``media_service.probe_media``) when the Properties panel of the review step
    is expanded, so no metadata has to be stored or refreshed per upload.
    """
    row = _resource_or_404(conn, resource_id)
    if _is_remote_url(row["file_path"]):
        # Only downloaded files can be probed: an unfetched prompt result has
        # no local media yet.
        raise ApiError(404, "RESOURCE_FILE_NOT_FOUND", "Resource file not found.")
    path = storage_service.resolve_template_resource_file(row["file_path"])
    properties = media_service.probe_media(path, row["type"]) if path is not None else None
    if properties is None:
        raise ApiError(404, "RESOURCE_FILE_NOT_FOUND", "Resource file not found.")
    return {"data": properties}


@router.post("/templates/{template_id}/resources", status_code=201)
def create_resource(
    template_id: int,
    type: str = Form(...),
    prompt: Optional[str] = Form(None),
    url: Optional[str] = Form(None),
    size_x: Optional[str] = Form(None, alias="sizeX"),
    size_y: Optional[str] = Form(None, alias="sizeY"),
    position_x: Optional[str] = Form(None, alias="positionX"),
    position_y: Optional[str] = Form(None, alias="positionY"),
    sort_order: Optional[str] = Form(None, alias="sortOrder"),
    time_ini: Optional[str] = Form(None, alias="timeIni"),
    file: Optional[UploadFile] = File(None),
    conn=Depends(get_db),
) -> dict:
    _template_or_404(conn, template_id)
    type_ = _validate_type(type)
    size_x_value = _parse_optional_int(size_x, "Size X")
    size_y_value = _parse_optional_int(size_y, "Size Y")
    position_x_value = _parse_optional_float(position_x, "Position X")
    position_y_value = _parse_optional_float(position_y, "Position Y")
    sort_order_value = _parse_optional_int(sort_order, "sortOrder")
    if sort_order_value is not None and sort_order_value < 0:
        raise ApiError(400, "VALIDATION_ERROR", "sortOrder must be >= 0.")
    if size_x_value is not None and size_x_value <= 0:
        raise ApiError(400, "VALIDATION_ERROR", "Size X must be a positive integer.")
    if size_y_value is not None and size_y_value <= 0:
        raise ApiError(400, "VALIDATION_ERROR", "Size Y must be a positive integer.")

    # prompt and file_path are nullable: omitted or blank values store NULL.
    prompt_value = (prompt or "").strip() or None
    file_path: Optional[str] = None
    if type_ in _FILE_TYPES:
        has_file = file is not None and bool(file.filename)
        has_url = bool((url or "").strip())
        if has_file and has_url:
            raise ApiError(400, "VALIDATION_ERROR", "Provide at most one of file or url.")
        if has_file:
            if not _ext_ok(type_, file.filename):
                raise ApiError(400, "INVALID_FILE_TYPE", "File extension does not match the resource type.")
            if _upload_size(file) > MAX_UPLOAD_SIZE_BYTES:
                raise ApiError(400, "FILE_TOO_LARGE", "File exceeds the maximum allowed size.")
            file_path = storage_service.save_template_resource_file(template_id, file)
        elif has_url:
            file_path = (url or "").strip()

    resource_id = resource_dal.create(
        conn,
        template_id,
        type_,
        prompt_value,
        file_path,
        size_x_value,
        size_y_value,
        position_x_value,
        position_y_value,
        sort_order_value,
        normalize_time_ini(time_ini),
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
    size_x: Optional[str] = Form(None, alias="sizeX"),
    size_y: Optional[str] = Form(None, alias="sizeY"),
    position_x: Optional[str] = Form(None, alias="positionX"),
    position_y: Optional[str] = Form(None, alias="positionY"),
    sort_order: Optional[str] = Form(None, alias="sortOrder"),
    time_ini: Optional[str] = Form(None, alias="timeIni"),
    file: Optional[UploadFile] = File(None),
    conn=Depends(get_db),
) -> dict:
    current = _resource_or_404(conn, resource_id)
    type_ = _validate_type(type) if type is not None else current["type"]

    # Only fields present in the request are updated; blank values store NULL.
    fields: dict = {}
    if type is not None:
        fields["type"] = type_
    if prompt is not None:
        fields["prompt"] = prompt.strip() or None
    if size_x is not None:
        size_x_value = _parse_optional_int(size_x, "Size X")
        if size_x_value is not None and size_x_value <= 0:
            raise ApiError(400, "VALIDATION_ERROR", "Size X must be a positive integer.")
        fields["size_x"] = size_x_value
    if size_y is not None:
        size_y_value = _parse_optional_int(size_y, "Size Y")
        if size_y_value is not None and size_y_value <= 0:
            raise ApiError(400, "VALIDATION_ERROR", "Size Y must be a positive integer.")
        fields["size_y"] = size_y_value
    if position_x is not None:
        fields["position_x"] = _parse_optional_float(position_x, "Position X")
    if position_y is not None:
        fields["position_y"] = _parse_optional_float(position_y, "Position Y")
    if sort_order is not None:
        sort_order_value = _parse_optional_int(sort_order, "sortOrder")
        if sort_order_value is not None and sort_order_value < 0:
            raise ApiError(400, "VALIDATION_ERROR", "sortOrder must be >= 0.")
        fields["sort_order"] = sort_order_value
    if time_ini is not None:
        fields["time_ini"] = normalize_time_ini(time_ini)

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
    elif url is not None and type_ in _FILE_TYPES and _is_remote_url(current["file_path"]):
        # Clearing the URL field resets a URL-backed file path to NULL.
        fields["file_path"] = None

    was_prompt = current["type"] in _PROMPT_TYPES
    if (
        type_ in _PROMPT_TYPES
        and not was_prompt
        and "file_path" not in fields
        and current["file_path"]
    ):
        # A resource converted to a prompt type drops its upload/URL. Prompt
        # resources own no upload, but a generated one keeps the media that was
        # downloaded for its prompt, so unrelated edits must not clear it.
        storage_service.delete_template_resource_file(current["file_path"])
        fields["file_path"] = None

    prompt_changed = "prompt" in fields and fields["prompt"] != current["prompt"]
    if prompt_changed and type_ in _PROMPT_TYPES and current["file_path"]:
        # The media downloaded for the previous prompt does not answer the new
        # one: drop it so the next search downloads a matching result.
        storage_service.delete_template_resource_file(current["file_path"])
        fields["file_path"] = None

    row = resource_dal.update(conn, resource_id, fields)
    if prompt_changed and type_ in _PROMPT_TYPES:
        # A new prompt is a new search: the results downloaded for the previous
        # prompt do not apply, so the next search starts from the best result.
        pre_edit_service.reset_prompt_history(conn, resource_id)
    return {"data": ResourceRead.model_validate(row).model_dump(by_alias=True)}


@router.post("/resources/{resource_id}/refresh")
def refresh_resource(resource_id: int, conn=Depends(get_db)) -> dict:
    """Search the prompt of a generated resource again for a new media result."""
    row = pre_edit_service.refresh_prompt_resource(conn, resource_id)
    return {"data": _resource_read(conn, row).model_dump(by_alias=True)}


@router.delete("/resources/{resource_id}", status_code=204)
def delete_resource(resource_id: int, conn=Depends(get_db)):
    row = _resource_or_404(conn, resource_id)
    # Generated project resources own their downloaded asset; uploads shared with
    # the library template are never deleted with the resource.
    if not pre_edit_service.delete_generated_resource(conn, resource_id):
        storage_service.delete_template_resource_file(row["file_path"])
        resource_dal.delete(conn, resource_id)
    return Response(status_code=204)



