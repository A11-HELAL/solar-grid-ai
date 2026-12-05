"""Measurement read and ingestion routes."""

from datetime import date

from fastapi import APIRouter, HTTPException

from ..schemas import (
    MeasurementBatchRequest,
    MeasurementIngestResponse,
    MeasurementRecord,
)
from ..services import get_measurements_service, ingest_measurements_service
from . import require_known_plant, require_mock_mode


router = APIRouter()


@router.get(
    "/api/v1/plants/{id}/measurements",
    response_model=list[MeasurementRecord],
    summary="Get Measurements",
    description="Retrieve historical actual telemetry and quality flags",
    responses={200: {"description": "Telemetry list"}},
)
def read_measurements(id: str, date: date) -> list[MeasurementRecord]:
    """Return deterministic measurements for the requested date."""
    require_mock_mode()
    require_known_plant(id)
    return get_measurements_service(id, date)


@router.post(
    "/api/v1/plants/{id}/measurements",
    response_model=MeasurementIngestResponse,
    status_code=202,
    summary="Ingest Telemetry Batch",
    description="Validate telemetry batch without persisting records",
    responses={202: {"description": "Batch accepted for validation"}},
)
def ingest_measurements(
    id: str, records: MeasurementBatchRequest
) -> MeasurementIngestResponse:
    """Validate a batch without persisting it."""
    require_mock_mode()
    require_known_plant(id)
    try:
        return ingest_measurements_service(id, records)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
