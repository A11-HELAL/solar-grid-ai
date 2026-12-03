"""Pure weather feature engineering for Solar-Grid AI model inputs."""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd
import pvlib

from .config import PlantConfig
from .physics import (
    calculate_clear_sky_poa,
    calculate_clear_sky_power,
    calculate_faiman_cell_temperature,
    calculate_solar_position,
    is_night,
)

FEATURE_COLUMNS: tuple[str, ...] = (
    "ghi_wm2", "dni_wm2", "dhi_wm2", "poa_clear_wm2", "clear_sky_kw", "kc",
    "cloud_cover", "temp_air_c", "temp_module_c", "wind_ms", "solar_elevation",
    "solar_azimuth", "hour_sin", "hour_cos", "doy_sin", "doy_cos",
)

_ALIASES: dict[str, tuple[str, ...]] = {
    "cloud_cover": ("cloud_cover_pct", "cloud_cover"),
    "temp_air_c": ("temp_ambient_c", "temp_air_c"),
    "wind_ms": ("wind_speed_ms", "wind_ms", "wind_speed_10m"),
}


def _weather_index(weather_df: pd.DataFrame) -> pd.DatetimeIndex:
    if "ts_utc" in weather_df.columns:
        parsed = pd.to_datetime(weather_df["ts_utc"], errors="coerce")
        if parsed.isna().any():
            raise ValueError("weather timestamps must not contain NaT or invalid values")
        if parsed.dt.tz is None:
            raise ValueError("weather timestamps must be timezone-aware")
        raw_index = parsed.dt.tz_convert("UTC")
    elif isinstance(weather_df.index, pd.DatetimeIndex):
        if weather_df.index.tz is None:
            raise ValueError("weather timestamps must be timezone-aware")
        raw_index = weather_df.index.tz_convert("UTC")
    else:
        raise ValueError("weather_df must contain a timezone-aware 'ts_utc' column or DatetimeIndex")
    if raw_index.isna().any():
        raise ValueError("weather timestamps must not contain NaT or invalid values")
    return pd.DatetimeIndex(raw_index)


def _column_or_alias(weather_df: pd.DataFrame, name: str) -> pd.Series:
    candidates = _ALIASES[name]
    present = [column for column in candidates if column in weather_df.columns]
    if not present:
        raise ValueError(f"weather_df is missing '{name}' (accepted aliases: {list(candidates)})")
    selected = weather_df[present[0]]
    for other_name in present[1:]:
        if not selected.equals(weather_df[other_name]):
            raise ValueError(f"conflicting values supplied for aliases of '{name}': {present}")
    return selected


def _numeric_column(weather_df: pd.DataFrame, name: str, *, non_negative: bool = False) -> pd.Series:
    if name not in weather_df.columns:
        raise ValueError(f"weather_df is missing required column '{name}'")
    values = pd.to_numeric(weather_df[name], errors="coerce").to_numpy(dtype="float64")
    if not np.isfinite(values).all():
        raise ValueError(f"weather column '{name}' must contain only finite numeric values")
    if non_negative and (values < 0.0).any():
        raise ValueError(f"weather column '{name}' must be non-negative")
    return pd.Series(values, index=weather_df.index, dtype="float64", name=name)


def _as_series(values: pd.Series, index: pd.DatetimeIndex, name: str) -> pd.Series:
    return pd.Series(values.to_numpy(dtype="float64"), index=index, dtype="float64", name=name)


def _forecast_poa(
    solar_position: pd.DataFrame,
    ghi_wm2: pd.Series,
    dni_wm2: pd.Series,
    dhi_wm2: pd.Series,
    config: PlantConfig,
) -> pd.Series:
    transposed = pvlib.irradiance.get_total_irradiance(
        surface_tilt=config.tilt_deg,
        surface_azimuth=config.azimuth_deg,
        solar_zenith=solar_position["apparent_zenith"],
        solar_azimuth=solar_position["azimuth"],
        dni=dni_wm2,
        ghi=ghi_wm2,
        dhi=dhi_wm2,
    )
    poa = transposed["poa_global"].astype("float64").clip(lower=0.0)
    poa = poa.where(solar_position["apparent_zenith"] < 90.0, 0.0)
    if not np.isfinite(poa.to_numpy()).all():
        raise ValueError("calculated forecast POA contains NaN or Inf values")
    return pd.Series(poa.to_numpy(), index=solar_position.index, dtype="float64", name="poa_wm2")


