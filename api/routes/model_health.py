"""Model-health routes."""

from fastapi import APIRouter, Query

from ..schemas import ModelHealthResponse
from ..services import get_model_health_service
from . import require_known_plant, require_mock_mode


router = APIRouter()


@router.get(
    "/api/v1/plants/{id}/model-health",
    response_model=ModelHealthResponse,
    summary="Get Model Health",
    description="Retrieve model drift indicators and guardrail activation frequencies",
    responses={200: {"description": "Model drift metrics"}},
)
def read_model_health(
    id: str, days: int = Query(default=7, ge=1, le=365)
) -> ModelHealthResponse:
    """Return deterministic model-health metrics."""
    require_mock_mode()
    require_known_plant(id)
    return get_model_health_service(id, days=days)
