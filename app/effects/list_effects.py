"""Effect catalog definition.

Effects are exposed via ``GET /api/effects`` and stored in ``tblTemplateEffects``
and ``tblResourceEffects`` using their uppercase ``effect_name`` and up to four
text parameters (``parameter_1`` .. ``parameter_4``).

The catalog is the single source of truth for which effects exist, their
parameter definitions, and how parameters are validated. The actual MoviePy
mapping lives in :mod:`app.effects.moviepy_effects`.
"""
from __future__ import annotations

from typing import Optional


def _num(
    key: str,
    label: str,
    default: str,
    minimum: Optional[float] = None,
    maximum: Optional[float] = None,
    greater_than: Optional[str] = None,
) -> dict:
    param: dict = {"key": key, "label": label, "type": "number", "default": default}
    if minimum is not None:
        param["min"] = minimum
    if maximum is not None:
        param["max"] = maximum
    if greater_than is not None:
        param["gt"] = greater_than
    return param


def _text(key: str, label: str, default: str) -> dict:
    return {"key": key, "label": label, "type": "text", "default": default}


def _select(key: str, label: str, default: str, options: list[str]) -> dict:
    return {"key": key, "label": label, "type": "select", "default": default, "options": options}


_SIDES = ["left", "right", "top", "bottom"]


