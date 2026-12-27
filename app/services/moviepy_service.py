"""MoviePy v2 final video renderer (Step 10 - Job Done).

The renderer composes the project's source video with everything the
pre-editing process produced for that project (``tblTemplate`` rows whose
``project_id`` is set):

* every template contributes its ``tblTemplateEffects`` (cuts, fades, zoom,
  filters, ...) applied in id order to the running video clip;
* every template resource (image, video or audio) is placed on the video at
  ``time_ini`` with the configured size / position and an opacity derived
  from the template ``transparency`` (100 = fully applied/opaque);
* the project settings drive the output canvas (``output_width`` /
  ``output_height``), frame rate (``export_fps``), codecs, bitrate and
  ``keep_audio``.

The renderer is deliberately defensive: a template, resource or effect that
cannot be applied is reported through the log callback and skipped, so one
broken row never fails an entire render.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

from app.config import BASE_DIR
from app.services import storage_service

logger = logging.getLogger("agenttube")

#: Callback receiving one log entry dict (see :func:`log_entry`).
LogCallback = Callable[[dict], None]
#: Callback receiving ``(percent 0..100, message)`` render progress.
ProgressCallback = Callable[[int, str], None]

_IMAGE_TYPES = ("IMAGE", "PROMPT_IMAGE")
_VIDEO_TYPES = ("VIDEO", "PROMPT_VIDEO")
_AUDIO_TYPES = ("AUDIO", "PROMPT_AUDIO")

#: Effects that move the clip themselves, so they run after the configured
#: position has been applied instead of before it.
_POSITION_EFFECTS = ("EFFECT_SLIDE_IN", "EFFECT_SLIDE_OUT")

#: Share of the job progress (0..100) consumed while building the composition.
_BUILD_PROGRESS_END = 45
#: Progress reached once the export finished (the last point is set by the job).
_VERIFY_PROGRESS = 98


class _SkipResource(Exception):
    """Raised when a resource cannot be added to the composition."""

    def __init__(self, message: str, level: str = "WARNING", status: str = "SKIPPED"):
        super().__init__(message)
        self.message = message
        self.level = level
        self.status = status


def log_entry(
    phase: str,
    title: str,
    detail: str = "",
    *,
    level: str = "INFO",
    status: str = "APPLIED",
    chips: list[str] | None = None,
    time: str | None = None,
    template_id: int | None = None,
    resource_id: int | None = None,
) -> dict:
    """Build a render log entry (camelCase keys, JSON serializable)."""
    return {
        "phase": phase,
        "title": title,
        "detail": detail or "",
        "level": level,
        "status": status,
        "chips": list(chips or []),
        "time": time,
        "templateId": template_id,
        "resourceId": resource_id,
    }


def format_time_label(seconds: float | None) -> str:
    """Format ``seconds`` as ``MM:SS`` (or ``HH:MM:SS`` past one hour)."""
    total = int(max(0.0, float(seconds or 0)))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _to_float(value, default: float | None = None) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_int(value, default: int | None = None) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _even(value: int) -> int:
    """Round ``value`` down to the nearest even number (required by libx264)."""
    return max(2, int(value) - (int(value) % 2))


def _parse_time_value(value) -> float | None:
    """Parse ``MM:SS`` / ``HH:MM:SS`` / seconds text into seconds."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if ":" in text:
        seconds = 0.0
        for part in text.split(":"):
            number = _to_float(part, None)
            if number is None:
                return None
            seconds = seconds * 60 + number
        return max(0.0, seconds)
    number = _to_float(text, None)
    return None if number is None else max(0.0, number)


def _fit_size(source_size: tuple[int, int], max_width: int, max_height: int) -> tuple[int, int]:
    """Scale ``source_size`` to fit inside ``max_width`` x ``max_height``."""
    width, height = source_size
    if width <= 0 or height <= 0:
        return max(2, max_width), max(2, max_height)
    ratio = min(max_width / width, max_height / height)
    return max(2, _even(int(round(width * ratio)))), max(2, _even(int(round(height * ratio))))


