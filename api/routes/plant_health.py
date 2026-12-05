"""Plant health routes."""

from fastapi import APIRouter, Query

from ..schemas import PlantHealthRecord
from ..services import get_plant_health_service
from . import require_known_plant, require_mock_mode


router = APIRouter()


@router.get(
    "/api/v1/plants/{id}/health",
    response_model=list[PlantHealthRecord],
    summary="Get Plant Health",
    description="Retrieve rolling performance ratio and estimated soiling loss",
    responses={200: {"description": "Health history records"}},
)
def read_plant_health(
    id: str, days: int = Query(default=30, ge=1, le=365)
) -> list[PlantHealthRecord]:
    """Return deterministic plant-health history."""
    require_mock_mode()
    require_known_plant(id)
    return get_plant_health_service(id, days=days)
