"""Media property probing, video metadata extraction and poster generation.

MoviePy imports are intentionally lazy so the API can boot (and serve other
endpoints) even when MoviePy / ffmpeg is not fully configured. The functions
here always close clips in a ``finally`` block to release file locks.
"""
from __future__ import annotations

import logging
import re
import subprocess
from pathlib import Path

from app.services import storage_service

logger = logging.getLogger("agenttube")

_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
_AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".opus", ".aac"}
_VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".mpeg", ".mpg"}

#: Channel count of the layouts ffmpeg prints in its ``Audio:`` banner line.
_CHANNEL_LAYOUTS = {
    "mono": 1,
    "stereo": 2,
    "downmix": 2,
    "2.1": 3,
    "3.0": 3,
    "quad": 4,
    "quad(side)": 4,
    "4.0": 4,
    "5.0": 5,
    "5.0(side)": 5,
    "5.1": 6,
    "5.1(side)": 6,
    "6.0": 6,
    "6.0(front)": 6,
    "7.1": 8,
}

#: Extension → display label used when the container itself has no nicer name.
_FORMAT_LABELS = {
    "jpg": "JPEG",
    "jpeg": "JPEG",
    "tif": "TIFF",
    "tiff": "TIFF",
    "mkv": "Matroska (MKV)",
}

#: Probing spawns ffmpeg, so a file is only read once per size/modification pair.
_PROBE_CACHE: dict[tuple[str, int, int], dict] = {}
_PROBE_CACHE_LIMIT = 64

#: User-facing warning for files ffmpeg refuses to read (the real error is logged).
_PROBE_WARNING = "The properties of this file could not be read."


def _open_clip(path: str | Path):
    from moviepy import VideoFileClip

    return VideoFileClip(str(path))


def media_kind(path: str | Path) -> str | None:
    """Guess ``IMAGE`` / ``VIDEO`` / ``AUDIO`` from the file extension."""
    suffix = Path(path).suffix.lower()
    if suffix in _IMAGE_EXTENSIONS:
        return "IMAGE"
    if suffix in _AUDIO_EXTENSIONS:
        return "AUDIO"
    if suffix in _VIDEO_EXTENSIONS:
        return "VIDEO"
    return None


def _probe_image(target: Path) -> dict:
    """Read the pixel size and the real format of an image with Pillow."""
    try:
        from PIL import Image

        with Image.open(target) as image:
            width, height = image.size
            return {
                "width": _int(width),
                "height": _int(height),
                "format": str(image.format or "").upper() or None,
            }
    except Exception:  # noqa: BLE001 - fall back to ffmpeg for exotic formats
        # FFmpeg still reports the frame size of images Pillow refuses to open.
        infos = _parse_infos(target, check_duration=False)
        size = infos.get("video_size") or []
        return {
            "width": _int(size[0]) if len(size) > 0 else None,
            "height": _int(size[1]) if len(size) > 1 else None,
        }


def _probe_av(target: Path, kind: str) -> dict:
    """Read the video and/or audio properties of ``target`` with ffmpeg.

    Only the ffmpeg banner is parsed (no full decode), so this stays fast even
    for long files. Video reports the container bitrate, audio files their
    stream bitrate; MoviePy hands out some of these in bps, which :func:`_kbps`
    normalizes.
    """
    infos = _parse_infos(target)
    properties: dict = {}

    size = infos.get("video_size") or []
    if len(size) > 1:
        properties["width"] = _int(size[0])
        properties["height"] = _int(size[1])
    properties["duration"] = _seconds(infos.get("duration"))

    if kind == "VIDEO":
        properties["fps"] = _seconds(infos.get("video_fps"))
        properties["videoCodec"] = infos.get("video_codec_name") or None
        properties["videoProfile"] = _profile(infos.get("video_profile"))
        properties["videoBitrateKbps"] = _kbps(infos.get("video_bitrate"))
        properties["bitrateKbps"] = _kbps(infos.get("bitrate"))
    else:
        properties["bitrateKbps"] = _kbps(infos.get("audio_bitrate") or infos.get("bitrate"))

    has_audio = bool(infos.get("audio_found"))
    properties["hasAudio"] = has_audio
    if has_audio:
        properties["audioSampleRate"] = _int(infos.get("audio_fps"))
        properties["audioBitrateKbps"] = _kbps(infos.get("audio_bitrate"))
        properties.update(_audio_track(target))
    return properties