def _resolve_axis(value, canvas: int, size: int, axis: str) -> int:
    """Resolve a MoviePy-compatible position value into a pixel offset.

    Accepts a pixel number, ``left``/``right``/``top``/``bottom``, ``center``
    (also used for empty values) and clamps the result so the overlay stays
    inside the canvas.
    """
    limit = max(0, canvas - size)
    text = str(value).strip().lower() if value is not None else ""
    if text in ("", "center"):
        return limit // 2
    if text in ("left", "top"):
        return 0
    if text in ("right", "bottom"):
        return limit
    number = _to_float(text, None)
    if number is None:
        return limit // 2
    return int(min(max(0.0, number), float(limit)))


def _map_timeline_time(seconds: float, cuts: list[tuple[float, float]]) -> float:
    """Map a source timestamp onto the timeline after the applied cuts."""
    mapped = float(seconds)
    for start, end in cuts:
        if mapped <= start:
            break
        mapped -= min(mapped, end) - start
    return max(0.0, mapped)


def _coerce_effect_params(effect_name: str, params: list) -> list:
    """Allow ``MM:SS`` text for numeric effect parameters.

    The catalog declares numeric parameters ("Start time (s)"), but the stored
    values may come from a time input ("00:07"). Such values are converted to
    seconds so :func:`resolve_parameters` accepts them.
    """
    from app.effects.list_effects import get_effect

    effect = get_effect(effect_name) or {}
    coerced: list = []
    for index, param in enumerate(effect.get("parameters", [])):
        raw = params[index] if index < len(params) else None
        if param.get("type") == "number" and isinstance(raw, str) and ":" in raw:
            seconds = _parse_time_value(raw)
            if seconds is not None:
                raw = f"{seconds:.3f}".rstrip("0").rstrip(".")
        coerced.append(raw)
    # Keep any trailing values of the incoming list (parameters beyond the catalog).
    coerced.extend(params[len(coerced):])
    return coerced


def _resolve_media_path(raw_path: str) -> Path | None:
    """Resolve a resource ``file_path`` to an existing file.

    Rows store either an absolute path or a path relative to the repository
    root (``data/projects/{id}/assets/...``). Both forms are validated through
    :func:`storage_service.resolve_template_resource_file`, which only accepts
    files inside the template assets tree and the project assets folders.
    """
    path = storage_service.resolve_template_resource_file(raw_path)
    if path is not None:
        return path
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        return storage_service.resolve_template_resource_file(str(BASE_DIR / candidate))
    return None


def _template_opacity(template: dict) -> float:
    """Opacity for a template's resources derived from ``transparency``.

    The template form describes the value as "How strongly the template look is
    applied" (100% = fully applied), so it maps directly to the opacity. Rows
    created before that slider existed default to ``0``; a zero (or negative)
    value is therefore treated as "not configured" - fully opaque - instead of
    hiding every resource of the template.
    """
    value = _to_float(template.get("transparency"), 100.0)
    if value is None or value <= 0:
        return 1.0
    return max(0.0, min(1.0, value / 100.0))


def _resolve_keep_audio(templates: list[dict], project_keep_audio) -> tuple[bool, str]:
    """Decide whether the original audio track is kept.

    A template that explicitly disables the audio wins over anything else;
    otherwise an explicit "keep" from a template is used, and finally the
    project-level ``keep_audio`` setting (default: keep).
    """
    for template in templates:
        if _to_int(template.get("keep_audio"), None) == 0:
            return False, f"template #{template.get('id')} ({template.get('name')}) removes the original audio"
    for template in templates:
        if _to_int(template.get("keep_audio"), None) == 1:
            return True, f"template #{template.get('id')} ({template.get('name')}) keeps the original audio"
    if project_keep_audio is None:
        return True, "project default (keep)"
    return bool(_to_int(project_keep_audio, 1)), "project settings"


def _progress_logger_class():
    """Build a ``proglog.ProgressBarLogger`` subclass lazily (proglog import)."""
    import proglog

    class ExportProgressLogger(proglog.ProgressBarLogger):
        """Reports the encoding progress of ``write_videofile``."""

        def __init__(self, report: Callable[[float], None]):
            super().__init__(bars=["frame_index"], min_time_interval=0)
            self._report = report
            self._last = -1.0

        def bars_callback(self, bar, attr, value, old_value=None):
            if attr != "index":
                return
            total = (self.bars.get(bar) or {}).get("total")
            if not total:
                return
            fraction = max(0.0, min(1.0, float(value or 0) / float(total)))
            if fraction - self._last >= 0.01 or fraction >= 1.0:
                self._last = fraction
                self._report(fraction)

    return ExportProgressLogger


