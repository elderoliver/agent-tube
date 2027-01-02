"""Pre-editing analysis service (Step 8).

After Whisper finishes the transcription, the pre-editing process fills the
standard agent prompt variables and invokes the AI agent saved by the user.
The agent answer is stored next to the transcript
(``data/projects/{id}/transcripts/suggestion.json``) so the UI can display it
below the transcription.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Callable

from app import database
from app.dal import (
    agent_dal,
    effect_dal,
    project_dal,
    project_template_dal,
    resource_dal,
    template_dal,
)
from app.effects.list_effects import get_effect, resolve_parameters
from app.errors import ApiError
from app.models.resource import RESOURCE_TYPES
from app.models.transcript import TranscriptRead
from app.services import (
    job_service,
    llm_service,
    serpapi_service,
    storage_service,
    transcription_service,
)
from app.utils import normalize_time_ini, utc_now_iso

logger = logging.getLogger("agenttube")

ProgressCallback = Callable[[int, str], None]
MessageCallback = Callable[[str], None]

SUGGESTION_FILENAME = "suggestion.json"
TRANSCRIPT_FILENAME = "transcript.txt"
# SerpAPI results already used per generated resource (rotated on refresh).
SERPAPI_HISTORY_FILENAME = "serpapi_history.json"

# How many search results are tried before giving up on a download.
_MAX_DOWNLOAD_ATTEMPTS = 3

# Share of the job progress (0..100) consumed by the Whisper transcription;
# the remaining progress is reserved for the LLM suggestion call.
_TRANSCRIPTION_PROGRESS_SHARE = 85
_SUGGESTION_PROGRESS_START = 90

# Resource kinds the editing agent fills with a generated prompt ("action").
_PROMPT_RESOURCE_TYPES = ("PROMPT_IMAGE", "PROMPT_VIDEO", "PROMPT_AUDIO")

# Media kind searched via SerpAPI for each PROMPT_* resource type.
_PROMPT_TYPE_MEDIA_KIND = {
    "PROMPT_IMAGE": "IMAGE",
    "PROMPT_VIDEO": "VIDEO",
    "PROMPT_AUDIO": "AUDIO",
}

# Text injected into the {output_format} placeholder of the saved agent prompt.
OUTPUT_FORMAT = """\
Return ONLY a valid JSON array (no markdown code fences and no extra text) with \
exactly one object for each template you selected. Use this shape:

[
  {
    "templateId": 1,
    "resources": [
      {
        "type": "PROMPT_IMAGE",
        "action": "text to search/generate (null for IMAGE/VIDEO/AUDIO)",
        "timeIni": "01:35"
      }
    ],
    "effects": [
      { "effectName": "EFFECT_CUT_VIDEO", "parameters": ["0", "5"] }
    ]
  }
]

Rules:
- "templateId" must be one of the provided template ids.
- "resources" lists the resources of that template in the provided order. For
  PROMPT_IMAGE, PROMPT_VIDEO or PROMPT_AUDIO set "action" to the prompt text;
  for IMAGE, VIDEO or AUDIO set "action" to null.
- Every resource must include "timeIni": the timestamp, in MM:SS format, where
  the resource starts appearing in the video, taken from the transcription
  timestamps (for example "01:35"). Zero-pad minutes and seconds.
- "effects" lists the effects of that template, each with "effectName" and
  "parameters" (the parameter values in the order shown in the template catalog).
"""


# --- Prompt variables ---------------------------------------------------------


def _format_duration(seconds: float | None) -> str:
    """Format a duration in seconds as ``HH:MM:SS``."""
    total = int(max(0.0, float(seconds or 0)))
    hours = total // 3600
    minutes = (total % 3600) // 60
    secs = total % 60
    return f"{hours:02}:{minutes:02}:{secs:02}"


def _output_size(project: dict) -> str:
    """Return the project's output size as ``WIDTHxHEIGHT`` (or ``original``)."""
    width = project.get("output_width") or project.get("width")
    height = project.get("output_height") or project.get("height")
    if width and height:
        return f"{width}x{height}"
    return "original"


