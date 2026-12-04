"""Deterministic mock data providers for the analytical API.

The providers in this module are intentionally side-effect free.  They load the
authoritative plant configuration, use the implemented solar-core physics for
clear-sky values, and validate every returned record with the API schemas.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np
import pandas as pd
from pydantic import TypeAdapter

from solar_core import PlantConfig, calculate_clear_sky_poa, calculate_clear_sky_power, load_plant_config

from .schemas import (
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


DEFAULT_REFERENCE_DATE = date(2024, 1, 1)
_CONFIG_PATH = Path(__file__).resolve().parent.parent / "plant_config.yaml"
_CONFIG: PlantConfig = load_plant_config(_CONFIG_PATH)

__all__ = [
    "DEFAULT_REFERENCE_DATE",
    "get_health",
    "get_plants",
    "get_plant",
    "get_forecast",
    "get_measurements",
    "get_plant_health",
    "get_alerts",
    "get_model_health",
    "validate_measurement_batch",
]


def _require_plant(plant_id: str) -> None:
    """Reject requests for plants not present in the authoritative config."""
    if plant_id != _CONFIG.plant_id:
        raise ValueError(f"unknown plant_id: {plant_id}")


def _local_day_as_utc(target_date: date) -> pd.DatetimeIndex:
    """Return the 24 local plant hours for a date, normalized to UTC."""
    local_start = pd.Timestamp(datetime.combine(target_date, time.min), tz=_CONFIG.tz)
    local_hours = pd.date_range(local_start, periods=24, freq="h")
    return local_hours.tz_convert("UTC")


def _utc_timestamp(target_date: date, hour: int) -> datetime:
    """Build a deterministic UTC timestamp for an alert fixture."""
    return datetime.combine(target_date, time(hour=hour), tzinfo=timezone.utc)


def _as_float(value: object) -> float:
    """Convert a scalar fixture value to a JSON-safe Python float."""
    numeric = float(value)
    if not np.isfinite(numeric):
        raise ValueError("mock fixture contains a non-finite numeric value")
    return numeric


def get_health() -> HealthResponse:
    """Return the deterministic service health response."""
    return HealthResponse(status="ok", version="1.1.0")


def get_plants() -> list[PlantResponse]:
    """Return metadata for the single configured DKASC plant."""
    return [
        PlantResponse(
            plant_id=_CONFIG.plant_id,
            name="DKA Solar Centre Site 14",
            capacity_kwp=_CONFIG.capacity_kwp,
            inverter_max_kw=_CONFIG.inverter_ac_cap_kw,
        )
    ]


def get_plant(plant_id: str = _CONFIG.plant_id) -> PlantResponse:
    """Return configured metadata for one plant."""
    _require_plant(plant_id)
    return get_plants()[0]


def get_forecast(
    plant_id: str = _CONFIG.plant_id,
    target_date: date = DEFAULT_REFERENCE_DATE,
) -> ForecastResponse:
    """Return a deterministic 24-hour forecast for ``target_date``."""
    _require_plant(plant_id)
    timestamps_utc = _local_day_as_utc(target_date)
    clear_sky = calculate_clear_sky_power(timestamps_utc, _CONFIG)

    points = [
        ForecastPoint(
            hour=hour,
            predicted_kw=_as_float(clear_sky.iloc[hour]),
            raw_model_kw=_as_float(clear_sky.iloc[hour]),
            clear_sky_kw=_as_float(clear_sky.iloc[hour]),
            guardrail_activated=False,
        )
        for hour in range(24)
    ]
    return ForecastResponse(plant_id=plant_id, date=target_date, forecast=points)


def get_measurements(
    plant_id: str = _CONFIG.plant_id,
    target_date: date = DEFAULT_REFERENCE_DATE,
) -> list[MeasurementRecord]:
    """Return deterministic hourly telemetry for the local plant day.

    One pre-dawn record is intentionally marked ``missing`` and retains null
    measurements to exercise the API's missing-data contract without zero-fill.
    """
    _require_plant(plant_id)
    timestamps_utc = _local_day_as_utc(target_date)
    clear_sky = calculate_clear_sky_power(timestamps_utc, _CONFIG)
    poa = calculate_clear_sky_poa(timestamps_utc, _CONFIG)

    records: list[MeasurementRecord] = []
    for hour, timestamp in enumerate(timestamps_utc):
        if hour == 3:
            records.append(
                MeasurementRecord(
                    ts_utc=timestamp.to_pydatetime(),
                    power_kw=None,
                    poa_wm2=None,
                    quality_flag="missing",
                )
            )
            continue

        # A fixed derate represents a stable mock telemetry series; no random
        # or clock-dependent values are introduced.
        power_kw = min(_CONFIG.inverter_ac_cap_kw, max(0.0, float(clear_sky.iloc[hour]) * 0.96))
        records.append(
            MeasurementRecord(
                ts_utc=timestamp.to_pydatetime(),
                power_kw=_as_float(power_kw),
                poa_wm2=_as_float(poa.iloc[hour]),
                quality_flag="ok",
            )
        )
    return records


def get_plant_health(
    plant_id: str = _CONFIG.plant_id,
    days: int = 30,
    end_date: date = DEFAULT_REFERENCE_DATE,
) -> list[PlantHealthRecord]:
    """Return deterministic daily plant-health fixtures ending on ``end_date``."""
    _require_plant(plant_id)
    if days < 1:
        raise ValueError("days must be at least 1")

    records: list[PlantHealthRecord] = []
    for offset in range(days - 1, -1, -1):
        record_date = end_date - timedelta(days=offset)
        loss = min(100.0, 1.5 + (days - 1 - offset) * 0.05)
        status = "OK" if loss < 2.0 else "WATCH"
        records.append(
            PlantHealthRecord(
                date=record_date,
                pr_tc_daily=_as_float(0.96 - loss / 200.0),
                pr_smooth=_as_float(0.96 - loss / 220.0),
                soiling_loss_pct=_as_float(loss),
                status=status,
            )
        )
    return records


def get_alerts(
    plant_id: str = _CONFIG.plant_id,
    limit: int = 20,
    target_date: date = DEFAULT_REFERENCE_DATE,
) -> list[AlertResponse]:
    """Return deterministic operational alert fixtures in reverse chronology."""
    _require_plant(plant_id)
    if limit < 0:
        raise ValueError("limit must be non-negative")

    fixtures = [
        AlertResponse(
            id=1002,
            ts_utc=_utc_timestamp(target_date, 14),
            severity="INFO",
            rule_type="model_health",
            message="Mock model health is within the expected intervention range.",
        ),
        AlertResponse(
            id=1001,
            ts_utc=_utc_timestamp(target_date, 9),
            severity="WARNING",
            rule_type="soiling_watch",
            message="Deterministic mock fixture indicates a watch-level soiling trend.",
        ),
    ]
    return fixtures[:limit]


def get_model_health(plant_id: str = _CONFIG.plant_id) -> ModelHealthResponse:
    """Return deterministic mock monitoring metrics, not model evaluation output."""
    _require_plant(plant_id)
    return ModelHealthResponse(
        plant_id=plant_id,
        intervention_rate_pct=2.5,
        drift_status="stable",
        nmae_pct=4.2,
    )


def validate_measurement_batch(
    records: Sequence[MeasurementRecord | Mapping[str, object]],
) -> MeasurementIngestResponse:
    """Validate an incoming batch without persisting or mutating it."""
    validated = TypeAdapter(MeasurementBatchRequest).validate_python(list(records))
    return MeasurementIngestResponse(status="accepted", records_received=len(validated))
