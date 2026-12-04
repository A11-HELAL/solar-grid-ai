"""Pydantic v2 schemas for the deterministic analytical API mock backend."""

from datetime import date, datetime, timezone
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator


NonEmptyString = Annotated[str, Field(min_length=1)]
NonNegativeFloat = Annotated[float, Field(ge=0)]


class APIModel(BaseModel):
    """Shared API model configuration."""

    model_config = ConfigDict(extra="forbid")


class HealthResponse(APIModel):
    """Service health response."""

    status: NonEmptyString
    version: NonEmptyString


class PlantResponse(APIModel):
    """Configured plant metadata and nameplate ratings."""

    plant_id: NonEmptyString
    name: NonEmptyString
    capacity_kwp: Annotated[float, Field(gt=0)]
    inverter_max_kw: Annotated[float, Field(gt=0)]


class ForecastPoint(APIModel):
    """One hourly forecast value."""

    hour: Annotated[int, Field(ge=0, le=23)]
    predicted_kw: NonNegativeFloat
    raw_model_kw: NonNegativeFloat | None = None
    clear_sky_kw: NonNegativeFloat
    guardrail_activated: bool | None = None


class ForecastResponse(APIModel):
    """Day-ahead forecast response for one plant and date."""

    plant_id: NonEmptyString
    date: date
    forecast: list[ForecastPoint]


class MeasurementRecord(APIModel):
    """Historical or incoming telemetry measurement."""

    ts_utc: datetime
    power_kw: NonNegativeFloat | None = None
    poa_wm2: NonNegativeFloat | None = None
    quality_flag: NonEmptyString

    @field_validator("ts_utc")
    @classmethod
    def require_utc_timestamp(cls, value: datetime) -> datetime:
        """Require an aware timestamp and normalize it to UTC."""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("ts_utc must be timezone-aware and expressed in UTC")
        return value.astimezone(timezone.utc)


class MeasurementIngestResponse(APIModel):
    """Acknowledgement returned after accepting a telemetry batch."""

    status: NonEmptyString
    records_received: Annotated[int, Field(ge=0)]


class PlantHealthRecord(APIModel):
    """Daily rolling plant-performance and soiling record."""

    date: date
    pr_tc_daily: NonNegativeFloat | None = None
    pr_smooth: NonNegativeFloat | None = None
    soiling_loss_pct: NonNegativeFloat
    status: NonEmptyString


class AlertResponse(APIModel):
    """Operational or physics-anomaly alert."""

    id: int
    ts_utc: datetime
    severity: NonEmptyString
    rule_type: NonEmptyString
    message: NonEmptyString

    @field_validator("ts_utc")
    @classmethod
    def require_utc_timestamp(cls, value: datetime) -> datetime:
        """Require an aware timestamp and normalize it to UTC."""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("ts_utc must be timezone-aware and expressed in UTC")
        return value.astimezone(timezone.utc)


class ModelHealthResponse(APIModel):
    """Model drift and guardrail metrics for a plant."""

    plant_id: NonEmptyString
    intervention_rate_pct: NonNegativeFloat
    drift_status: NonEmptyString
    nmae_pct: NonNegativeFloat | None = None


# Descriptive aliases for callers that use the domain terminology from the API.
Plant = PlantResponse
Measurement = MeasurementRecord
MeasurementRequest = MeasurementRecord
MeasurementResponse = MeasurementRecord
TelemetryRecord = MeasurementRecord
Forecast = ForecastResponse
ForecastItem = ForecastPoint
Alert = AlertResponse
AlertRecord = AlertResponse
PlantHealth = PlantHealthRecord
PlantHealthResponse = PlantHealthRecord
ModelHealth = ModelHealthResponse


__all__ = [
    "Alert",
    "AlertResponse",
    "Forecast",
    "ForecastItem",
    "ForecastPoint",
    "ForecastResponse",
    "HealthResponse",
    "Measurement",
    "MeasurementIngestResponse",
    "MeasurementRequest",
    "MeasurementRecord",
    "MeasurementResponse",
    "ModelHealth",
    "ModelHealthResponse",
    "Plant",
    "PlantHealth",
    "PlantHealthRecord",
    "PlantHealthResponse",
    "PlantResponse",
    "AlertRecord",
    "TelemetryRecord",
]
