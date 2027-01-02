"""MoviePy v2 effect engine.

Maps catalog effect names (see :mod:`app.effects.list_effects`) to MoviePy
operations. Every function returns a NEW clip (MoviePy ``with_*`` semantics) and
never mutates the input clip.
"""
from __future__ import annotations

import numpy as np

import moviepy.audio.fx as afx
import moviepy.video.fx as vfx
from moviepy import Effect

from app.effects.list_effects import resolve_parameters

_AUDIO_EFFECTS = {
    "EFFECT_VOLUME",
    "EFFECT_AUDIO_FADE_IN",
    "EFFECT_AUDIO_FADE_OUT",
    "EFFECT_AUDIO_LOOP",
    "EFFECT_AUDIO_NORMALIZE",
}


def _to_float(value, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_int(value, default: int) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _parse_color(value, default=(0, 0, 0)) -> list:
    """Parse a ``#RRGGBB`` (or ``#RGB``) string into an ``[r, g, b]`` list."""
    if not value:
        return list(default)
    text = str(value).strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) == 6:
        try:
            return [int(text[i : i + 2], 16) for i in (0, 2, 4)]
        except ValueError:
            return list(default)
    return list(default)


def _zoom_frame(frame, scale: float):
    """Resize ``frame`` by ``scale`` and center-crop (or pad) to its original size."""
    from PIL import Image

    h, w = frame.shape[:2]
    new_w = max(1, int(round(w * scale)))
    new_h = max(1, int(round(h * scale)))
    resized = np.asarray(Image.fromarray(frame.astype("uint8")).resize((new_w, new_h), Image.BILINEAR))

    out = np.zeros_like(frame)
    sx0 = (new_w - w) // 2 if new_w >= w else 0
    sy0 = (new_h - h) // 2 if new_h >= h else 0
    dx0 = 0 if new_w >= w else (w - new_w) // 2
    dy0 = 0 if new_h >= h else (h - new_h) // 2
    copy_w = min(new_w, w)
    copy_h = min(new_h, h)
    out[dy0 : dy0 + copy_h, dx0 : dx0 + copy_w] = resized[sy0 : sy0 + copy_h, sx0 : sx0 + copy_w]
    return out


def _translate_frame(frame, dx: float, dy: float):
    """Shift frame content by ``(dx, dy)`` pixels, filling exposed area with black."""
    h, w = frame.shape[:2]
    dx = int(round(dx))
    dy = int(round(dy))
    out = np.zeros_like(frame)

    sx0 = max(0, -dx)
    sx1 = min(w, w - dx)
    sy0 = max(0, -dy)
    sy1 = min(h, h - dy)
    dst_x0 = sx0 + dx
    dst_y0 = sy0 + dy
    out[dst_y0:sy1 + dy, dst_x0:sx1 + dx] = frame[sy0:sy1, sx0:sx1]
    return out


class _ZoomEffect(Effect):
    """Animates the clip scale from ``start_scale`` to ``end_scale`` over ``duration``."""

    def __init__(self, start_scale: float, end_scale: float, duration: float):
        self.start_scale = start_scale
        self.end_scale = end_scale
        self.duration = duration

    def apply(self, clip):
        start_scale = self.start_scale
        end_scale = self.end_scale
        duration = self.duration

        def scale_at(t):
            if duration and duration > 0:
                progress = min(1.0, max(0.0, t / duration))
            else:
                progress = 1.0
            return start_scale + (end_scale - start_scale) * progress

        def filter(get_frame, t):
            return _zoom_frame(get_frame(t), scale_at(t))

        return clip.transform(filter, keep_duration=True)


class _ScrollEffect(Effect):
    """Pans the frame content from ``(start_x, start_y)`` to ``(end_x, end_y)`` pixels."""

    def __init__(self, start_x: float, end_x: float, start_y: float, end_y: float):
        self.start_x = start_x
        self.end_x = end_x
        self.start_y = start_y
        self.end_y = end_y

    def apply(self, clip):
        start_x, end_x = self.start_x, self.end_x
        start_y, end_y = self.start_y, self.end_y

        def filter(get_frame, t):
            frame = get_frame(t)
            duration = getattr(clip, "duration", None)
            if duration and duration > 0:
                progress = t / duration
            else:
                progress = 1.0
            dx = start_x + (end_x - start_x) * progress
            dy = start_y + (end_y - start_y) * progress
            return _translate_frame(frame, dx, dy)

        return clip.transform(filter, keep_duration=True)


