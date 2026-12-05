"""Health endpoint routes."""

from fastapi import APIRouter

from ..schemas import HealthResponse
from ..services import get_health_service


router = APIRouter()


@router.get(
    "/api/v1/health",
    response_model=HealthResponse,
    summary="Health Probe",
    description="Service liveness probe; database connectivity is not verified",
    responses={200: {"description": "Service is healthy"}},
)
def get_health() -> HealthResponse:
    """Return service health through the service layer."""
    return get_health_service()
