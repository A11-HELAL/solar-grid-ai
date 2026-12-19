"""Solar-Grid AI pure physics and domain engine (Room 2)."""

from .config import PlantConfig, load_plant_config
from .features import (
    FEATURE_COLUMNS,
    HOURLY_LABEL_TO_CENTER,
    MONOTONE_CONSTRAINTS,
    build_features,
    extract_features,
    make_target,
)
from .physics import (
    calculate_clear_sky_poa,
    calculate_clear_sky_power,
    calculate_faiman_cell_temperature,
    calculate_solar_position,
    is_night,
)
from .validator import (
    CLEAR_SKY_ENHANCEMENT_FACTOR,
    DRIFT_CRITICAL_RATE,
    DRIFT_WARNING_RATE,
    NIGHT_NOISE_THRESHOLD_KW,
    RULE_H1_NAN_OR_INF,
    RULE_H2_NIGHT_ZERO,
    RULE_H3_NEGATIVE_CLIP,
    RULE_H4_CLEAR_SKY_CAP,
    RULE_H5_CAPACITY_CAP,
    RULE_NONE,
    RULE_S1_LOW_CLEAR_DAY_WARN,
    S1_MAX_CLOUD_COVER_PCT,
    S1_MIN_CLEAR_SKY_PU,
    S1_MIN_RATIO_OF_CLEAR_SKY,
    GuardrailResult,
    apply_guardrails,
    summarize_guardrail_health,
    validate_forecast_series,
)

CORE_VERSION = "1.1.0"
__version__ = CORE_VERSION

__all__ = [
    "CORE_VERSION",
    "__version__",
    "PlantConfig",
    "load_plant_config",
    "calculate_solar_position",
    "calculate_clear_sky_poa",
    "calculate_faiman_cell_temperature",
    "calculate_clear_sky_power",
    "is_night",
    "FEATURE_COLUMNS",
    "MONOTONE_CONSTRAINTS",
    "HOURLY_LABEL_TO_CENTER",
    "build_features",
    "make_target",
    "extract_features",
    "RULE_NONE",
    "RULE_H1_NAN_OR_INF",
    "RULE_H2_NIGHT_ZERO",
    "RULE_H3_NEGATIVE_CLIP",
    "RULE_H4_CLEAR_SKY_CAP",
    "RULE_H5_CAPACITY_CAP",
    "RULE_S1_LOW_CLEAR_DAY_WARN",
    "NIGHT_NOISE_THRESHOLD_KW",
    "CLEAR_SKY_ENHANCEMENT_FACTOR",
    "S1_MIN_CLEAR_SKY_PU",
    "S1_MAX_CLOUD_COVER_PCT",
    "S1_MIN_RATIO_OF_CLEAR_SKY",
    "DRIFT_WARNING_RATE",
    "DRIFT_CRITICAL_RATE",
    "GuardrailResult",
    "apply_guardrails",
    "validate_forecast_series",
    "summarize_guardrail_health",
]
