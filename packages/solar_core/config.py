"""Pure configuration models and loaders for Solar-Grid AI (Room 2)."""

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Any, Union
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import yaml

__all__ = ["PlantConfig", "load_plant_config"]


_NUMERIC_CONFIG_FIELDS: tuple[str, ...] = (
    "lat",
    "lon",
    "elevation_m",
    "capacity_kwp",
    "inverter_ac_cap_kw",
    "tilt_deg",
    "azimuth_deg",
    "gamma_per_c",
    "ref_temp_c",
    "calibration_factor",
    "night_threshold_kw",
)


@dataclass(frozen=True, slots=True)
class PlantConfig:
    """Immutable plant configuration for DKASC Site 14 (dka_01)."""

    plant_id: str = "dka_01"
    lat: float = -23.7618
    lon: float = 133.8748
    elevation_m: float = 545.0
    tz: str = "Australia/Darwin"
    capacity_kwp: float = 5.4
    inverter_ac_cap_kw: float = 5.0
    tilt_deg: float = 20.0
    azimuth_deg: float = 0.0
    gamma_per_c: float = -0.004
    ref_temp_c: float = 25.0
    calibration_factor: float = 0.92
    night_threshold_kw: float = 0.1

    def __post_init__(self) -> None:
        """Enforce type, finiteness, timezone, and physical bounds on direct construction."""
        _validate_plant_bounds(self)


def _load_yaml_mapping(file_path: Path) -> dict[str, Any]:
    """Read and parse YAML configuration into a non-empty root mapping."""
    if not file_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {file_path}")
    try:
        content = file_path.read_text(encoding="utf-8")
        data: Any = yaml.safe_load(content)
    except yaml.YAMLError as exc:
        raise ValueError(f"Malformed YAML in {file_path}: {exc}") from exc

    if not data or not isinstance(data, dict):
        raise ValueError(f"Empty configuration or invalid dictionary mapping in {file_path}")
    return data


def _require_non_blank_str(mapping: dict[str, Any], key: str, section: str, file_path: Path) -> str:
    """Extract a mandatory non-blank string field from a YAML mapping."""
    if key not in mapping or mapping[key] is None:
        raise ValueError(f"Missing required key '{section}.{key}' in {file_path}")
    value = mapping[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{section}.{key}' must be a non-empty string in {file_path}")
    return value


def _require_finite_float(mapping: dict[str, Any], key: str, section: str, file_path: Path) -> float:
    """Extract a mandatory finite numeric field, rejecting booleans and non-finite floats."""
    if key not in mapping or mapping[key] is None:
        raise ValueError(f"Missing required key '{section}.{key}' in {file_path}")
    value = mapping[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            f"'{section}.{key}' must be numeric, got {type(value).__name__} in {file_path}"
        )
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"'{section}.{key}' must be finite, got {numeric} in {file_path}")
    return numeric


def _validate_timezone(tz: str) -> None:
    """Validate that tz resolves to an actual IANA timezone."""
    try:
        ZoneInfo(tz)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        raise ValueError(f"Invalid IANA timezone '{tz}': {exc}") from exc


def _require_valid_str_field(value: object, name: str) -> str:
    """Validate that a PlantConfig string field is a non-blank str."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string, got {value!r}")
    return value


def _require_valid_numeric_field(value: object, name: str) -> float:
    """Validate that a PlantConfig numeric field is a finite non-boolean int or float."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be numeric, got {type(value).__name__}")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"{name} must be finite, got {numeric}")
    return numeric


def _validate_location_bounds(config: PlantConfig) -> None:
    """Validate WGS84 coordinates, elevation, and IANA timezone invariants."""
    if not (-90.0 <= config.lat <= 90.0):
        raise ValueError(f"lat must be within [-90.0, 90.0], got {config.lat}")
    if not (-180.0 <= config.lon <= 180.0):
        raise ValueError(f"lon must be within [-180.0, 180.0], got {config.lon}")
    if config.elevation_m < -500.0:
        raise ValueError(f"elevation_m must be >= -500.0, got {config.elevation_m}")
    _validate_timezone(config.tz)


