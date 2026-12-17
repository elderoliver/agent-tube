"""Domain errors mapped to the standard ``{error: {code, message}}`` envelope."""
from __future__ import annotations


class ApiError(Exception):
    """An application error carrying an HTTP status and a machine-readable code."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(message)