class _ScaleEffect(Effect):
    """Scales the clip itself from ``start_scale`` to ``end_scale`` over time.

    Unlike :class:`_ZoomEffect` (which rescales the content and crops/pads it
    back into a fixed frame), the clip's own dimensions change: frames and mask
    are resized by ``start_scale`` at ``t=0`` and grow/shrink linearly to
    ``end_scale`` over ``duration`` seconds. A ``duration`` of ``0`` spans the
    whole clip, so a 6 s resource animates across those 6 s. The size stays at
    ``end_scale`` once ``duration`` has elapsed.
    """

    def __init__(self, start_scale: float, end_scale: float, duration: float = 0.0):
        self.start_scale = start_scale
        self.end_scale = end_scale
        self.duration = duration

    def apply(self, clip):
        base_w, base_h = clip.size
        total = (
            self.duration
            if self.duration and self.duration > 0
            else getattr(clip, "duration", None)
        )
        start_scale = max(0.01, float(self.start_scale))
        end_scale = max(0.01, float(self.end_scale))

        def scale_at(t):
            if total and total > 0:
                progress = min(1.0, max(0.0, t / total))
            else:
                progress = 1.0
            return start_scale + (end_scale - start_scale) * progress

        def size_at(t):
            scale = scale_at(t)
            return max(1, int(base_w * scale)), max(1, int(base_h * scale))

        # MoviePy's callable Resize shrinks/grows frames + mask per frame and
        # truncates the scaled size, which is mirrored by ``size_at``.
        new_clip = clip.with_effects([vfx.Resize(scale_at)])
        # Expose the time-varying size so the renderer can keep the clip
        # anchored while it grows or shrinks (see ``size_at``).
        new_clip.size_at = size_at
        new_clip.has_constant_size = False
        return new_clip


def size_at(clip):
    """Return the ``t -> (width, height)`` size function of a time-varying clip.

    Effects that change the clip dimensions over time (``EFFECT_RESIZE``) attach
    a ``size_at`` attribute to the returned clip. ``None`` means the clip has a
    constant size.
    """
    return getattr(clip, "size_at", None)


def scale_proportionally(clip, ratio: float):
    """Scale every frame (and mask) by ``ratio`` relative to its own size.

    ``vfx.Resize`` computes its target from the clip size at ``t=0``, which
    would freeze a time-varying clip at a constant size. This keeps growing and
    shrinking clips animating while fitting them into a box.
    """
    from PIL import Image

    ratio = float(ratio)
    if abs(ratio - 1.0) < 1e-6:
        return clip

    previous_size_at = size_at(clip)

    def resize_array(frame, is_mask: bool):
        height, width = frame.shape[:2]
        new_size = (max(1, int(width * ratio)), max(1, int(height * ratio)))
        if is_mask:
            resized = Image.fromarray((frame * 255).astype("uint8")).resize(new_size, Image.LANCZOS)
            return np.asarray(resized) / 255.0
        resized = Image.fromarray(frame.astype("uint8")).resize(new_size, Image.LANCZOS)
        return np.asarray(resized)

    new_clip = clip.transform(
        lambda get_frame, t: resize_array(get_frame(t), False), keep_duration=True
    )
    mask = getattr(clip, "mask", None)
    if mask is not None:
        new_clip.mask = mask.transform(
            lambda get_frame, t: resize_array(get_frame(t), True), keep_duration=True
        )
    if previous_size_at is not None:
        new_clip.size_at = lambda t: tuple(
            max(1, int(value * ratio)) for value in previous_size_at(t)
        )
        new_clip.has_constant_size = False
    return new_clip


def _apply_black_white(clip, intensity: float):
    """Apply black & white, blending with the original for intensity < 100."""
    def blend(frame):
        gray = np.dstack(3 * [frame.mean(axis=2)]).astype("uint8")
        if intensity >= 100:
            return gray
        factor = intensity / 100.0
        return (factor * gray + (1.0 - factor) * frame).astype("uint8")

    return clip.image_transform(blend)


def _apply_cut_video(clip, time_ini: float, time_end: float):
    """Remove the section between ``time_ini`` and ``time_end`` seconds from ``clip``.

    Returns the full clip with that section cut out, using MoviePy v2
    ``with_section_cut_out`` (the former ``cutout``): the content before
    ``time_ini`` and after ``time_end`` is kept and joined, so the resulting
    duration is ``duration - (time_end - time_ini)``. The attached audio and
    mask are cut as well. ``time_end`` is clamped to the clip duration; a cut
    that leaves nothing of the clip is rejected with a ``ValueError``.
    """
    if time_end <= time_ini:
        raise ValueError("Parameter 'timeEnd' must be greater than 'timeIni'.")

    duration = getattr(clip, "duration", None)
    if duration is not None:
        requested_end = time_end
        time_end = min(time_end, duration)
        if time_ini >= time_end or duration - (time_end - time_ini) <= 0:
            raise ValueError(
                "Cutting between 'timeIni' (%.2f s) and 'timeEnd' (%.2f s) leaves nothing of the clip (%.2f s)."
                % (time_ini, requested_end, duration)
            )

    return clip.with_section_cut_out(time_ini, time_end)