EFFECTS: list[dict] = [
    {
        "name": "EFFECT_ZOOM",
        "label": "Zoom",
        "description": "Animates the clip scale from a start zoom to an end zoom over time.",
        "category": "visual",
        "target": "video",
        "parameters": [
            _num("start_scale", "Start scale", "1.0", minimum=0.01),
            _num("end_scale", "End scale", "1.2", minimum=0.01),
            _num("duration", "Duration (s)", "6", minimum=0),
        ],
    },
    {
        "name": "EFFECT_RESIZE",
        "label": "Resize",
        "description": "Scales the clip itself (its size, around its centre) from a start scale to an end scale over time: 1.0 is the original size, 1.2 is 20% bigger, 0.8 is 20% smaller. A duration of 0 spans the whole clip (a 6 s resource animates across those 6 s). Unlike Zoom, the image is never cropped or padded inside its frame - the clip really becomes bigger or smaller.",
        "category": "visual",
        "target": "video",
        "parameters": [
            _num("start_scale", "Start scale", "1.0", minimum=0.01),
            _num("end_scale", "End scale", "1.2", minimum=0.01),
            _num("duration", "Duration (s, 0 = whole clip)", "0", minimum=0),
        ],
    },
    {
        "name": "EFFECT_SCROLL",
        "label": "Scroll",
        "description": "Pans the visible area from a start position to an end position (pixels).",
        "category": "visual",
        "target": "video",
        "parameters": [
            _num("start_x", "Start X (px)", "0"),
            _num("end_x", "End X (px)", "500"),
            _num("start_y", "Start Y (px)", "0"),
            _num("end_y", "End Y (px)", "0"),
        ],
    },
    {
        "name": "EFFECT_BLACK_WHITE",
        "label": "Black & White",
        "description": "Desaturates the clip. Intensity below 100 blends the original frame with the black & white frame.",
        "category": "visual",
        "target": "video",
        "parameters": [
            _num("intensity", "Intensity", "100", minimum=0, maximum=100),
        ],
    },
    {
        "name": "EFFECT_LUMINOSITY_CONTRAST",
        "label": "Luminosity & Contrast",
        "description": "Adjusts luminosity and contrast of the clip.",
        "category": "visual",
        "target": "video",
        "parameters": [
            _num("luminosity", "Luminosity", "0"),
            _num("contrast", "Contrast", "20"),
        ],
    },
    {
        "name": "EFFECT_FADE_IN",
        "label": "Fade In",
        "description": "Fades the clip in from a color over a duration.",
        "category": "transition",
        "target": "video",
        "parameters": [
            _num("duration", "Duration (s)", "2", minimum=0),
            _text("color", "Color", "#000000"),
        ],
    },
    {
        "name": "EFFECT_FADE_OUT",
        "label": "Fade Out",
        "description": "Fades the clip out to a color over a duration.",
        "category": "transition",
        "target": "video",
        "parameters": [
            _num("duration", "Duration (s)", "2", minimum=0),
            _text("color", "Color", "#000000"),
        ],
    },
    {
        "name": "EFFECT_CROSSFADE_IN",
        "label": "Cross Fade In",
        "description": "Cross-fades the clip in over a duration.",
        "category": "transition",
        "target": "video",
        "parameters": [
            _num("duration", "Duration (s)", "1.5", minimum=0),
        ],
    },
    {
        "name": "EFFECT_CROSSFADE_OUT",
        "label": "Cross Fade Out",
        "description": "Cross-fades the clip out over a duration.",
        "category": "transition",
        "target": "video",
        "parameters": [
            _num("duration", "Duration (s)", "1.5", minimum=0),
        ],
    },
    {
        "name": "EFFECT_SLIDE_IN",
        "label": "Slide In",
        "description": "Slides the clip in from a screen edge.",
        "category": "transition",
        "target": "video",
        "parameters": [
            _num("duration", "Duration (s)", "1", minimum=0),
            _select("side", "Side", "left", _SIDES),
        ],
    },
    {
        "name": "EFFECT_SLIDE_OUT",
        "label": "Slide Out",
        "description": "Slides the clip out toward a screen edge.",
        "category": "transition",
        "target": "video",
        "parameters": [
            _num("duration", "Duration (s)", "1", minimum=0),
            _select("side", "Side", "right", _SIDES),
        ],
    },
    {
        "name": "EFFECT_BLINK",
        "label": "Blink",
        "description": "Blinks the clip between its on and off durations.",
        "category": "time",
        "target": "video",
        "parameters": [
            _num("on_duration", "On duration (s)", "0.5", minimum=0),
            _num("off_duration", "Off duration (s)", "0.5", minimum=0),
        ],
    },
    {
        "name": "EFFECT_ACCELERATE",
        "label": "Accelerate",
        "description": "Speeds the clip up by a factor greater than 1.",
        "category": "time",
        "target": "video",
        "parameters": [
            _num("factor", "Factor", "2.0", minimum=1.0),
        ],
    },
    {
        "name": "EFFECT_DECELERATE",
        "label": "Decelerate",
        "description": "Slows the clip down by a factor between 0 and 1.",
        "category": "time",
        "target": "video",
        "parameters": [
            _num("factor", "Factor", "0.5", minimum=0.01, maximum=1.0),
        ],
    },
    {
        "name": "EFFECT_VOLUME",
        "label": "Volume",
        "description": "Adjusts the clip volume as a percentage (100 keeps the original volume).",
        "category": "audio",
        "target": "audio",
        "parameters": [
            _num("percent", "Percent", "100", minimum=0, maximum=100),
        ],
    },
    {
        "name": "EFFECT_AUDIO_FADE_IN",
        "label": "Audio Fade In",
        "description": "Fades the audio in over a duration.",
        "category": "audio",
        "target": "audio",
        "parameters": [
            _num("duration", "Duration (s)", "1", minimum=0),
        ],
    },
    {
        "name": "EFFECT_AUDIO_FADE_OUT",
        "label": "Audio Fade Out",
        "description": "Fades the audio out over a duration.",
        "category": "audio",
        "target": "audio",
        "parameters": [
            _num("duration", "Duration (s)", "3", minimum=0),
        ],
    },
    {
        "name": "EFFECT_MIRROR_X",
        "label": "Mirror X",
        "description": "Mirrors the clip horizontally.",
        "category": "visual",
        "target": "video",
        "parameters": [],
    },
    {
        "name": "EFFECT_MIRROR_Y",
        "label": "Mirror Y",
        "description": "Mirrors the clip vertically.",
        "category": "visual",
        "target": "video",
        "parameters": [],
    },
    {
        "name": "EFFECT_MARGIN",
        "label": "Margin",
        "description": "Adds a black margin of the given size around the frame.",
        "category": "visual",
        "target": "video",
        "parameters": [
            _num("size", "Size (px)", "10", minimum=0),
        ],
    },
    {
        "name": "EFFECT_FREEZE",
        "label": "Freeze",
        "description": "Freezes the clip at the given time.",
        "category": "time",
        "target": "video",
        "parameters": [
            _num("time", "Time (s)", "0", minimum=0),
        ],
    },
    {
        "name": "EFFECT_TIME_MIRROR",
        "label": "Time Mirror",
        "description": "Reverses the clip in time.",
        "category": "time",
        "target": "video",
        "parameters": [],
    },
    {
        "name": "EFFECT_CUT_VIDEO",
        "label": "Cut Video",
        "description": "Cuts out the section between the start time (timeIni) and the end time (timeEnd) and returns the rest of the clip.",
        "category": "time",
        "target": "video",
        "parameters": [
            _num("timeIni", "Start time (s)", "0", minimum=0),
            _num("timeEnd", "End time (s)", "5", minimum=0, greater_than="timeIni"),
        ],
    },
    {
        "name": "EFFECT_GAMMA",
        "label": "Gamma Correction",
        "description": "Applies gamma correction to the clip.",
        "category": "visual",
        "target": "video",
        "parameters": [
            _num("gamma", "Gamma", "1.0", minimum=0.01),
        ],
    },
    {
        "name": "EFFECT_INVERT_COLORS",
        "label": "Invert Colors",
        "description": "Inverts the clip colors.",
        "category": "visual",
        "target": "video",
        "parameters": [],
    },
    {
        "name": "EFFECT_MULTIPLY_COLOR",
        "label": "Multiply Color",
        "description": "Multiplies the clip colors by a factor.",
        "category": "visual",
        "target": "video",
        "parameters": [
            _num("factor", "Factor", "1.0", minimum=0),
        ],
    },
    {
        "name": "EFFECT_PAINTING",
        "label": "Painting",
        "description": "Applies a painting-like filter to the clip.",
        "category": "visual",
        "target": "video",
        "parameters": [],
    },
    {
        "name": "EFFECT_AUDIO_LOOP",
        "label": "Audio Loop",
        "description": "Loops the audio a number of times.",
        "category": "audio",
        "target": "audio",
        "parameters": [
            _num("loops", "Loops", "2", minimum=1),
        ],
    },
    {
        "name": "EFFECT_AUDIO_NORMALIZE",
        "label": "Audio Normalize",
        "description": "Normalizes the clip audio volume to 0 dB.",
        "category": "audio",
        "target": "audio",
        "parameters": [],
    },
    {
        "name": "EFFECT_MASK_COLOR",
        "label": "Mask Color",
        "description": "Creates a transparency mask for the given color.",
        "category": "visual",
        "target": "video",
        "parameters": [
            _text("color", "Color", "#000000"),
            _num("threshold", "Threshold", "0", minimum=0),
        ],
    },
]
EFFECT_BY_NAME: dict[str, dict] = {effect["name"]: effect for effect in EFFECTS}


