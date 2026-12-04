"""Service-layer interface for the deterministic analytical API providers."""

from __future__ import annotations

from datetime import date
from typing import Mapping, Sequence

from .mock_data import (
    get_alerts,
    get_forecast,
    get_health,
    get_measurements,
    get_model_health,
    get_plant,
    get_plant_health,
    get_plants,
    validate_measurement_batch,
)
from .schemas import (
    AlertResponse,
    ForecastResponse,
    HealthResponse,
    MeasurementIngestResponse,
    MeasurementRecord,
    ModelHealthResponse,
    PlantHealthRecord,
    PlantResponse,
)


__all__ = [
    "get_health_service",
    "get_plants_service",
    "get_plant_service",
    "get_forecast_service",
    "get_measurements_service",
    "ingest_measurements_service",
    "get_plant_health_service",
    "get_alerts_service",
    "get_model_health_service",
]


def get_health_service() -> HealthResponse:
    """Return the service health response from the mock provider."""
    return get_health()


def get_plants_service() -> list[PlantResponse]:
    """Return all configured plants from the mock provider."""
    return get_plants()


def get_plant_service(plant_id: str) -> PlantResponse:
    """Return one configured plant, preserving provider errors for unknown IDs."""
    return get_plant(plant_id)


def get_forecast_service(plant_id: str, target_date: date) -> ForecastResponse:
    """Return the provider's deterministic 24-hour forecast for a date."""
    return get_forecast(plant_id, target_date)


def get_measurements_service(
    plant_id: str, target_date: date
) -> list[MeasurementRecord]:
    """Return measurements while preserving nulls and quality flags."""
    return get_measurements(plant_id, target_date)


def ingest_measurements_service(
    plant_id: str,
    records: Sequence[MeasurementRecord | Mapping[str, object]],
) -> MeasurementIngestResponse:
    """Validate a measurement batch without persisting or claiming persistence."""
    get_plant(plant_id)
    return validate_measurement_batch(records)


def get_plant_health_service(
    plant_id: str, days: int
) -> list[PlantHealthRecord]:
    """Return the provider's deterministic health history for ``days``."""
    return get_plant_health(plant_id, days=days)


def get_alerts_service(plant_id: str, limit: int) -> list[AlertResponse]:
    """Return provider alerts constrained by the requested limit."""
    return get_alerts(plant_id, limit=limit)


def get_model_health_service(
    plant_id: str, days: int
) -> ModelHealthResponse:
    """Return provider model-health metrics for the requested window."""
    return get_model_health(plant_id, days=days)
