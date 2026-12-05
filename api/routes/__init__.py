"""Shared helpers for the analytical API route modules."""

from __future__ import annotations

import os

from fastapi import HTTPException

from ..services import get_plant_service


def require_mock_mode() -> None:
    """Reject database-backed requests until a non-mock provider exists."""
    if os.getenv("MOCK", "1").strip() != "1":
        raise HTTPException(status_code=503, detail="non-mock API providers are not configured")


def require_known_plant(plant_id: str) -> None:
    """Translate the service-layer unknown-plant error to HTTP 404."""
    try:
        get_plant_service(plant_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


__all__ = ["require_mock_mode", "require_known_plant"]
