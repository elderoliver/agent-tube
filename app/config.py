"""Application configuration loaded from environment variables and a local .env file."""
from __future__ import annotations

import os
from pathlib import Path

# Repository root (parent of the `app` package).
BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Load key=value pairs from a .env file without overriding the environment."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(BASE_DIR / ".env")

# --- Storage -----------------------------------------------------------------
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data"))).resolve()
PROJECTS_DIR = DATA_DIR / "projects"
ASSETS_DIR = DATA_DIR / "assets"
DATABASE_PATH = Path(os.getenv("DATABASE_PATH", str(DATA_DIR / "agenttube.db")))

# --- External services -------------------------------------------------------
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
SERPAPI_API_KEY = os.getenv("SERPAPI_API_KEY", "")

# --- Whisper -----------------------------------------------------------------
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")
# Language passed to Whisper (e.g. "Portuguese"); leave empty for auto-detection.
WHISPER_LANGUAGE = os.getenv("WHISPER_LANGUAGE", "")
# Folder (or executable path) containing ffmpeg; added to PATH before Whisper runs.
FFMPEG_PATH = os.getenv("FFMPEG_PATH", "")

# --- Upload limits -----------------------------------------------------------
MAX_UPLOAD_SIZE_MB = int(os.getenv("MAX_UPLOAD_SIZE_MB", "2048"))
MAX_UPLOAD_SIZE_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024

# --- CORS --------------------------------------------------------------------
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:4200").split(",")
    if origin.strip()
]


def ensure_dirs() -> None:
    """Create the runtime data directories."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