def transcription_text(project_id: int, transcript: TranscriptRead | None) -> str:
    """Return the saved ``transcript.txt`` content (or rebuild it from segments)."""
    path = storage_service.transcripts_dir(project_id) / TRANSCRIPT_FILENAME
    if path.is_file():
        try:
            text = path.read_text(encoding="utf-8").strip()
            if text:
                return text
        except OSError:
            pass
    if transcript is None:
        return ""
    lines: list[str] = []
    for segment in transcript.segments:
        start = transcription_service.format_timestamp(segment.start)
        end = transcription_service.format_timestamp(segment.end)
        lines.append(f"[{start} --> {end}] {segment.text}".rstrip())
    return "\n".join(lines)


def _load_selected_templates(conn: sqlite3.Connection, project_id: int) -> list[dict]:
    """Return the project's selected templates with their resources and effects.

    Each resource carries its ``tblResourceEffects`` rows as ``effects`` so the
    resource-level effects configured on the library template are copied to the
    generated project templates.
    """
    has_template_effects = template_dal.table_exists(conn, "tblTemplateEffects")
    has_resource_effects = template_dal.table_exists(conn, "tblResourceEffects")
    templates: list[dict] = []
    for pt in project_template_dal.list_by_project(conn, project_id):
        template = template_dal.get_by_id(conn, pt["template_id"])
        if template is None:
            continue
        resources = resource_dal.list_by_template(conn, template["id"])
        for resource in resources:
            resource["effects"] = (
                effect_dal.list_by(conn, "resource", resource["id"])
                if has_resource_effects
                else []
            )
        template["resources"] = resources
        template["effects"] = (
            effect_dal.list_by(conn, "template", template["id"]) if has_template_effects else []
        )
        templates.append(template)
    return templates


def _effect_catalog_entry(effect: dict) -> dict:
    """Describe one applied effect for the agent using the effect catalog."""
    name = (effect.get("effect_name") or "").strip().upper()
    definition = get_effect(name)
    if definition is None:
        return {"effectName": name, "description": "", "parameters": []}
    return {
        "effectName": name,
        "description": definition.get("description") or "",
        "parameters": definition.get("parameters") or [],
    }


def build_template_catalog(templates: list[dict]) -> list[dict]:
    """Render the selected templates as the structure the agent receives."""
    catalog: list[dict] = []
    for template in templates:
        catalog.append(
            {
                "templateId": template["id"],
                "templateName": template["name"],
                "prompt": template.get("prompt") or "",
                "resources": [
                    {
                        "type": r["type"],
                        "prompt": r.get("prompt") or "",
                        "timeIni": r.get("time_ini"),
                    }
                    for r in template.get("resources", [])
                ],
                "effects": [
                    _effect_catalog_entry(e) for e in template.get("effects", [])
                ],
            }
        )
    return catalog


def build_prompt_variables(
    project: dict,
    transcript: TranscriptRead | None,
    templates: list[dict] | None = None,
) -> dict[str, str]:
    """Fill every standard agent prompt variable for the editing step."""
    project_id = int(project["id"])
    source_file = project.get("source_file") or ""
    file_name = (
        project.get("original_file_name")
        or (Path(source_file).name if source_file else "")
        or (transcript.video if transcript is not None else "")
    )
    transcript_duration = transcript.duration if transcript is not None else 0.0
    language = (transcript.language if transcript is not None else "") or ""
    catalog = build_template_catalog(templates or [])
    return {
        "language_name": language or "Unknown",
        "file_name": file_name or "unknown",
        "duration": _format_duration(project.get("duration") or transcript_duration),
        "output_size": _output_size(project),
        "video_transcription": transcription_text(project_id, transcript),
        "templates": json.dumps(catalog, ensure_ascii=False, indent=2),
        "output_format": OUTPUT_FORMAT,
    }


# --- Agent resolution ---------------------------------------------------------


def resolve_agent(conn: sqlite3.Connection, project: dict) -> dict:
    """Return the saved agent that answers the LLM call for the project.

    Uses the agent assigned to the project; when none is assigned, falls back to
    the most recently saved agent.
    """
    agent_id = project.get("agent_id")
    if agent_id:
        agent = agent_dal.get_by_id(conn, int(agent_id))
        if agent is None:
            raise ApiError(
                400,
                "AGENT_NOT_FOUND",
                "The agent assigned to this project no longer exists.",
            )
        return agent

    agents = agent_dal.list_all(conn)
    if not agents:
        raise ApiError(
            400,
            "AGENT_REQUIRED",
            "Create and save an AI agent before running the pre-editing process.",
        )
    return max(agents, key=lambda row: (row.get("updated_at") or "", row.get("id") or 0))