def _fit_clip_to_canvas(clip, canvas_w: int, canvas_h: int, duration: float, track: Callable):
    """Fit ``clip`` inside the canvas, padding with black when needed."""
    from app.effects.moviepy_effects import size_at

    if size_at(clip) is not None:
        # A clip whose size changes over time (EFFECT_RESIZE) cannot be resized
        # to the canvas without freezing its animation: composite it centred on
        # a fixed canvas instead (growth is cropped, shrinkage shows black).
        from moviepy import ColorClip, CompositeVideoClip

        background = track(ColorClip(size=(canvas_w, canvas_h), color=(0, 0, 0), duration=duration))
        padded = CompositeVideoClip(
            [background, clip.with_position(("center", "center"))],
            size=(canvas_w, canvas_h),
            use_bgclip=True,
        )
        return track(padded)
    width, height = clip.size
    if (width, height) == (canvas_w, canvas_h):
        return clip
    fit_w, fit_h = _fit_size((width, height), canvas_w, canvas_h)
    if (fit_w, fit_h) != (width, height):
        clip = track(clip.resized(new_size=(fit_w, fit_h)))
    if (fit_w, fit_h) == (canvas_w, canvas_h):
        return clip

    from moviepy import ColorClip, CompositeVideoClip

    background = track(ColorClip(size=(canvas_w, canvas_h), color=(0, 0, 0), duration=duration))
    padded = CompositeVideoClip(
        [background, clip.with_position(("center", "center"))],
        size=(canvas_w, canvas_h),
        use_bgclip=True,
    )
    return track(padded)