def build_features(weather_df: pd.DataFrame, config: PlantConfig) -> pd.DataFrame:
    """Build the locked 16-column model feature matrix from weather data."""
    if not isinstance(weather_df, pd.DataFrame):
        raise TypeError(f"weather_df must be a pandas DataFrame, got {type(weather_df).__name__}")
    if not isinstance(config, PlantConfig):
        raise TypeError(f"config must be a PlantConfig, got {type(config).__name__}")
    if weather_df.empty:
        raise ValueError("weather_df must not be empty")

    index = _weather_index(weather_df)
    ghi = _as_series(_numeric_column(weather_df, "ghi_wm2", non_negative=True), index, "ghi_wm2")
    dni = _as_series(_numeric_column(weather_df, "dni_wm2", non_negative=True), index, "dni_wm2")
    dhi = _as_series(_numeric_column(weather_df, "dhi_wm2", non_negative=True), index, "dhi_wm2")
    cloud = _as_series(pd.to_numeric(_column_or_alias(weather_df, "cloud_cover"), errors="coerce"), index, "cloud_cover")
    temp_air = _as_series(pd.to_numeric(_column_or_alias(weather_df, "temp_air_c"), errors="coerce"), index, "temp_air_c")
    wind = _as_series(pd.to_numeric(_column_or_alias(weather_df, "wind_ms"), errors="coerce"), index, "wind_ms")

    for name, values in {"cloud_cover": cloud, "temp_air_c": temp_air, "wind_ms": wind}.items():
        numeric_values = values.to_numpy(dtype="float64")
        if not np.isfinite(numeric_values).all():
            raise ValueError(f"weather column '{name}' must contain only finite numeric values")
        if name == "cloud_cover" and ((numeric_values < 0.0) | (numeric_values > 100.0)).any():
            raise ValueError("weather column 'cloud_cover' must be between 0 and 100")
        if name == "wind_ms" and (numeric_values < 0.0).any():
            raise ValueError("weather column 'wind_ms' must be non-negative")

    solar_position = calculate_solar_position(index, config)
    poa_forecast = _forecast_poa(solar_position, ghi, dni, dhi, config)
    temp_module = calculate_faiman_cell_temperature(poa_forecast, temp_air, wind)
    poa_clear = calculate_clear_sky_poa(index, config)
    clear_temp = calculate_faiman_cell_temperature(poa_clear, temp_air, wind)
    clear_sky_power = calculate_clear_sky_power(index, config, cell_temp_c=clear_temp)
    night = is_night(clear_sky_power, config.night_threshold_kw, solar_position["apparent_zenith"])

    location = pvlib.location.Location(config.lat, config.lon, tz="UTC", altitude=config.elevation_m)
    clear_sky = location.get_clearsky(index, model="ineichen", solar_position=solar_position)
    clear_sky_ghi = clear_sky["ghi"].to_numpy(dtype="float64")
    ghi_values = ghi.to_numpy()
    kc_values = np.divide(ghi_values, clear_sky_ghi, out=np.zeros(len(index)), where=clear_sky_ghi > 0.0)
    kc = np.clip(kc_values, 0.0, 1.2)
    kc = np.where(night.to_numpy(), 0.0, kc)

    hour_angle = 2.0 * np.pi * index.hour.to_numpy() / 24.0
    doy_angle = 2.0 * np.pi * index.day_of_year.to_numpy() / 365.25
    result = pd.DataFrame({
        "ghi_wm2": ghi.to_numpy(), "dni_wm2": dni.to_numpy(), "dhi_wm2": dhi.to_numpy(),
        "poa_clear_wm2": poa_clear.to_numpy(), "clear_sky_kw": clear_sky_power.to_numpy(),
        "kc": kc, "cloud_cover": cloud.to_numpy(), "temp_air_c": temp_air.to_numpy(),
        "temp_module_c": temp_module.to_numpy(), "wind_ms": wind.to_numpy(),
        "solar_elevation": solar_position["apparent_elevation"].to_numpy(),
        "solar_azimuth": solar_position["azimuth"].to_numpy(),
        "hour_sin": np.sin(hour_angle), "hour_cos": np.cos(hour_angle),
        "doy_sin": np.sin(doy_angle), "doy_cos": np.cos(doy_angle),
    }, index=index).loc[:, FEATURE_COLUMNS].astype("float64")
    if not np.isfinite(result.to_numpy()).all():
        raise ValueError("feature matrix contains NaN or Inf values")
    return result


def extract_features(telemetry_df: pd.DataFrame, config: Optional[PlantConfig] = None) -> pd.DataFrame:
    """Backward-compatible wrapper using default DKA configuration when omitted."""
    return build_features(telemetry_df, config or PlantConfig())


__all__ = ["FEATURE_COLUMNS", "build_features", "extract_features"]
