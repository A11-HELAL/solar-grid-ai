"""Pydantic v2 schemas for the deterministic analytical API mock backend."""

from datetime import date, datetime, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator


def reject_blank(value: str) -> str:
    """Reject strings that contain no non-whitespace characters."""
    if not value.strip():
        raise ValueError("value must contain at least one non-whitespace character")
    return value


def require_utc_timestamp(value: datetime) -> datetime:
    """Require an aware timestamp and normalize it to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware and expressed in UTC")
    return value.astimezone(timezone.utc)


NonEmptyString = Annotated[str, Field(min_length=1), AfterValidator(reject_blank)]
NonNegativeFloat = Annotated[float, Field(ge=0)]
UTCTimestamp = Annotated[datetime, AfterValidator(require_utc_timestamp)]
QualityFlag = Literal["ok", "interpolated", "missing", "fault_suspect", "out_of_range"]
PlantHealthStatus = Literal["clean", "soiled", "critical_wash_needed", "fault_suspect"]
AlertSeverity = Literal["INFO", "WARNING", "CRITICAL"]


class APIModel(BaseModel):
    """Shared API model configuration."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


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

    @model_validator(mode="after")
    def inverter_fits_array(self) -> "PlantResponse":
        """Ensure the inverter rating does not exceed array capacity."""
        if self.inverter_max_kw > self.capacity_kwp:
            raise ValueError("inverter_max_kw must not exceed capacity_kwp")
        return self


class ForecastPoint(APIModel):
    """One hourly forecast value."""

    hour: Annotated[int, Field(ge=0, le=23)]
    predicted_kw: NonNegativeFloat
    raw_model_kw: float = None
    clear_sky_kw: NonNegativeFloat
    guardrail_activated: bool = None


class ForecastResponse(APIModel):
    """Day-ahead forecast response for one plant and date."""

    plant_id: NonEmptyString
    date: date
    forecast: list[ForecastPoint] = Field(min_length=24, max_length=24)

    @model_validator(mode="after")
    def require_complete_hourly_forecast(self) -> "ForecastResponse":
        """Require exactly one forecast point for each hour of the day."""
        hours = [point.hour for point in self.forecast]
        if hours != list(range(24)):
            raise ValueError("forecast must contain hours 0 through 23 exactly once, in order")
        return self


class MeasurementRecord(APIModel):
    """Historical or incoming telemetry measurement."""

    ts_utc: UTCTimestamp
    power_kw: float | None = None
    poa_wm2: float | None = None
    quality_flag: QualityFlag


class MeasurementIngestResponse(APIModel):
    """Acknowledgement returned after accepting a telemetry batch."""

    status: NonEmptyString
    records_received: Annotated[int, Field(ge=1)]


class PlantHealthRecord(APIModel):
    """Daily rolling plant-performance and soiling record."""

    date: date
    pr_tc_daily: NonNegativeFloat | None = None
    pr_smooth: NonNegativeFloat | None = None
    soiling_loss_pct: Annotated[float, Field(ge=0, le=100)]
    status: PlantHealthStatus


class AlertResponse(APIModel):
    """Operational or physics-anomaly alert."""

    id: int
    ts_utc: UTCTimestamp
    severity: AlertSeverity
    rule_type: NonEmptyString
    message: NonEmptyString

class ModelHealthResponse(APIModel):
    """Model drift and guardrail metrics for a plant."""

    plant_id: NonEmptyString
    intervention_rate_pct: Annotated[float, Field(ge=0, le=100)]
    drift_status: NonEmptyString
    nmae_pct: NonNegativeFloat | None = None


# Descriptive aliases for callers that use the domain terminology from the API.
Plant = PlantResponse
Measurement = MeasurementRecord
MeasurementBatchRequest = Annotated[list[MeasurementRecord], Field(min_length=1)]
MeasurementRequest = MeasurementBatchRequest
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
    "MeasurementBatchRequest",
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
