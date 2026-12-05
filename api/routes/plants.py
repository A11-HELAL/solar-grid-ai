"""Plant metadata routes."""

from fastapi import APIRouter

from ..schemas import PlantResponse
from ..services import get_plants_service
from . import require_mock_mode


router = APIRouter()


@router.get(
    "/api/v1/plants",
    response_model=list[PlantResponse],
    summary="List Plants",
    description="List all configured solar power plants",
    responses={200: {"description": "Array of plants"}},
)
def list_plants() -> list[PlantResponse]:
    """List configured plants through the service layer."""
    require_mock_mode()
    return get_plants_service()