def apply_effect(clip, effect_name: str, params: list[str]):
    """Apply a single catalog effect to ``clip`` and return a new clip.

    ``params`` are the 0-4 text parameter values in catalog order. Missing or
    empty values fall back to catalog defaults.
    """
    name = (effect_name or "").strip().upper()
    values = resolve_parameters(name, list(params or []))

    # Audio effects route to the clip's audio (works on video and audio clips).
    if name == "EFFECT_VOLUME":
        return clip.with_effects([afx.MultiplyVolume(_to_float(values[0], 100) / 100.0)])
    if name == "EFFECT_AUDIO_FADE_IN":
        return clip.with_effects([afx.AudioFadeIn(_to_float(values[0], 1))])
    if name == "EFFECT_AUDIO_FADE_OUT":
        return clip.with_effects([afx.AudioFadeOut(_to_float(values[0], 3))])
    if name == "EFFECT_AUDIO_LOOP":
        return clip.with_effects([afx.AudioLoop(n_loops=_to_int(values[0], 2))])
    if name == "EFFECT_AUDIO_NORMALIZE":
        return clip.with_effects([afx.AudioNormalize()])

    # Video effects require a video clip.
    if name == "EFFECT_ZOOM":
        return clip.with_effects([
            _ZoomEffect(_to_float(values[0], 1.0), _to_float(values[1], 1.2), _to_float(values[2], 6))
        ])
    if name == "EFFECT_RESIZE":
        return clip.with_effects([
            _ScaleEffect(_to_float(values[0], 1.0), _to_float(values[1], 1.2), _to_float(values[2], 0))
        ])
    if name == "EFFECT_SCROLL":
        return clip.with_effects([
            _ScrollEffect(_to_float(values[0], 0), _to_float(values[1], 500), _to_float(values[2], 0), _to_float(values[3], 0))
        ])
    if name == "EFFECT_BLACK_WHITE":
        return _apply_black_white(clip, _to_float(values[0], 100))
    if name == "EFFECT_LUMINOSITY_CONTRAST":
        return clip.with_effects([vfx.LumContrast(lum=_to_float(values[0], 0), contrast=_to_float(values[1], 20))])
    if name == "EFFECT_FADE_IN":
        return clip.with_effects([vfx.FadeIn(_to_float(values[0], 2), initial_color=_parse_color(values[1]))])
    if name == "EFFECT_FADE_OUT":
        return clip.with_effects([vfx.FadeOut(_to_float(values[0], 2), final_color=_parse_color(values[1]))])
    if name == "EFFECT_CROSSFADE_IN":
        return clip.with_effects([vfx.CrossFadeIn(_to_float(values[0], 1.5))])
    if name == "EFFECT_CROSSFADE_OUT":
        return clip.with_effects([vfx.CrossFadeOut(_to_float(values[0], 1.5))])
    if name == "EFFECT_SLIDE_IN":
        return clip.with_effects([vfx.SlideIn(_to_float(values[0], 1), values[1] if len(values) > 1 else "left")])
    if name == "EFFECT_SLIDE_OUT":
        return clip.with_effects([vfx.SlideOut(_to_float(values[0], 1), values[1] if len(values) > 1 else "right")])
    if name == "EFFECT_BLINK":
        return clip.with_effects([vfx.Blink(_to_float(values[0], 0.5), _to_float(values[1], 0.5))])
    if name == "EFFECT_ACCELERATE":
        return clip.with_speed_scaled(_to_float(values[0], 2.0))
    if name == "EFFECT_DECELERATE":
        return clip.with_speed_scaled(_to_float(values[0], 0.5))
    if name == "EFFECT_MIRROR_X":
        return clip.with_effects([vfx.MirrorX()])
    if name == "EFFECT_MIRROR_Y":
        return clip.with_effects([vfx.MirrorY()])
    if name == "EFFECT_MARGIN":
        return clip.with_effects([vfx.Margin(margin_size=_to_int(values[0], 10))])
    if name == "EFFECT_FREEZE":
        # A freeze duration is required by MoviePy; default to 1 second.
        return clip.with_effects([vfx.Freeze(t=_to_float(values[0], 0), freeze_duration=1.0)])
    if name == "EFFECT_TIME_MIRROR":
        return clip.with_effects([vfx.TimeMirror()])
    if name == "EFFECT_CUT_VIDEO":
        return _apply_cut_video(clip, _to_float(values[0], 0), _to_float(values[1], 5))
    if name == "EFFECT_GAMMA":
        return clip.with_effects([vfx.GammaCorrection(_to_float(values[0], 1.0))])
    if name == "EFFECT_INVERT_COLORS":
        return clip.with_effects([vfx.InvertColors()])
    if name == "EFFECT_MULTIPLY_COLOR":
        return clip.with_effects([vfx.MultiplyColor(_to_float(values[0], 1.0))])
    if name == "EFFECT_PAINTING":
        return clip.with_effects([vfx.Painting()])
    if name == "EFFECT_MASK_COLOR":
        color = _parse_color(values[0]) if values else (0, 0, 0)
        threshold = _to_float(values[1], 0) if len(values) > 1 else 0
        return clip.with_effects([vfx.MaskColor(color=tuple(color), threshold=threshold)])

    raise ValueError(f"Unknown effect: {name}")

