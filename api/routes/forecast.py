"""Forecast routes."""

from datetime import date

from fastapi import APIRouter

from ..schemas import ForecastResponse
from ..services import get_forecast_service
from . import require_known_plant, require_mock_mode


router = APIRouter()


@router.get(
    "/api/v1/plants/{id}/forecast",
    response_model=ForecastResponse,
    summary="Get Forecast",
    description="Retrieve 24-hour day-ahead power forecast",
    responses={200: {"description": "Hourly forecast records"}},
)
def read_forecast(id: str, date: date) -> ForecastResponse:
    """Return a deterministic 24-hour forecast for the requested date."""
    require_mock_mode()
    require_known_plant(id)
    return get_forecast_service(id, date)
