"""Solar-Grid AI pure physics and domain engine (Room 2)."""

from .config import PlantConfig, load_plant_config
from .features import (
    FEATURE_COLUMNS,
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
    "build_features",
    "make_target",
    "extract_features",
]
