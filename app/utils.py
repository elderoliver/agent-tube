"""Small shared helpers."""
from __future__ import annotations

from datetime import datetime, timezone


def utc_now_iso() -> str:
    """Return the current UTC time as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


def format_time_ini(total_seconds: float) -> str:
    """Format seconds as ``MM:SS`` (``HH:MM:SS`` once the value has hours)."""
    total = max(0, int(float(total_seconds)))
    hours = total // 3600
    minutes = (total % 3600) // 60
    seconds = total % 60
    if hours:
        return f"{hours:02}:{minutes:02}:{seconds:02}"
    return f"{minutes:02}:{seconds:02}"


def normalize_time_ini(value) -> str | None:
    """Normalize a ``timeIni`` value to ``MM:SS`` (or ``HH:MM:SS`` with hours).

    Accepts ``MM:SS`` / ``HH:MM:SS`` text or a raw number of seconds, and
    returns ``None`` for empty values. Text that cannot be parsed is kept as
    provided so the agent answer is never lost.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return format_time_ini(value)
    text = str(value).strip()
    if not text:
        return None
    parts = text.split(":")
    if len(parts) > 3:
        return text
    try:
        numbers = [float(part) for part in parts]
    except ValueError:
        return text
    if any(number < 0 for number in numbers):
        return text
    total = 0.0
    for number in numbers:
        total = total * 60 + number
    return format_time_ini(total)
