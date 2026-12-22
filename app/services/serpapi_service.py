"""SerpAPI media search and download helpers.

Resources of type ``PROMPT_IMAGE``, ``PROMPT_VIDEO`` and ``PROMPT_AUDIO`` carry
a search prompt on ``tblTemplateResource.prompt``. During the editing flow the
prompt is sent to SerpAPI, the first best result is downloaded into the
project's ``assets`` folder and its path is stored on
``tblTemplateResource.file_path``.

Every failure is raised as an ``ApiError`` with code ``SERPAPI_ERROR`` (search)
or ``DOWNLOAD_ERROR`` (download) so callers can turn it into a non-fatal
warning and continue with the remaining resources.
"""
from __future__ import annotations

import logging
import uuid
from pathlib import Path
from urllib.parse import urlparse

import requests

from app.config import SERPAPI_API_KEY
from app.errors import ApiError

logger = logging.getLogger("agenttube")

SERPAPI_URL = "https://serpapi.com/search.json"

_SEARCH_TIMEOUT_SECONDS = 30
_DOWNLOAD_TIMEOUT_SECONDS = 120
_CHUNK_SIZE = 1024 * 1024
# Upper bound for a single downloaded media file.
_MAX_DOWNLOAD_BYTES = 512 * 1024 * 1024

# Extensions accepted for each media kind (mirrors storage_service._EXTENSIONS).
_KIND_EXTENSIONS: dict[str, set[str]] = {
    "IMAGE": {".png", ".jpg", ".jpeg", ".webp", ".gif"},
    "VIDEO": {".mp4", ".mov", ".avi", ".mkv", ".webm"},
    "AUDIO": {".mp3", ".wav", ".m4a", ".flac", ".ogg"},
}

_CONTENT_TYPE_EXTENSIONS: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/quicktime": ".mov",
    "video/x-matroska": ".mkv",
    "video/x-msvideo": ".avi",
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/mp4": ".m4a",
    "audio/x-m4a": ".m4a",
    "audio/flac": ".flac",
    "audio/ogg": ".ogg",
}

_DEFAULT_EXTENSION: dict[str, str] = {"IMAGE": ".jpg", "VIDEO": ".mp4", "AUDIO": ".mp3"}

# Content types that indicate an error page instead of a media file.
_NON_MEDIA_CONTENT_TYPES = {
    "text/html",
    "text/plain",
    "application/json",
    "application/xhtml+xml",
    "application/xml",
    "text/xml",
}

# Many CDNs reject the default python-requests User-Agent, so downloads use a
# browser-like one.
_DOWNLOAD_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
}

# Number of search results tried when a download is refused by the host.
_DOWNLOAD_ATTEMPTS = 3


# --- Search -------------------------------------------------------------------


def _request(engine: str, params: dict) -> dict:
    """Call SerpAPI and return the decoded JSON payload."""
    if not SERPAPI_API_KEY:
        raise ApiError(
            400,
            "SERPAPI_ERROR",
            "SERPAPI_API_KEY is not configured; media search is unavailable.",
        )
    query = {"engine": engine, "api_key": SERPAPI_API_KEY, **params}
    try:
        response = requests.get(SERPAPI_URL, params=query, timeout=_SEARCH_TIMEOUT_SECONDS)
    except requests.RequestException as exc:
        raise ApiError(502, "SERPAPI_ERROR", f"SerpAPI request failed: {exc}") from exc
    if response.status_code != 200:
        raise ApiError(
            502,
            "SERPAPI_ERROR",
            f"SerpAPI returned HTTP {response.status_code} for engine {engine}.",
        )
    try:
        payload = response.json()
    except ValueError as exc:
        raise ApiError(502, "SERPAPI_ERROR", "SerpAPI returned an invalid JSON answer.") from exc
    if not isinstance(payload, dict):
        raise ApiError(502, "SERPAPI_ERROR", "SerpAPI returned an unexpected answer.")
    error = payload.get("error")
    if error:
        raise ApiError(502, "SERPAPI_ERROR", f"SerpAPI error: {error}")
    return payload


def _has_media_extension(url: str, extensions: set[str]) -> bool:
    return Path(urlparse(url).path).suffix.lower() in extensions


def _urls_with_extension(payload, extensions: set[str]) -> list[str]:
    """Collect media URLs in document order from an arbitrary SerpAPI payload."""
    found: list[str] = []

    def walk(node) -> None:
        if isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
        elif isinstance(node, str):
            candidate = node.strip()
            if candidate.startswith(("http://", "https://")) and _has_media_extension(
                candidate, extensions
            ):
                if candidate not in found:
                    found.append(candidate)

    walk(payload)
    return found


def search_images(query: str) -> list[str]:
    """Search the SerpAPI ``google_images`` engine and return image URLs."""
    payload = _request("google_images", {"q": query, "ijn": 0})
    urls: list[str] = []
    for result in payload.get("images_results") or []:
        if not isinstance(result, dict):
            continue
        url = str(result.get("original") or result.get("thumbnail") or "").strip()
        if url.startswith(("http://", "https://")) and url not in urls:
            urls.append(url)
    return urls


def search_videos(query: str) -> list[str]:
    """Search the SerpAPI ``google_videos`` engine and return video URLs."""
    payload = _request("google_videos", {"q": query})
    urls: list[str] = []
    for result in payload.get("video_results") or []:
        if not isinstance(result, dict):
            continue
        url = str(result.get("link") or "").strip()
        if url.startswith(("http://", "https://")) and url not in urls:
            urls.append(url)
    return urls


