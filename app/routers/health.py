"""Health check endpoint."""
from __future__ import annotations

from fastapi import APIRouter

from app.database import check_connection
from app.errors import ApiError

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health() -> dict:
    if not check_connection():
        raise ApiError(500, "STORAGE_ERROR", "Database unavailable")
    return {"status": "ok", "database": "connected"}