def _validate_plant_bounds(config: PlantConfig) -> None:
    """Enforce types, finiteness, and physical, geographic, and operational invariants on PlantConfig."""
    _require_valid_str_field(config.plant_id, "plant_id")
    _require_valid_str_field(config.tz, "tz")
    for field_name in _NUMERIC_CONFIG_FIELDS:
        _require_valid_numeric_field(getattr(config, field_name), field_name)

    _validate_location_bounds(config)

    if config.inverter_ac_cap_kw <= 0.0:
        raise ValueError(f"inverter_ac_cap_kw must be positive, got {config.inverter_ac_cap_kw}")
    if config.capacity_kwp <= config.inverter_ac_cap_kw:
        raise ValueError(
            f"capacity_kwp must be greater than inverter_ac_cap_kw, "
            f"got capacity={config.capacity_kwp}, inverter={config.inverter_ac_cap_kw}"
        )
    if not (0.0 <= config.tilt_deg <= 90.0):
        raise ValueError(f"tilt_deg must be within [0.0, 90.0], got {config.tilt_deg}")
    if not (0.0 <= config.azimuth_deg < 360.0):
        raise ValueError(f"azimuth_deg must be within [0.0, 360.0), got {config.azimuth_deg}")

    if config.gamma_per_c >= 0.0:
        raise ValueError(f"gamma_per_c must be negative, got {config.gamma_per_c}")
    if not (0.0 < config.calibration_factor <= 1.5):
        raise ValueError(
            f"calibration_factor must be within (0.0, 1.5], got {config.calibration_factor}"
        )
    if config.night_threshold_kw <= 0.0:
        raise ValueError(f"night_threshold_kw must be positive, got {config.night_threshold_kw}")


def load_plant_config(path: Union[str, Path]) -> PlantConfig:
    """Load, validate, and return immutable PlantConfig from YAML file."""
    file_path = Path(path)
    data = _load_yaml_mapping(file_path)

    for section in ("plant", "array", "physics"):
        if section not in data or not isinstance(data[section], dict):
            raise ValueError(f"Missing required section '{section}' in {file_path}")

    plant_data = data["plant"]
    array_data = data["array"]
    physics_data = data["physics"]

    location_data = plant_data.get("location")
    if not location_data or not isinstance(location_data, dict):
        raise ValueError(f"Missing required 'location' mapping in plant section of {file_path}")

    return PlantConfig(
        plant_id=_require_non_blank_str(plant_data, "id", "plant", file_path),
        lat=_require_finite_float(location_data, "lat", "plant.location", file_path),
        lon=_require_finite_float(location_data, "lon", "plant.location", file_path),
        elevation_m=_require_finite_float(location_data, "elevation_m", "plant.location", file_path),
        tz=_require_non_blank_str(location_data, "tz", "plant.location", file_path),
        capacity_kwp=_require_finite_float(array_data, "capacity_kwp", "array", file_path),
        inverter_ac_cap_kw=_require_finite_float(array_data, "inverter_ac_cap_kw", "array", file_path),
        tilt_deg=_require_finite_float(array_data, "tilt_deg", "array", file_path),
        azimuth_deg=_require_finite_float(array_data, "azimuth_deg", "array", file_path),
        gamma_per_c=_require_finite_float(physics_data, "gamma_per_c", "physics", file_path),
        ref_temp_c=_require_finite_float(physics_data, "ref_temp_c", "physics", file_path),
        calibration_factor=_require_finite_float(
            physics_data, "calibration_factor", "physics", file_path
        ),
        night_threshold_kw=_require_finite_float(
            physics_data, "night_threshold_kw", "physics", file_path
        ),
    )
