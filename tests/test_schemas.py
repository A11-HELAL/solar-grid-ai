"""Contract tests for the analytical API Pydantic schemas."""

from datetime import date, datetime, timezone

import pytest
from pydantic import TypeAdapter, ValidationError

from api.schemas import (
    AlertResponse,
    ForecastPoint,
    ForecastResponse,
    HealthResponse,
    MeasurementBatchRequest,
    MeasurementIngestResponse,
    MeasurementRecord,
    ModelHealthResponse,
    PlantHealthRecord,
    PlantResponse,
)


UTC = timezone.utc


def test_all_response_schemas_accept_valid_contract_values() -> None:
    """Exercise each public response schema with representative valid data."""
    HealthResponse(status="ok", version="1.0")
    PlantResponse(plant_id="plant-1", name="Demo", capacity_kwp=5.0, inverter_max_kw=4.95)
    ForecastResponse(
        plant_id="plant-1",
        date=date(2026, 12, 4),
        forecast=[
            ForecastPoint(hour=hour, predicted_kw=1.0, clear_sky_kw=2.0)
            for hour in range(24)
        ],
    )
    MeasurementRecord(
        ts_utc=datetime(2026, 12, 4, tzinfo=UTC),
        power_kw=None,
        poa_wm2=None,
        quality_flag="missing",
    )
    MeasurementIngestResponse(status="accepted", records_received=1)
    PlantHealthRecord(
        date=date(2026, 12, 4),
        soiling_loss_pct=4.0,
        status="WATCH",
    )
    AlertResponse(
        id=1,
        ts_utc=datetime(2026, 12, 4, tzinfo=UTC),
        severity="WARNING",
        rule_type="fault",
        message="Power anomaly",
    )
    ModelHealthResponse(
        plant_id="plant-1",
        intervention_rate_pct=2.0,
        drift_status="stable",
    )


def test_measurement_batch_requires_at_least_one_record() -> None:
    """The measurements ingest request must reject empty batches."""
    adapter = TypeAdapter(MeasurementBatchRequest)
    with pytest.raises(ValidationError):
        adapter.validate_python([])

    records = adapter.validate_python(
        [
            {
                "ts_utc": "2026-12-04T00:00:00Z",
                "power_kw": 0.0,
                "poa_wm2": 0.0,
                "quality_flag": "ok",
            }
        ]
    )
    assert len(records) == 1


def test_forecast_requires_ordered_full_day() -> None:
    """Forecasts must contain one ordered point for every hour."""
    points = [ForecastPoint(hour=hour, predicted_kw=1.0, clear_sky_kw=2.0) for hour in range(24)]
    points[1], points[2] = points[2], points[1]
    with pytest.raises(ValidationError):
        ForecastResponse(plant_id="plant-1", date=date.today(), forecast=points)


def test_guardrail_allows_negative_raw_prediction_and_null_round_trip() -> None:
    """Raw model output may be negative and nullable DB values round-trip."""
    point = ForecastPoint(hour=0, predicted_kw=0.0, raw_model_kw=-0.5, clear_sky_kw=1.0)
    assert point.raw_model_kw == -0.5
    nullable_point = ForecastPoint(
        hour=0,
        predicted_kw=0.0,
        raw_model_kw=None,
        clear_sky_kw=1.0,
        guardrail_activated=None,
    )
    assert ForecastPoint.model_validate(nullable_point.model_dump()) == nullable_point


def test_measurement_allows_negative_out_of_range_values_and_nullable_rows() -> None:
    """Historical out-of-range and missing telemetry remains serializable."""
    record = MeasurementRecord(
        ts_utc="2026-12-04T00:00:00Z",
        power_kw=-0.004,
        poa_wm2=-1.0,
        quality_flag="out_of_range",
    )
    assert record.power_kw == -0.004
    assert MeasurementRecord(
        ts_utc="2026-12-04T00:00:00Z", quality_flag="missing"
    ).power_kw is None


def test_timestamp_quality_and_enum_validation() -> None:
    """Reject naive timestamps and unsupported categorical values."""
    with pytest.raises(ValidationError):
        MeasurementRecord(ts_utc=datetime(2026, 12, 4), quality_flag="ok")
    with pytest.raises(ValidationError):
        MeasurementRecord(ts_utc="2026-12-04T00:00:00Z", quality_flag="unknown")
    with pytest.raises(ValidationError):
        PlantHealthRecord(date=date.today(), soiling_loss_pct=0.0, status="fault_suspect")
    with pytest.raises(ValidationError):
        AlertResponse(
            id=1,
            ts_utc="2026-12-04T00:00:00Z",
            severity="notice",
            rule_type="fault",
            message="bad severity",
        )


def test_percentages_and_plant_ratings_have_domain_bounds() -> None:
    """Reject impossible percentages and inverter/array combinations."""
    with pytest.raises(ValidationError):
        PlantHealthRecord(date=date.today(), soiling_loss_pct=100.1, status="WATCH")
    with pytest.raises(ValidationError):
        ModelHealthResponse(plant_id="plant-1", intervention_rate_pct=100.1, drift_status="stable")
    with pytest.raises(ValidationError):
        PlantResponse(plant_id="plant-1", name="Demo", capacity_kwp=4.0, inverter_max_kw=4.1)


def test_non_finite_values_and_extra_fields_are_rejected() -> None:
    """Reject NaN/infinity and fields outside the API contract."""
    with pytest.raises(ValidationError):
        PlantResponse(plant_id="plant-1", name="Demo", capacity_kwp=float("inf"), inverter_max_kw=4.0)
    with pytest.raises(ValidationError):
        HealthResponse(status="ok", version="1.0", unexpected=True)
    with pytest.raises(ValidationError):
        HealthResponse(status="   ", version="1.0")