def _parse_infos(target: Path, check_duration: bool = True) -> dict:
    """Return the raw ``ffmpeg -i`` infos of ``target``."""
    from moviepy.video.io.ffmpeg_reader import ffmpeg_parse_infos

    try:
        return ffmpeg_parse_infos(str(target), check_duration=check_duration)
    except Exception:
        if not check_duration:
            raise
        # Streams and single images have no duration header: parse the banner
        # alone instead of reading the whole file to measure the duration.
        return ffmpeg_parse_infos(str(target), check_duration=False)


def _audio_track(target: Path) -> dict:
    """Return ``{audioCodec, audioChannels}`` of the first audio stream.

    ``ffmpeg_parse_infos`` drops both fields, so the ffmpeg banner is read once
    more and MoviePy is only asked to open the audio for layouts that are not
    in :data:`_CHANNEL_LAYOUTS`.
    """
    banner = _ffmpeg_banner(target)
    track: dict = {"audioCodec": None, "audioChannels": None}

    codec = re.search(r": Audio: ([A-Za-z0-9_]+)", banner)
    if codec:
        track["audioCodec"] = codec.group(1)

    layout = re.search(r": Audio: [^\n]*?, (\d+) Hz, ([^,\n]+),", banner)
    if layout:
        track["audioChannels"] = _channel_count_from_layout(layout.group(2))
    if track["audioChannels"] is None:
        track["audioChannels"] = _channel_count(target)
    return track


def _ffmpeg_banner(target: Path) -> str:
    """Return the ``ffmpeg -i`` banner of ``target`` (empty string on failure)."""
    from moviepy.config import FFMPEG_BINARY, cross_platform_popen_params

    try:
        proc = subprocess.run(
            [FFMPEG_BINARY, "-hide_banner", "-i", str(target)],
            capture_output=True,
            text=True,
            errors="ignore",
            timeout=30,
            **cross_platform_popen_params({}),
        )
    except Exception:
        return ""
    return proc.stderr or ""


def _channel_count_from_layout(layout: str) -> int | None:
    """Channel count of an ffmpeg layout label (``stereo`` -> 2)."""
    key = (layout or "").strip().lower()
    if key in _CHANNEL_LAYOUTS:
        return _CHANNEL_LAYOUTS[key]
    match = re.match(r"(\d+)\s*channels?\b", key)
    return int(match.group(1)) if match else None


def _channel_count(target: Path) -> int | None:
    """Count the channels of ``target`` by opening its audio with MoviePy."""
    clip = None
    try:
        from moviepy import AudioFileClip

        clip = AudioFileClip(str(target))
        return _int(clip.nchannels)
    except Exception:
        return None
    finally:
        if clip is not None:
            try:
                clip.close()
            except Exception:
                pass


def _format_label(target: Path) -> str | None:
    """Display label of the container (``mp4`` -> ``MP4``, ``jpg`` -> ``JPEG``)."""
    extension = target.suffix.lower().lstrip(".")
    if not extension:
        return None
    return _FORMAT_LABELS.get(extension, extension.upper())


def _int(value) -> int | None:
    """Best-effort positive int for a parsed ffmpeg value."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return int(number) if number > 0 else None


def _seconds(value) -> float | None:
    """Best-effort positive duration / frame rate for a parsed ffmpeg value."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number, 2) if number > 0 else None


def _kbps(value) -> float | None:
    """Normalize a parsed bitrate to kbps.

    MoviePy reports the ``kb/s`` numbers of the video banner as-is, but the
    bitrate it derives for images is in bps: anything above 100 Mbps is read as
    bits per second.
    """
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number <= 0:
        return None
    if number > 100000:
        number = number / 1000
    return round(number, 1)