# --- Suggestion persistence ---------------------------------------------------


def _suggestion_path(project_id: int) -> Path:
    return storage_service.transcripts_dir(project_id) / SUGGESTION_FILENAME


def _effect_entry(effect: dict) -> dict:
    """Return one applied effect row as the camelCase suggestion entry."""
    values = [effect.get(f"parameter_{index}") for index in range(1, 5)]
    return {
        "id": effect.get("id"),
        "effectName": (effect.get("effect_name") or "").strip().upper(),
        "parameters": [value for value in values if value is not None],
    }


def _resource_effects(conn: sqlite3.Connection, resource_id: int) -> list[dict]:
    if not template_dal.table_exists(conn, "tblResourceEffects"):
        return []
    return effect_dal.list_by(conn, "resource", resource_id)


def _template_effects(conn: sqlite3.Connection, template_id: int) -> list[dict]:
    if not template_dal.table_exists(conn, "tblTemplateEffects"):
        return []
    return effect_dal.list_by(conn, "template", template_id)


def _generated_resource_entry(conn: sqlite3.Connection, row: dict) -> dict:
    """Return a generated ``tblTemplateResource`` row as a suggestion resource.

    The unresolved-prompt warning is not stored on the row: it is derived from
    a prompt resource without a downloaded file, so refreshing the resource
    clears it automatically.
    """
    type_ = (row.get("type") or "").strip().upper()
    is_prompt = type_ in _PROMPT_RESOURCE_TYPES
    prompt = (row.get("prompt") or None) if is_prompt else None
    file_path = row.get("file_path")
    warning: str | None = None
    if is_prompt and prompt and not file_path:
        kind = _PROMPT_TYPE_MEDIA_KIND.get(type_, type_).lower()
        warning = f'No {kind} result was found for "{prompt}".'
    return {
        "id": row.get("id"),
        "type": type_,
        "action": prompt,
        "prompt": prompt,
        "filePath": file_path,
        "timeIni": row.get("time_ini"),
        "sizeX": row.get("size_x"),
        "sizeY": row.get("size_y"),
        "positionX": row.get("position_x"),
        "positionY": row.get("position_y"),
        "sortOrder": row.get("sort_order"),
        "updatedAt": row.get("updated_at"),
        "effects": [_effect_entry(e) for e in _resource_effects(conn, row["id"])],
        "warning": warning,
    }


def _rebuild_templates(conn: sqlite3.Connection, stored: list) -> list[dict]:
    """Rebuild the generated templates of a suggestion from the database rows.

    ``suggestion.json`` keeps the record of the agent answer, while everything
    the user edits during the review lives on ``tblTemplate`` and its resources
    and effects. Reading those rows on every request keeps deleted resources,
    updated prompts, refreshed media and removed effects in sync without
    rewriting the file.
    """
    templates: list[dict] = []
    for entry in stored if isinstance(stored, list) else []:
        if not isinstance(entry, dict):
            continue
        template_id = _coerce_template_id(entry.get("id"))
        if template_id is None:
            continue
        row = template_dal.get_by_id(conn, template_id)
        if row is None:
            continue
        templates.append(
            {
                "id": template_id,
                "templateId": _coerce_template_id(entry.get("templateId")),
                "templateName": row.get("name") or entry.get("templateName") or "",
                "resources": [
                    _generated_resource_entry(conn, resource)
                    for resource in resource_dal.list_by_template(conn, template_id)
                ],
                "effects": [
                    _effect_entry(e) for e in _template_effects(conn, template_id)
                ],
            }
        )
    return templates


def read_suggestion(
    project_id: int,
    transcript: TranscriptRead | None = None,
    conn: sqlite3.Connection | None = None,
) -> dict | None:
    """Return the saved AI suggestion, or ``None`` when missing/stale.

    The ``templates`` of the answer are rebuilt from the generated rows so the
    review always shows the current state of the resources and effects.
    """
    path = _suggestion_path(project_id)
    if not path.is_file():
        return None
    current = transcript if transcript is not None else transcription_service.read_transcript(project_id)
    if current is None:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - corrupt file should behave as missing
        logger.warning("Could not read suggestion for project %s: %s", project_id, exc)
        return None
    if not isinstance(data, dict):
        return None
    if data.get("transcriptGeneratedAt") != current.generated_at:
        return None
    own_conn: sqlite3.Connection | None = None
    try:
        if conn is None:
            own_conn = database.connect()
            conn = own_conn
        data["templates"] = _rebuild_templates(conn, data.get("templates") or [])
    finally:
        if own_conn is not None:
            own_conn.close()
    return data


