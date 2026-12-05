"""Alert routes."""

from fastapi import APIRouter, Query

from ..schemas import AlertResponse
from ..services import get_alerts_service
from . import require_known_plant, require_mock_mode


router = APIRouter()


@router.get(
    "/api/v1/plants/{id}/alerts",
    response_model=list[AlertResponse],
    summary="Get Alerts",
    description="Retrieve system and physics anomaly alerts",
    responses={200: {"description": "Active and recent alerts"}},
)
def read_alerts(id: str, limit: int = Query(default=20, ge=0, le=100)) -> list[AlertResponse]:
    """Return deterministic operational alerts."""
    require_mock_mode()
    require_known_plant(id)
    return get_alerts_service(id, limit=limit)