def _profile(value) -> str | None:
    """ffmpeg wraps the video profile in parentheses (``(High)`` -> ``High``)."""
    text = str(value or "").strip().strip("()").strip()
    return text or None


def extract_metadata(path: str | Path) -> dict:
    """Open ``path`` and return ``{duration, width, height, fps}``."""
    clip = None
    try:
        clip = _open_clip(path)
        width, height = clip.size
        return {
            "duration": float(clip.duration),
            "width": int(width),
            "height": int(height),
            "fps": float(clip.fps),
        }
    finally:
        if clip is not None:
            try:
                clip.close()
            except Exception:
                pass


def probe_media(path: str | Path, kind: str | None = None) -> dict | None:
    """Return the technical properties of a media file, or ``None`` when missing.

    The payload is flat and camelCase so the API can return it as-is:

    * common: ``kind``, ``fileName``, ``format``, ``fileSize``, ``warning``;
    * images: ``width``, ``height``;
    * video: ``width``, ``height``, ``duration``, ``fps``, ``videoCodec``,
      ``videoProfile``, ``videoBitrateKbps``, ``bitrateKbps``, ``hasAudio``;
    * the audio track of a video and every audio file: ``audioCodec``,
      ``audioSampleRate``, ``audioChannels``, ``audioBitrateKbps``;
    * audio files: ``duration`` instead of ``width``/``height``.

    ``kind`` is normally the ``type`` of the resource (``IMAGE``, ``VIDEO`` or
    ``AUDIO``) and only falls back to the file extension. Probing never raises:
    a file ffmpeg cannot read still reports its name and file size plus a
    ``warning`` instead of the technical values.
    """
    target = Path(path)
    try:
        if not target.is_file():
            return None
        stat = target.stat()
    except OSError:
        return None

    resolved_kind = (kind or "").upper() or media_kind(target)
    if resolved_kind not in ("IMAGE", "VIDEO", "AUDIO"):
        resolved_kind = "VIDEO"

    key = (str(target.resolve()), stat.st_size, stat.st_mtime_ns)
    cached = _PROBE_CACHE.get(key)
    if cached is not None:
        return dict(cached)

    properties: dict = {
        "kind": resolved_kind,
        "fileName": target.name,
        "format": _format_label(target),
        "fileSize": stat.st_size,
        "width": None,
        "height": None,
        "duration": None,
        "fps": None,
        "videoCodec": None,
        "videoProfile": None,
        "videoBitrateKbps": None,
        "bitrateKbps": None,
        "hasAudio": None,
        "audioCodec": None,
        "audioSampleRate": None,
        "audioChannels": None,
        "audioBitrateKbps": None,
        "warning": None,
    }
    try:
        if resolved_kind == "IMAGE":
            properties.update(_probe_image(target))
        else:
            properties.update(_probe_av(target, resolved_kind))
    except Exception as exc:  # noqa: BLE001 - a probe failure must not break the API
        logger.warning("Could not read the media properties of %s: %s", target, exc)
        properties["warning"] = _PROBE_WARNING

    _PROBE_CACHE[key] = dict(properties)
    while len(_PROBE_CACHE) > _PROBE_CACHE_LIMIT:
        _PROBE_CACHE.pop(next(iter(_PROBE_CACHE)))
    return dict(properties)


def generate_poster(path: str | Path, project_id: int) -> str:
    """Save a thumbnail frame to the project source folder and return its path.

    Prefers ``t=1`` and falls back to ``t=0`` for very short clips.
    """
    clip = None
    try:
        clip = _open_clip(path)
        poster_path = storage_service.source_dir(project_id) / "poster.jpg"
        t = 1.0 if clip.duration > 1.0 else 0.0
        try:
            clip.save_frame(str(poster_path), t=t)
        except Exception:
            clip.save_frame(str(poster_path), t=0)
        return str(poster_path)
    finally:
        if clip is not None:
            try:
                clip.close()
            except Exception:
                pass