def search_audio(query: str) -> list[str]:
    """Search SerpAPI for downloadable audio files and return their URLs.

    SerpAPI has no dedicated audio engine, so the web engine is queried for the
    prompt and direct audio file links are collected from the results.
    """
    payload = _request("google", {"q": f"{query} audio file"})
    extensions = _KIND_EXTENSIONS["AUDIO"]
    urls: list[str] = []
    for result in payload.get("organic_results") or []:
        if not isinstance(result, dict):
            continue
        url = str(result.get("link") or "").strip()
        if _has_media_extension(url, extensions) and url not in urls:
            urls.append(url)
    if urls:
        return urls
    # Fall back to any direct audio link present in the payload.
    return _urls_with_extension(payload, extensions)


def search_media(kind: str, query: str) -> list[str]:
    """Search ``query`` for ``kind`` (IMAGE, VIDEO or AUDIO) and return URLs."""
    normalized = (kind or "").strip().upper()
    if normalized == "IMAGE":
        return search_images(query)
    if normalized == "VIDEO":
        return search_videos(query)
    if normalized == "AUDIO":
        return search_audio(query)
    raise ApiError(400, "VALIDATION_ERROR", f"Unsupported media kind: {kind}")


# --- Download -----------------------------------------------------------------


def _extension_for(url: str, content_type: str, kind: str | None) -> str:
    """Pick a file extension from the URL, the content type and the media kind."""
    normalized_kind = (kind or "").strip().upper()
    allowed = _KIND_EXTENSIONS.get(normalized_kind, set())
    url_ext = Path(urlparse(url).path).suffix.lower()
    if url_ext and (not allowed or url_ext in allowed):
        return url_ext
    content_ext = _CONTENT_TYPE_EXTENSIONS.get(content_type)
    if content_ext and (not allowed or content_ext in allowed):
        return content_ext
    return _DEFAULT_EXTENSION.get(normalized_kind) or url_ext or ".bin"


def download(url: str, destination: str | Path, kind: str | None = None) -> str:
    """Download ``url`` into ``destination`` and return the saved file path.

    ``destination`` may be either a directory (the file is named with a unique
    id plus an extension derived from the URL/content type) or an explicit file
    path. Raises ``ApiError`` with code ``DOWNLOAD_ERROR`` for HTTP errors,
    non-media responses, empty files and files larger than the size limit.
    """
    target = Path(destination)
    is_file_target = bool(target.suffix) and not target.is_dir()
    directory = target.parent if is_file_target else target
    directory.mkdir(parents=True, exist_ok=True)

    try:
        response = requests.get(
            url,
            stream=True,
            timeout=_DOWNLOAD_TIMEOUT_SECONDS,
            headers=_DOWNLOAD_HEADERS,
        )
    except requests.RequestException as exc:
        raise ApiError(502, "DOWNLOAD_ERROR", f"Download failed: {exc}") from exc

    with response:
        if response.status_code != 200:
            raise ApiError(
                502,
                "DOWNLOAD_ERROR",
                f"Download returned HTTP {response.status_code}.",
            )
        content_type = (
            (response.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        )
        if content_type.startswith("text/") or content_type in _NON_MEDIA_CONTENT_TYPES:
            raise ApiError(
                502,
                "DOWNLOAD_ERROR",
                f"Download returned a non-media content type ({content_type or 'unknown'}).",
            )
        if is_file_target:
            path = target
            path.parent.mkdir(parents=True, exist_ok=True)
        else:
            extension = _extension_for(url, content_type, kind)
            path = directory / f"{uuid.uuid4().hex}{extension}"

        total = 0
        try:
            with path.open("wb") as out:
                for chunk in response.iter_content(chunk_size=_CHUNK_SIZE):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > _MAX_DOWNLOAD_BYTES:
                        raise ApiError(
                            502,
                            "DOWNLOAD_ERROR",
                            "Downloaded file exceeds the maximum allowed size.",
                        )
                    out.write(chunk)
        except requests.RequestException as exc:
            path.unlink(missing_ok=True)
            raise ApiError(502, "DOWNLOAD_ERROR", f"Download failed: {exc}") from exc
        except ApiError:
            path.unlink(missing_ok=True)
            raise

        if total == 0:
            path.unlink(missing_ok=True)
            raise ApiError(502, "DOWNLOAD_ERROR", "Download returned an empty file.")
        return str(path)


def resolve_media(kind: str, query: str, directory: str | Path) -> str | None:
    """Search ``query`` for ``kind`` media and download the first best result.

    The top results are tried in order until one downloads successfully (hosts
    sometimes refuse hot-linking). Returns the saved file path, or ``None`` when
    SerpAPI has no results; raises ``DOWNLOAD_ERROR`` when every attempt fails.
    """
    urls = search_media(kind, query)
    if not urls:
        return None
    last_error: ApiError | None = None
    for url in urls[:_DOWNLOAD_ATTEMPTS]:
        try:
            path = download(url, directory, kind=kind)
        except ApiError as exc:
            last_error = exc
            logger.warning("Download failed for %s, trying next result: %s", url, exc.message)
            continue
        logger.info("Resolved %s prompt %r to %s", kind, query, path)
        return path
    if last_error is not None:
        raise last_error
    return None