def _build_resource_clip(resource: dict, template: dict, timeline: dict, track: Callable) -> tuple[object, dict]:
    """Open one template resource and return ``(clip, meta)``.

    Raises :class:`_SkipResource` when the resource must be skipped (missing
    file, unknown type, ...); unexpected MoviePy errors bubble up to the
    caller, which reports them per resource.
    """
    from moviepy import AudioFileClip, ImageClip, VideoFileClip

    from app.effects.list_effects import get_effect, resolve_parameters
    from app.effects.moviepy_effects import apply_effect, scale_proportionally, size_at

    rtype = (resource.get("type") or "").strip().upper()
    if rtype in _IMAGE_TYPES:
        media = "IMAGE"
    elif rtype in _VIDEO_TYPES:
        media = "VIDEO"
    elif rtype in _AUDIO_TYPES:
        media = "AUDIO"
    else:
        raise _SkipResource(f"Unknown resource type '{rtype or '(none)'}'.")

    raw_path = (resource.get("file_path") or "").strip()
    if not raw_path:
        raise _SkipResource("The resource has no media file yet.")
    if raw_path.startswith(("http://", "https://")):
        raise _SkipResource("Remote URLs are not rendered; download the media to the project assets folder first.")
    path = _resolve_media_path(raw_path)
    if path is None:
        raise _SkipResource("The resource file was not found on disk.")

    opacity = _template_opacity(template)

    start_at = _parse_time_value(resource.get("time_ini")) or 0.0
    start = _map_timeline_time(start_at, timeline["cuts"])
    duration_available = timeline["duration"] - start
    if duration_available <= 0.05:
        raise _SkipResource(
            f"Starts at {format_time_label(start)}, after the end of the video "
            f"({format_time_label(timeline['duration'])})."
        )

    chips = [media]
    if media == "IMAGE":
        clip = track(ImageClip(str(path), transparent=True))
    elif media == "VIDEO":
        clip = track(VideoFileClip(str(path)))
    else:
        clip = track(AudioFileClip(str(path)))

    # Image clips carry no duration until one is set, but duration-dependent
    # resource effects (fade out, crossfade, slide out, freeze, time mirror)
    # need it, so assign the provisional duration up front. Video and audio
    # clips keep their natural duration and are trimmed below instead.
    if getattr(clip, "duration", None) is None:
        provisional = _to_float(template.get("duration"), None) or duration_available
        clip = track(
            clip.with_duration(
                max(0.05, min(float(provisional), max(0.05, duration_available)))
            )
        )

    # Resource-scoped effects: position-based transitions run last.
    deferred: list[tuple[str, list]] = []
    notes: list[str] = []
    for effect in resource.get("effects") or []:
        name = (effect.get("effect_name") or "").strip().upper()
        params = _coerce_effect_params(name, [effect.get(f"parameter_{index}") for index in range(1, 5)])
        if get_effect(name) is None:
            notes.append(f"unknown effect {name or '(empty)'}")
            continue
        try:
            resolve_parameters(name, params)
            if name in _POSITION_EFFECTS:
                deferred.append((name, params))
            else:
                clip = apply_effect(clip, name, params)
        except Exception as exc:  # noqa: BLE001 - one bad effect must not fail the render
            notes.append(f"{name} skipped ({exc})")
            continue
        chips.append(name)

    # Duration: the template duration limits the resource, the timeline caps it.
    natural = _to_float(getattr(clip, "duration", None), None)
    desired = _to_float(template.get("duration"), None) or natural or duration_available
    duration = max(0.05, min(float(desired), max(0.05, duration_available)))
    if natural is None:
        clip = track(clip.with_duration(duration))
    elif natural > duration + 1e-6:
        clip = track(clip.subclipped(0.0, duration))

    if media == "AUDIO":
        clip = clip.with_start(start)
        meta = {
            "kind": "AUDIO",
            "chips": chips + [format_time_label(start)],
            "detail": f"Audio from {format_time_label(start)} to {format_time_label(start + duration)}",
            "notes": notes,
            "audio": None,
        }
        return clip, meta

    # Visual media: size, opacity and position inside the canvas.
    canvas_w, canvas_h = timeline["size"]
    natural_w, natural_h = clip.size
    target_w = _to_int(resource.get("size_x"), None) or _to_int(template.get("size_x"), None)
    target_h = _to_int(resource.get("size_y"), None) or _to_int(template.get("size_y"), None)
    box_w = min(canvas_w, target_w) if target_w else min(canvas_w, natural_w)
    box_h = min(canvas_h, target_h) if target_h else min(canvas_h, natural_h)
    new_w, new_h = _fit_size((natural_w, natural_h), box_w, box_h)
    clip_size_at = size_at(clip)
    if (new_w, new_h) != (natural_w, natural_h):
        if clip_size_at is None:
            clip = track(clip.resized(new_size=(new_w, new_h)))
        else:
            # Keep the resize animation alive while fitting into the box.
            clip = track(scale_proportionally(clip, new_w / float(natural_w)))
            clip_size_at = size_at(clip)
    if opacity < 1.0:
        clip = clip.with_opacity(opacity)
    x = _resolve_axis(resource.get("position_x"), canvas_w, new_w, "x")
    y = _resolve_axis(resource.get("position_y"), canvas_h, new_h, "y")
    if clip_size_at is None:
        clip = clip.with_start(start).with_position((x, y))
    else:
        # The clip grows/shrinks over time (EFFECT_RESIZE): keep the configured
        # box centred so it scales from its centre instead of its top-left.
        anchor_x = x + new_w / 2.0
        anchor_y = y + new_h / 2.0

        def _centered_position(t, position_size_at=clip_size_at, anchor=(anchor_x, anchor_y)):
            width, height = position_size_at(t)
            return (
                int(round(anchor[0] - width / 2.0)),
                int(round(anchor[1] - height / 2.0)),
            )

        clip = clip.with_start(start).with_position(_centered_position)

    for name, params in deferred:
        try:
            clip = apply_effect(clip, name, params)
            chips.append(name)
        except Exception as exc:  # noqa: BLE001
            notes.append(f"{name} skipped ({exc})")

    meta = {
        "kind": media,
        "chips": chips + [f"{new_w}x{new_h}", f"opacity {int(round(opacity * 100))}%"],
        "detail": f"From {format_time_label(start)} to {format_time_label(start + duration)} at ({x}, {y})",
        "start": start,
        "notes": notes,
        "audio": getattr(clip, "audio", None),
    }
    return clip, meta