def _write_suggestion(project_id: int, **record) -> None:
    """Write the suggestion record (camelCase keys) next to the transcript."""
    path = _suggestion_path(project_id)
    path.write_text(
        json.dumps(record, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def parse_agent_json(content: str) -> list:
    """Extract and parse the JSON array returned by the agent."""
    text = (content or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        # Drop the opening fence (``` or ```json).
        body = lines[1:] if len(lines) > 1 else []
        if body and body[-1].strip() == "```":
            body = body[:-1]
        text = "\n".join(body).strip()
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1 or end < start:
        raise ApiError(
            502,
            "INVALID_LLM_JSON",
            "The AI agent did not return a JSON array. Update the agent prompt so "
            "it answers with the JSON format described by {output_format}.",
        )
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ApiError(
            502,
            "INVALID_LLM_JSON",
            f"The AI agent returned invalid JSON: {exc}",
        ) from exc
    if not isinstance(data, list):
        raise ApiError(
            502,
            "INVALID_LLM_JSON",
            "The AI agent answer must be a JSON array of templates.",
        )
    return data


def _coerce_template_id(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _resource_matcher(source_resources: list[dict]) -> Callable[[str], dict]:
    """Return a function that matches an entry type to a source template resource.

    Source resources of each type are handed out in their original order. Once
    every source resource of a type was used, matching starts over from the
    first one: the editing agent applies the same template resources several
    times (for example one IMAGE + PROMPT_IMAGE pair per person found in the
    video), so a repeated entry keeps the source resource's static
    configuration (``file_path``, size, position, sort order and effects)
    instead of being created empty. Types the template does not define match
    nothing (``{}``).
    """
    by_type: dict[str, list[dict]] = {}
    for resource in source_resources:
        type_ = str(resource.get("type") or "").strip().upper()
        by_type.setdefault(type_, []).append(resource)
    used: dict[str, int] = {}

    def match(type_: str) -> dict:
        candidates = by_type.get(type_) or []
        if not candidates:
            return {}
        index = used.get(type_, 0)
        used[type_] = index + 1
        return candidates[index % len(candidates)]

    return match


def _normalize_effect_values(effect_name: str, params: list) -> list[str]:
    """Return effect parameters normalized against the catalog when possible."""
    try:
        return resolve_parameters(effect_name, [str(p) for p in params])
    except ValueError:
        return ([str(p) for p in params] + [None, None, None, None])[:4]


def _copy_resource_effects(
    conn: sqlite3.Connection,
    resource_id: int,
    effects: list | None,
    now: str,
) -> list[dict]:
    """Copy the source resource's ``tblResourceEffects`` rows to ``resource_id``.

    Returns the copied effects as ``{effectName, parameters}`` entries for the
    saved suggestion record. Rows are copied verbatim (name and the four
    parameter columns) because they were already validated when configured.
    """
    saved: list[dict] = []
    for effect in effects or []:
        if not isinstance(effect, dict):
            continue
        effect_name = str(effect.get("effect_name") or "").strip().upper()
        if not effect_name:
            continue
        values = [effect.get(f"parameter_{index}") for index in range(1, 5)]
        effect_dal.insert(conn, "resource", resource_id, effect_name, values, now)
        saved.append(
            {
                "effectName": effect_name,
                "parameters": [value for value in values if value is not None],
            }
        )
    return saved


def _cleanup_generated_assets(conn: sqlite3.Connection, project_id: int) -> None:
    """Delete media downloaded for the previous run of generated templates.

    Only files inside the project's own ``assets`` folder are removed; uploads
    shared with the source templates are left on disk. The SerpAPI history of
    the removed resources is dropped as well.
    """
    rows = conn.execute(
        "SELECT r.id, r.file_path FROM tblTemplateResource r "
        "JOIN tblTemplate t ON t.id = r.template_id "
        "WHERE t.project_id = ?",
        (project_id,),
    ).fetchall()
    for row in rows:
        storage_service.delete_project_asset_file(project_id, row["file_path"])
        clear_serpapi_history(project_id, row["id"])


# --- SerpAPI history ----------------------------------------------------------


def _serpapi_history_path(project_id: int) -> Path:
    return storage_service.project_dir(project_id) / SERPAPI_HISTORY_FILENAME


def _load_serpapi_history(project_id: int) -> dict:
    """Return ``{resourceId: [url, ...]}`` with the results used per resource."""
    path = _serpapi_history_path(project_id)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - a corrupt file behaves as missing
        logger.warning("Could not read SerpAPI history for project %s: %s", project_id, exc)
        return {}
    return data if isinstance(data, dict) else {}


def _save_serpapi_history(project_id: int, history: dict) -> None:
    path = _serpapi_history_path(project_id)
    path.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")


def used_serpapi_urls(project_id: int, resource_id: int) -> list[str]:
    """Return the SerpAPI result URLs already used for a generated resource.

    Refreshing a prompt resource rotates to a result that was not used yet, so
    the history of every generated resource is kept in the project folder.
    """
    urls = _load_serpapi_history(project_id).get(str(resource_id)) or []
    return [str(url) for url in urls if url]


def record_serpapi_url(project_id: int, resource_id: int, url: str | None) -> None:
    """Remember that ``url`` was downloaded for ``resource_id`` (idempotent)."""
    if not url:
        return
    history = _load_serpapi_history(project_id)
    urls = [str(entry) for entry in (history.get(str(resource_id)) or []) if entry]
    if url in urls:
        return
    urls.append(url)
    history[str(resource_id)] = urls
    _save_serpapi_history(project_id, history)


def clear_serpapi_history(project_id: int, resource_id: int | None = None) -> None:
    """Forget the SerpAPI results used by a resource (or by the whole project)."""
    history = _load_serpapi_history(project_id)
    if not history:
        return
    if resource_id is None:
        history = {}
    elif str(resource_id) in history:
        history.pop(str(resource_id))
    else:
        return
    _save_serpapi_history(project_id, history)


def _download_result(
    kind: str,
    urls: list[str],
    project_id: int,
) -> tuple[str | None, str | None, str | None]:
    """Download the first working URL into the project's ``assets`` folder.

    Returns ``(url, file_path, error)``: ``url`` and ``file_path`` are ``None``
    when no candidate could be downloaded, and ``error`` holds the message of
    the last download failure (``None`` when there was nothing to try).
    """
    last_error: str | None = None
    for url in urls[:_MAX_DOWNLOAD_ATTEMPTS]:
        try:
            path = serpapi_service.download(
                url, storage_service.assets_dir(project_id), kind=kind
            )
        except ApiError as exc:
            last_error = exc.message
            logger.warning("Download failed for %s, trying next result: %s", url, exc.message)
            continue
        return url, path, None
    return None, None, last_error


def _resolve_prompt_resource(
    conn: sqlite3.Connection,
    project_id: int,
    resource_id: int,
    type_: str,
    prompt: str,
    report: MessageCallback | None = None,
) -> tuple[str | None, str | None]:
    """Search ``prompt`` via SerpAPI, download the first result and store its path.

    Returns ``(file_path, warning)``. Failures are non-fatal: the resource keeps
    an empty ``file_path`` and a warning message is returned for the UI. The URL
    of the downloaded result is remembered in the project's SerpAPI history so
    the resource can be refreshed with the next result.
    """
    kind = _PROMPT_TYPE_MEDIA_KIND.get(type_)
    if kind is None:
        return None, None
    notify = report or (lambda message: None)
    notify(f"Searching {kind.lower()} for \"{prompt}\"...")
    try:
        urls = serpapi_service.search_media(kind, prompt)
    except ApiError as exc:
        logger.warning("Could not resolve %s resource %s: %s", type_, resource_id, exc.message)
        return None, exc.message
    url, path, error = _download_result(kind, urls, project_id)
    if path is None:
        message = error or f"No {kind.lower()} result was found for \"{prompt}\"."
        logger.warning("Could not resolve %s resource %s: %s", type_, resource_id, message)
        return None, message
    record_serpapi_url(project_id, resource_id, url)
    row = resource_dal.update(conn, resource_id, {"file_path": path})
    return (row["file_path"] if row else path), None


def persist_generated_templates(
    conn: sqlite3.Connection,
    project_id: int,
    items: list,
    templates: list[dict],
    progress: MessageCallback | None = None,
) -> list[dict]:
    """Save each agent-selected template as a project-scoped ``tblTemplate``.

    ``items`` is the parsed JSON array; ``templates`` is the loaded catalog used
    to copy the source template's fixed fields and resource files. The agent's
    ``action`` value is stored on ``tblTemplateResource.prompt`` and its
    ``timeIni`` value (the timestamp where the resource starts appearing) on
    ``tblTemplateResource.time_ini``.

    File resources (IMAGE/VIDEO/AUDIO) keep the source ``file_path``. Prompt
    resources (PROMPT_IMAGE/PROMPT_VIDEO/PROMPT_AUDIO) are resolved through
    SerpAPI: the first best result for the prompt is downloaded into the
    project's ``assets`` folder and stored on ``file_path``.

    The agent may apply the resources of a template more than once (for example
    one IMAGE + PROMPT_IMAGE pair per person found in the video). Entries are
    matched to the source resources of the same type in order, starting over
    once they run out, so every repeated entry keeps the source ``file_path``,
    size, position, sort order and effects.

    Resource-level effects (``tblResourceEffects``) configured on the matched
    source resource are static configuration, just like its size, position and
    sort order, so they are copied to the generated resource
    (``tblResourceEffects.template_resource_id`` points at the new row) and are
    therefore applied by the final renderer.
    """
    source_by_id = {t["id"]: t for t in templates}
    now = utc_now_iso()

    # Idempotency: replace any previously generated project-scoped templates.
    # Cascading foreign keys remove their resources and effects; files downloaded
    # for a previous run are removed from the project's assets folder, while
    # uploads shared with the source templates stay on disk.
    _cleanup_generated_assets(conn, project_id)
    conn.execute("DELETE FROM tblTemplate WHERE project_id = ?", (project_id,))

    saved: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        template_id = _coerce_template_id(item.get("templateId"))
        source = source_by_id.get(template_id) if template_id is not None else None
        if source is None:
            continue

        new_id = template_dal.create(
            conn,
            {
                "project_id": project_id,
                "name": source["name"],
                "duration": source.get("duration"),
                "prompt": source.get("prompt") or "",
                "transparency": source.get("transparency", 100),
                "size_x": source.get("size_x"),
                "size_y": source.get("size_y"),
                "keep_audio": source.get("keep_audio"),
                "cut_video": source.get("cut_video"),
            },
            now,
        )

        match_resource = _resource_matcher(list(source.get("resources") or []))
        resources_saved: list[dict] = []
        for entry in item.get("resources") or []:
            if not isinstance(entry, dict):
                continue
            type_ = str(entry.get("type") or "").strip().upper()
            if type_ not in RESOURCE_TYPES:
                continue
            matched = match_resource(type_)
            action = entry.get("action")
            # Accept the documented camelCase key and, defensively, snake_case.
            raw_time_ini = entry.get("timeIni")
            if raw_time_ini is None:
                raw_time_ini = entry.get("time_ini")
            time_ini = normalize_time_ini(raw_time_ini)
            if time_ini is None:
                # Keep a timestamp already configured on the source resource.
                time_ini = matched.get("time_ini")
            if type_ in _PROMPT_RESOURCE_TYPES:
                prompt = (str(action).strip() if action is not None else "") or None
                file_path = None
            else:
                prompt = None
                file_path = matched.get("file_path")
            resource_id = resource_dal.create(
                conn,
                new_id,
                type_,
                prompt,
                file_path,
                matched.get("size_x"),
                matched.get("size_y"),
                matched.get("position_x"),
                matched.get("position_y"),
                matched.get("sort_order"),
                time_ini,
                now,
            )
            resource_effects_saved = _copy_resource_effects(
                conn, resource_id, matched.get("effects"), now
            )
            warning: str | None = None
            if type_ in _PROMPT_RESOURCE_TYPES and prompt:
                # Resolve the prompt to a downloaded media file (first best result).
                file_path, warning = _resolve_prompt_resource(
                    conn, project_id, resource_id, type_, prompt, progress
                )
            row = resource_dal.get_by_id(conn, resource_id) or {}
            resources_saved.append(
                {
                    "id": resource_id,
                    "type": type_,
                    "action": prompt,
                    "prompt": prompt,
                    "filePath": row.get("file_path", file_path),
                    "timeIni": time_ini,
                    "updatedAt": row.get("updated_at"),
                    "effects": resource_effects_saved,
                    "warning": warning,
                }
            )

        effects_saved: list[dict] = []
        for entry in item.get("effects") or []:
            if not isinstance(entry, dict):
                continue
            effect_name = str(entry.get("effectName") or "").strip().upper()
            if not effect_name:
                continue
            values = _normalize_effect_values(
                effect_name, entry.get("parameters") or []
            )
            effect_dal.insert(conn, "template", new_id, effect_name, values, now)
            effects_saved.append(
                {
                    "effectName": effect_name,
                    "parameters": [v for v in values if v is not None],
                }
            )

        saved.append(
            {
                "id": new_id,
                "templateId": template_id,
                "templateName": source["name"],
                "resources": resources_saved,
                "effects": effects_saved,
            }
        )
    return saved


# --- Review edits (refresh / remove) ------------------------------------------


def _generated_project_id(conn: sqlite3.Connection, template_id: int) -> int | None:
    """Return the project id when ``template_id`` is a generated project template."""
    template = template_dal.get_by_id(conn, template_id)
    if template is None:
        return None
    project_id = template.get("project_id")
    return int(project_id) if project_id is not None else None


def _rotation_candidates(urls: list[str], used: list[str]) -> list[str]:
    """Order ``urls`` so results not used yet are tried first."""
    fresh = [url for url in urls if url not in used]
    stale = [url for url in urls if url in used]
    return fresh + stale


def reset_prompt_history(conn: sqlite3.Connection, resource_id: int) -> None:
    """Forget the SerpAPI results already used for a generated resource.

    Called when the prompt of a resource is edited: the new prompt is a new
    search, so its best result has to be used instead of rotating past the
    results downloaded for the previous prompt. Library resources keep no
    history, so nothing is done for them.
    """
    row = resource_dal.get_by_id(conn, resource_id)
    if row is None:
        return
    project_id = _generated_project_id(conn, row["template_id"])
    if project_id is None:
        return
    clear_serpapi_history(project_id, resource_id)


def refresh_prompt_resource(conn: sqlite3.Connection, resource_id: int) -> dict:
    """Search the prompt of a generated resource again and download the next result.

    The previously downloaded file is replaced by the new result; the URL of
    every used result is kept in the project's SerpAPI history so refreshing
    rotates through the search results instead of showing the same one again.
    Files shared with the source template (uploads stored under the library
    assets folder) are never removed. Returns the updated resource row.
    """
    row = resource_dal.get_by_id(conn, resource_id)
    if row is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "Resource not found.")
    project_id = _generated_project_id(conn, row["template_id"])
    if project_id is None:
        raise ApiError(
            400,
            "RESOURCE_NOT_GENERATED",
            "Only resources of the generated project templates can be refreshed.",
        )
    kind = _PROMPT_TYPE_MEDIA_KIND.get(row["type"])
    prompt = (row.get("prompt") or "").strip()
    if kind is None or not prompt:
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            "Only prompt resources with a prompt can be refreshed.",
        )
    urls = serpapi_service.search_media(kind, prompt)
    candidates = _rotation_candidates(urls, used_serpapi_urls(project_id, resource_id))
    if not candidates:
        raise ApiError(
            502,
            "SERPAPI_NO_RESULTS",
            f"No {kind.lower()} result was found for \"{prompt}\".",
        )
    url, path, error = _download_result(kind, candidates, project_id)
    if path is None:
        raise ApiError(
            502,
            "DOWNLOAD_ERROR",
            error or f"Could not download a {kind.lower()} result for \"{prompt}\".",
        )
    record_serpapi_url(project_id, resource_id, url)
    previous = row.get("file_path")
    if previous and previous != path:
        storage_service.delete_project_asset_file(project_id, previous)
    updated = resource_dal.update(conn, resource_id, {"file_path": path})
    return updated or row


def delete_generated_resource(conn: sqlite3.Connection, resource_id: int) -> bool:
    """Remove a generated resource with its downloaded asset and SerpAPI history.

    Files shared with the source template (uploads under the library assets
    folder) are left on disk. Returns ``False`` when the resource does not
    belong to a generated project template, so the caller can fall back to the
    library resource deletion.
    """
    row = resource_dal.get_by_id(conn, resource_id)
    if row is None:
        return False
    project_id = _generated_project_id(conn, row["template_id"])
    if project_id is None:
        return False
    storage_service.delete_project_asset_file(project_id, row["file_path"])
    clear_serpapi_history(project_id, resource_id)
    return resource_dal.delete(conn, resource_id)


def delete_generated_template(conn: sqlite3.Connection, template_id: int) -> bool:
    """Remove a generated template with its downloaded assets and SerpAPI history.

    Returns ``False`` when the template is not a generated project template, so
    the caller can fall back to the library template deletion.
    """
    project_id = _generated_project_id(conn, template_id)
    if project_id is None:
        return False
    for resource in resource_dal.list_by_template(conn, template_id):
        storage_service.delete_project_asset_file(project_id, resource["file_path"])
        clear_serpapi_history(project_id, resource["id"])
    return template_dal.delete(conn, template_id)


def generate_suggestion(
    conn: sqlite3.Connection,
    project: dict,
    transcript: TranscriptRead | None,
    progress: MessageCallback | None = None,
) -> dict:
    """Invoke the saved agent, parse its JSON answer and persist the templates."""
    report = progress or (lambda message: None)
    agent = resolve_agent(conn, project)
    effort = agent.get("effort") or ""
    effort_label = f" / {effort}" if effort else ""
    report(f"Generating suggestions with {agent['name']} ({agent['model']}{effort_label})...")
    project_id = int(project["id"])
    templates = _load_selected_templates(conn, project_id)
    variables = build_prompt_variables(project, transcript, templates)
    content = llm_service.invoke_agent(agent, variables)
    if not content:
        raise ApiError(
            502,
            "EMPTY_LLM_RESPONSE",
            "The AI agent returned an empty response.",
        )
    items = parse_agent_json(content)
    saved = persist_generated_templates(conn, project_id, items, templates, progress=progress)
    record = {
        "agentId": agent.get("id"),
        "agentName": agent.get("name") or "",
        "apiVendor": agent.get("api_vendor") or "",
        "model": agent.get("model") or "",
        "effort": effort,
        "content": content,
        "templates": saved,
        "generatedAt": utc_now_iso(),
        "transcriptGeneratedAt": transcript.generated_at if transcript is not None else "",
    }
    _write_suggestion(project_id, **record)
    return record


# --- Background jobs ----------------------------------------------------------


def _progress_reporter(conn: sqlite3.Connection, job_id: int) -> ProgressCallback:
    """Build a deduplicating progress callback that writes to ``tblJob``."""
    last: tuple[int, str] | None = None

    def report(percent: int, message: str) -> None:
        nonlocal last
        percent = max(0, min(100, int(percent)))
        key = (percent, message)
        if key == last:
            return
        last = key
        job_service.set_progress(conn, job_id, percent, message)

    return report


def run_pre_edit_job(
    conn: sqlite3.Connection,
    job_id: int,
    project_id: int,
    video_path: str,
    mode: str = transcription_service.MODE_WORD,
) -> None:
    """Background job: transcribe the video, then invoke the saved AI agent."""
    reporter = _progress_reporter(conn, job_id)

    def transcribe_report(percent: int, message: str) -> None:
        reporter(int(percent * _TRANSCRIPTION_PROGRESS_SHARE / 100), message)

    transcription_service.transcribe_video(
        video_path,
        project_id,
        mode=mode,
        progress=transcribe_report,
    )

    project = project_dal.get_by_id(conn, project_id)
    if project is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "Project not found.")
    transcript = transcription_service.read_transcript(project_id)
    reporter(_SUGGESTION_PROGRESS_START, "Generating suggestions...")
    generate_suggestion(
        conn,
        project,
        transcript,
        progress=lambda message: reporter(_SUGGESTION_PROGRESS_START, message),
    )
    reporter(100, "Pre-editing analysis completed.")


def run_suggestion_job(
    conn: sqlite3.Connection,
    job_id: int,
    project_id: int,
) -> None:
    """Background job: generate the AI suggestion for an existing transcript."""
    reporter = _progress_reporter(conn, job_id)

    project = project_dal.get_by_id(conn, project_id)
    if project is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "Project not found.")
    transcript = transcription_service.read_transcript(project_id)
    if transcript is None:
        raise ApiError(
            400,
            "TRANSCRIPT_REQUIRED",
            "Run the transcription before generating AI suggestions.",
        )

    reporter(10, "Generating suggestions...")
    generate_suggestion(
        conn,
        project,
        transcript,
        progress=lambda message: reporter(50, message),
    )
    reporter(100, "Pre-editing analysis completed.")
