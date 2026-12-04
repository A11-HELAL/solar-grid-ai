"""FastAPI entry point exposing the deterministic analytical API."""

from __future__ import annotations

import os
from datetime import date

from fastapi import FastAPI, HTTPException, Query

from .mock_data import (
    get_alerts,
    get_forecast,
    get_health as get_mock_health,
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
    MeasurementBatchRequest,
    MeasurementIngestResponse,
    MeasurementRecord,
    ModelHealthResponse,
    PlantHealthRecord,
    PlantResponse,
)


app = FastAPI(
    title="Solar-Grid AI Analytical API",
    version="1.1.0",
    description="Read-only analytical API for solar forecasting and plant health intelligence.",
)


def _mock_enabled() -> bool:
    """Read MOCK at request time so tests and deployments can switch modes."""
    return os.getenv("MOCK", "1").strip() == "1"


def _require_mock_mode() -> None:
    """Fail cleanly until the database-backed provider is implemented."""
    if not _mock_enabled():
        raise HTTPException(status_code=503, detail="non-mock API providers are not configured")


def _require_known_plant(plant_id: str) -> None:
    """Translate provider lookup failures into the HTTP contract."""
    try:
        get_plant(plant_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/v1/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    """Service health and database connectivity probe."""
    return get_mock_health()


@app.get("/api/v1/plants", response_model=list[PlantResponse])
def list_plants() -> list[PlantResponse]:
    """List configured plants in mock mode."""
    _require_mock_mode()
    return get_plants()


@app.get("/api/v1/plants/{id}/forecast", response_model=ForecastResponse)
def read_forecast(id: str, date: date) -> ForecastResponse:
    """Return a 24-hour forecast for the requested local date."""
    _require_mock_mode()
    _require_known_plant(id)
    return get_forecast(id, date)


@app.get("/api/v1/plants/{id}/measurements", response_model=list[MeasurementRecord])
def read_measurements(id: str, date: date) -> list[MeasurementRecord]:
    """Return deterministic hourly measurements for the requested local date."""
    _require_mock_mode()
    _require_known_plant(id)
    return get_measurements(id, date)


@app.post(
    "/api/v1/plants/{id}/measurements",
    response_model=MeasurementIngestResponse,
    status_code=202,
)
def ingest_measurements(
    id: str, records: MeasurementBatchRequest
) -> MeasurementIngestResponse:
    """Validate a telemetry batch without persisting it in mock mode."""
    _require_mock_mode()
    _require_known_plant(id)
    try:
        return validate_measurement_batch(records)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/plants/{id}/health", response_model=list[PlantHealthRecord])
def read_plant_health(
    id: str, days: int = Query(default=30, ge=1, le=365)
) -> list[PlantHealthRecord]:
    """Return deterministic daily plant-health records."""
    _require_mock_mode()
    _require_known_plant(id)
    return get_plant_health(id, days=days)


@app.get("/api/v1/plants/{id}/alerts", response_model=list[AlertResponse])
def read_alerts(
    id: str, limit: int = Query(default=20, ge=0, le=100)
) -> list[AlertResponse]:
    """Return deterministic operational alerts."""
    _require_mock_mode()
    _require_known_plant(id)
    return get_alerts(id, limit=limit)


@app.get("/api/v1/plants/{id}/model-health", response_model=ModelHealthResponse)
def read_model_health(
    id: str, days: int = Query(default=7, ge=1, le=365)
) -> ModelHealthResponse:
    """Return deterministic model-health metrics."""
    _require_mock_mode()
    _require_known_plant(id)
    return get_model_health(id, days=days)