def render_final_video(
    source_path: str | Path,
    output_path: str | Path,
    settings: dict | None = None,
    templates: list[dict] | None = None,
    notify: LogCallback | None = None,
    progress: ProgressCallback | None = None,
) -> dict:
    """Render the final video and return a summary of the produced file.

    ``settings`` uses ``tblProject`` column names (``output_width``,
    ``output_height``, ``keep_audio``, ``export_fps``, ``export_codec``,
    ``export_audio_codec``, ``export_bitrate``). ``templates`` is the list
    produced by :func:`app.services.render_service.load_project_templates`:
    id-ordered dicts with nested ``effects`` and ``resources``.
    """
    from moviepy import CompositeAudioClip, CompositeVideoClip, VideoFileClip

    from app.effects.list_effects import get_effect, resolve_parameters
    from app.effects.moviepy_effects import apply_effect

    emit: LogCallback = notify or (lambda entry: None)
    report: ProgressCallback = progress or (lambda percent, message: None)
    settings = dict(settings or {})
    templates = list(templates or [])
    source = Path(source_path)
    output = Path(output_path)

    opened: list = []

    def track(clip):
        """Remember ``clip`` so it can be closed at the end of the render."""
        opened.append(clip)
        return clip

    try:
        report(2, "Reading the source video...")
        base = track(VideoFileClip(str(source)))
        source_w, source_h = int(base.size[0]), int(base.size[1])
        source_duration = float(base.duration or 0.0)
        if source_duration <= 0:
            raise ValueError("The source video has no duration.")
        source_fps = float(base.fps or 0.0)

        canvas_w = _even(_to_int(settings.get("output_width"), None) or source_w)
        canvas_h = _even(_to_int(settings.get("output_height"), None) or source_h)
        target_fps = _to_float(settings.get("export_fps"), None) or source_fps or 24.0
        if target_fps <= 0:
            target_fps = 24.0

        emit(
            log_entry(
                "SOURCE",
                "Source video",
                source.name,
                status="LOADED",
                chips=[
                    f"{source_w}x{source_h}",
                    f"{format_time_label(source_duration)} ({source_duration:.2f} s)",
                    f"{source_fps:g} fps",
                ],
            )
        )

        video = base
        overlays: list = []
        audio_tracks: list = []
        cuts: list[tuple[float, float]] = []
        removed = 0.0
        speed_changed = False
        resources_applied = 0
        timeline = {"duration": source_duration, "size": (canvas_w, canvas_h), "cuts": cuts}

        for template in templates:
            template_id = template.get("id")
            name = (template.get("name") or "").strip() or f"Template #{template_id}"
            effects = template.get("effects") or []
            resources = template.get("resources") or []
            timeline["duration"] = float(video.duration or source_duration)

            emit(
                log_entry(
                    "TEMPLATE",
                    f"Template #{template_id}: {name}",
                    f"{len(effects)} effect(s), {len(resources)} resource(s)",
                    status="PROCESSING",
                    chips=[f"transparency {int(round(_template_opacity(template) * 100))}%"],
                    template_id=template_id,
                )
            )

            for effect in effects:
                effect_name = (effect.get("effect_name") or "").strip().upper()
                params = _coerce_effect_params(
                    effect_name, [effect.get(f"parameter_{index}") for index in range(1, 5)]
                )
                if get_effect(effect_name) is None:
                    emit(
                        log_entry(
                            "EFFECT",
                            f"Effect {effect_name or '(empty)'}",
                            "Unknown effect name - skipped.",
                            level="WARNING",
                            status="SKIPPED",
                            template_id=template_id,
                        )
                    )
                    continue

                before = float(video.duration or source_duration)
                try:
                    values = resolve_parameters(effect_name, params)
                    new_video = apply_effect(video, effect_name, params)
                except Exception as exc:  # noqa: BLE001 - one bad effect must not fail the render
                    logger.warning("Effect %s failed: %s", effect_name, exc)
                    emit(
                        log_entry(
                            "EFFECT",
                            f"Effect {effect_name}",
                            f"Could not be applied: {exc}",
                            level="WARNING",
                            status="SKIPPED",
                            template_id=template_id,
                        )
                    )
                    continue

                video = track(new_video)
                after = float(video.duration or before)

                if effect_name == "EFFECT_CUT_VIDEO":
                    cut_start = _to_float(values[0], 0.0) or 0.0
                    cut_end = min(_to_float(values[1], cut_start) or cut_start, before)
                    if cut_end > cut_start:
                        cuts.append((cut_start + removed, cut_end + removed))
                        removed += cut_end - cut_start
                    detail = (
                        f"Removed {format_time_label(cut_start)}-{format_time_label(cut_end)} "
                        f"({before:.2f} s -> {after:.2f} s)"
                    )
                elif effect_name in ("EFFECT_ACCELERATE", "EFFECT_DECELERATE"):
                    speed_changed = True
                    detail = f"Duration {before:.2f} s -> {after:.2f} s"
                else:
                    detail = (
                        f"Duration {before:.2f} s -> {after:.2f} s"
                        if abs(after - before) > 0.01
                        else "Applied to the video"
                    )

                emit(
                    log_entry(
                        "EFFECT",
                        f"Effect {effect_name}",
                        detail,
                        chips=[effect_name] + [str(value) for value in values],
                        template_id=template_id,
                    )
                )

            for resource in resources:
                resource_id = resource.get("id")
                title = f"Resource #{resource_id} ({(resource.get('type') or '').strip() or '?'})"
                try:
                    clip, meta = _build_resource_clip(resource, template, timeline, track)
                except _SkipResource as skip:
                    emit(
                        log_entry(
                            "RESOURCE",
                            title,
                            skip.message,
                            level=skip.level,
                            status=skip.status,
                            template_id=template_id,
                            resource_id=resource_id,
                        )
                    )
                    continue
                except Exception as exc:  # noqa: BLE001 - one broken resource must not fail the render
                    logger.exception("Resource %s of template %s failed", resource_id, template_id)
                    emit(
                        log_entry(
                            "RESOURCE",
                            title,
                            f"Could not be added: {exc}",
                            level="ERROR",
                            status="FAILED",
                            template_id=template_id,
                            resource_id=resource_id,
                        )
                    )
                    continue

                if meta["kind"] == "AUDIO":
                    audio_tracks.append(clip)
                else:
                    overlays.append(clip)
                    overlay_audio = meta.get("audio")
                    if overlay_audio is not None:
                        audio_tracks.append(track(overlay_audio).with_start(meta.get("start") or 0.0))

                resources_applied += 1
                detail = meta["detail"]
                if meta.get("notes"):
                    detail = f"{detail} - {'; '.join(meta['notes'])}"
                emit(
                    log_entry(
                        "RESOURCE",
                        title,
                        detail,
                        chips=meta["chips"],
                        template_id=template_id,
                        resource_id=resource_id,
                    )
                )


        # --- Canvas, frame rate and reserved audio --------------------------
        duration = float(video.duration or 0.0)
        if duration <= 0:
            raise ValueError("The composition has no duration.")

        if source_fps and target_fps and abs(target_fps - source_fps) > 0.01:
            video = track(video.with_fps(target_fps))
            emit(
                log_entry(
                    "EXPORT",
                    "Frame rate",
                    f"{source_fps:g} fps -> {target_fps:g} fps",
                    chips=[f"{target_fps:g} fps"],
                )
            )

        # The base audio (with cuts/fades already applied) must survive both the
        # canvas padding and the overlay composition: CompositeVideoClip only
        # gathers the audio of its overlay clips.
        base_audio = getattr(video, "audio", None)
        before_size = (int(video.size[0]), int(video.size[1]))
        video = _fit_clip_to_canvas(video, canvas_w, canvas_h, duration, track)
        if before_size != (canvas_w, canvas_h):
            emit(
                log_entry(
                    "EXPORT",
                    "Output canvas",
                    f"{before_size[0]}x{before_size[1]} -> {canvas_w}x{canvas_h}",
                    chips=[f"{canvas_w}x{canvas_h}"],
                )
            )
        if base_audio is not None and getattr(video, "audio", None) is not base_audio:
            video = video.with_audio(base_audio)

        keep_original, keep_reason = _resolve_keep_audio(templates, settings.get("keep_audio"))
        mixed_tracks: list = []
        if keep_original:
            if base_audio is not None:
                mixed_tracks.append(base_audio)
                emit(log_entry("AUDIO", "Original audio", keep_reason, chips=["keep_audio=1"]))
            else:
                emit(
                    log_entry(
                        "AUDIO",
                        "Original audio",
                        "The source video has no audio track.",
                        level="WARNING",
                        status="SKIPPED",
                    )
                )
        else:
            emit(log_entry("AUDIO", "Original audio", keep_reason, chips=["keep_audio=0"], status="SKIPPED"))

        # --- Overlays + audio mix -------------------------------------------
        report(_BUILD_PROGRESS_END, "Compositing the final video...")
        if overlays:
            composite = CompositeVideoClip(
                [video] + overlays, size=(canvas_w, canvas_h), use_bgclip=True
            ).with_duration(duration)
            if base_audio is not None:
                composite = composite.with_audio(base_audio)
            video = track(composite)
            emit(
                log_entry(
                    "COMPOSITE",
                    "Overlays",
                    f"{len(overlays)} resource(s) composited on top of the video",
                    chips=[f"{len(overlays)} overlay(s)"],
                )
            )

        mixed_tracks.extend(audio_tracks)
        has_audio = bool(mixed_tracks)
        if has_audio:
            if len(mixed_tracks) > 1:
                mixed = track(CompositeAudioClip(mixed_tracks).with_duration(duration))
                emit(
                    log_entry(
                        "AUDIO",
                        "Audio mix",
                        f"{len(mixed_tracks)} audio layer(s) mixed with CompositeAudioClip",
                        chips=[f"{len(mixed_tracks)} layers"],
                    )
                )
            else:
                mixed = mixed_tracks[0]
            video = video.with_audio(mixed)
        else:
            video = video.without_audio()
            emit(
                log_entry(
                    "AUDIO",
                    "Audio mix",
                    "The final video has no audio track.",
                    level="WARNING",
                    status="SKIPPED",
                )
            )

        # --- Export ----------------------------------------------------------
        codec = str(settings.get("export_codec") or "").strip() or "libx264"
        audio_codec = str(settings.get("export_audio_codec") or "").strip() or "aac"
        bitrate = str(settings.get("export_bitrate") or "").strip() or None

        output.parent.mkdir(parents=True, exist_ok=True)
        report(_BUILD_PROGRESS_END, "Encoding the final video...")
        emit(
            log_entry(
                "EXPORT",
                "Encoding",
                f"{codec} / {audio_codec if has_audio else 'no audio'} at {target_fps:g} fps",
                status="PROCESSING",
                chips=[codec, f"{target_fps:g} fps"] + ([bitrate] if bitrate else []),
            )
        )

        def _on_encode(fraction: float) -> None:
            percent = int(_BUILD_PROGRESS_END + fraction * (_VERIFY_PROGRESS - _BUILD_PROGRESS_END))
            report(min(_VERIFY_PROGRESS, percent), "Encoding the final video...")

        logger_class = _progress_logger_class()
        video.write_videofile(
            str(output),
            fps=float(target_fps),
            codec=codec,
            bitrate=bitrate,
            audio=has_audio,
            audio_codec=audio_codec if has_audio else None,
            audio_fps=44100,
            logger=logger_class(_on_encode),
            temp_audiofile_path=str(output.parent),
        )


        # --- Verify ----------------------------------------------------------
        report(_VERIFY_PROGRESS, "Verifying the final video...")
        size = int(storage_service.get_file_info(output).get("size") or 0)
        if size <= 0:
            raise RuntimeError("The encoder did not produce an output file.")
        if speed_changed:
            emit(
                log_entry(
                    "EXPORT",
                    "Note",
                    "A speed-changing effect was applied: overlay timestamps follow the last cut mapping.",
                    level="WARNING",
                    status="INFO",
                )
            )

        summary = {
            "outputPath": str(output),
            "fileName": output.name,
            "size": size,
            "duration": round(duration, 3),
            "width": canvas_w,
            "height": canvas_h,
            "fps": round(float(target_fps), 3),
            "hasAudio": has_audio,
            "templates": len(templates),
            "overlays": len(overlays),
            "resourcesApplied": resources_applied,
        }
        emit(
            log_entry(
                "EXPORT",
                "Final video ready",
                f"{output.name} - {size} bytes ({size / (1024 * 1024):.1f} MB)",
                chips=[
                    f"{canvas_w}x{canvas_h}",
                    format_time_label(duration),
                    f"{size / (1024 * 1024):.1f} MB",
                ],
            )
        )
        return summary
    finally:
        # Close every clip, most recent first (derived clips share readers).
        seen: set[int] = set()
        for clip in reversed(opened):
            marker = id(clip)
            if marker in seen:
                continue
            seen.add(marker)
            try:
                clip.close()
            except Exception:  # noqa: BLE001 - closing must never mask a render error
                pass