def get_effect(effect_name: str) -> Optional[dict]:
    """Return the catalog definition for ``effect_name`` (case-insensitive)."""
    return EFFECT_BY_NAME.get((effect_name or "").strip().upper())


def resolve_parameters(effect_name: str, values: list[str]) -> list[str]:
    """Validate ``values`` against the catalog and return normalized strings.

    Missing/empty values are replaced with the parameter default. Raises
    ``ValueError`` when the effect is unknown or a value is invalid.
    """
    effect = get_effect(effect_name)
    if effect is None:
        raise ValueError(f"Unknown effect: {effect_name}")

    result: list[str] = []
    for index, param in enumerate(effect.get("parameters", [])):
        raw = values[index] if index < len(values) else None
        raw = str(raw).strip() if raw is not None else ""

        if raw == "":
            result.append(str(param.get("default", "")))
            continue

        ptype = param.get("type")
        if ptype == "number":
            try:
                num = float(raw)
            except ValueError:
                raise ValueError(f"Parameter '{param['key']}' must be a number.")
            minimum = param.get("min")
            maximum = param.get("max")
            if minimum is not None and num < minimum:
                raise ValueError(f"Parameter '{param['key']}' must be >= {minimum}.")
            if maximum is not None and num > maximum:
                raise ValueError(f"Parameter '{param['key']}' must be <= {maximum}.")
            gt_key = param.get("gt")
            if gt_key is not None:
                gt_index = next(
                    (i for i, other in enumerate(effect.get("parameters", [])) if other.get("key") == gt_key),
                    None,
                )
                if gt_index is not None and gt_index < len(result) and num <= float(result[gt_index]):
                    raise ValueError(f"Parameter '{param['key']}' must be greater than '{gt_key}'.")
            result.append(str(raw))
        elif ptype == "select":
            options = [str(option) for option in param.get("options", [])]
            match = next((option for option in options if option == raw), None)
            if match is None:
                match = next((option for option in options if option.lower() == raw.lower()), None)
            if match is None:
                raise ValueError(f"Parameter '{param['key']}' must be one of: {', '.join(options)}.")
            result.append(match)
        else:  # text
            if len(raw) > 500:
                raise ValueError(f"Parameter '{param['key']}' must be at most 500 characters.")
            result.append(str(raw))

    return result


