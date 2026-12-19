"""Pure physics-guided weather feature engineering and training target generation (Room 2)."""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd
import pvlib

from .config import PlantConfig
from .physics import (
    DEFAULT_NIGHT_THRESHOLD_KW,
    HORIZON_ZENITH_DEG,
    _ensure_utc_index,
    _validate_finite_float,
    _validate_numeric_series,
    calculate_clear_sky_poa,
    calculate_clear_sky_power,
    calculate_faiman_cell_temperature,
    calculate_solar_position,
    is_night,
)

FEATURE_COLUMNS: tuple[str, ...] = (
    "ghi_wm2",
    "dni_wm2",
    "dhi_wm2",
    "poa_clear_wm2",
    "clear_sky_pu",
    "kc",
    "cloud_cover",
    "temp_air_c",
    "temp_module_c",
    "wind_ms",
    "solar_elevation",
    "solar_azimuth",
    "hour_sin",
    "hour_cos",
    "doy_sin",
    "doy_cos",
)

MONOTONE_CONSTRAINTS: tuple[int, ...] = (
    1,
    1,
    0,
    0,
    0,
    1,
    -1,
    -1,
    -1,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
)

HOURLY_LABEL_TO_CENTER: pd.Timedelta = pd.Timedelta(minutes=30)
MAX_RATIO_CLIP: float = 1.25
MAX_SOILING_LOSS_PCT: float = 100.0
PERCENT_TO_FRACTION_DIVISOR: float = 100.0
MAX_KC_CLIP: float = 1.2
MIN_CLEAR_SKY_GHI_WM2: float = 10.0
MIN_CLOUD_COVER_PCT: float = 0.0
MAX_CLOUD_COVER_PCT: float = 100.0
HOURS_PER_DAY: float = 24.0
DAYS_PER_YEAR: float = 365.25
SECONDS_PER_MINUTE: float = 60.0
SECONDS_PER_HOUR: float = 3600.0
FULL_CIRCLE_RAD: float = 2.0 * float(np.pi)

_ALIASES: dict[str, tuple[str, ...]] = {
    "cloud_cover": ("cloud_cover_pct", "cloud_cover"),
    "temp_air_c": ("temp_ambient_c", "temp_air_c"),
    "wind_ms": ("wind_speed_ms", "wind_ms", "wind_speed_10m"),
}

__all__ = [
    "FEATURE_COLUMNS",
    "MONOTONE_CONSTRAINTS",
    "HOURLY_LABEL_TO_CENTER",
    "build_features",
    "make_target",
    "extract_features",
]


def _parse_single_aware_timestamp(raw_ts: object) -> pd.Timestamp:
    """Parse one non-numeric value into a UTC Timestamp, rejecting naive inputs."""
    if pd.isna(raw_ts):
        raise ValueError("weather timestamps must not contain NaT or missing values")
    if isinstance(raw_ts, (bool, np.bool_, int, float, np.integer, np.floating)):
        raise ValueError(f"weather timestamps must be datetime strings or timestamps, got {type(raw_ts).__name__}")
    try:
        parsed_ts = pd.Timestamp(raw_ts)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"invalid weather timestamp {raw_ts!r}: {exc}") from exc
    if pd.isna(parsed_ts) or parsed_ts.tzinfo is None:
        raise ValueError("weather timestamps must be timezone-aware")
    return parsed_ts.tz_convert("UTC")


def _extract_utc_index(weather_df: pd.DataFrame) -> pd.DatetimeIndex:
    """Extract and validate a UTC DatetimeIndex from ``ts_utc`` column or DataFrame index.

    Parameters
    ----------
    weather_df : pd.DataFrame
        Input weather DataFrame carrying either a timezone-aware ``ts_utc`` column
        or a timezone-aware ``DatetimeIndex``.

    Returns
    -------
    pd.DatetimeIndex
        Non-empty UTC-normalized ``DatetimeIndex``.

    Raises
    ------
    ValueError
        If timestamps are missing, naive, contain ``NaT``, or fail parsing.
    """
    if "ts_utc" not in weather_df.columns:
        return _ensure_utc_index(weather_df.index)

    ts_col = weather_df["ts_utc"]
    if len(ts_col) == 0:
        raise ValueError("weather_df must not be empty")
    if isinstance(ts_col.dtype, pd.DatetimeTZDtype):
        if ts_col.isna().any():
            raise ValueError("weather timestamps must not contain NaT values")
        return pd.DatetimeIndex(ts_col).tz_convert("UTC")
    if pd.api.types.is_datetime64_any_dtype(ts_col):
        raise ValueError("weather timestamps must be timezone-aware")
    if pd.api.types.is_timedelta64_dtype(ts_col):
        raise ValueError(f"weather timestamps must be datetime values, got {ts_col.dtype}")

    parsed_utc = [_parse_single_aware_timestamp(raw_ts) for raw_ts in ts_col.tolist()]
    return pd.DatetimeIndex(parsed_utc, name="ts_utc")


def _validate_numeric_column(
    series: pd.Series,
    name: str,
    index: pd.DatetimeIndex,
    *,
    non_negative: bool = False,
    min_value: Optional[float] = None,
    max_value: Optional[float] = None,
) -> pd.Series:
    """Validate a weather column's dtype, finiteness, and physical bounds.

    Parameters
    ----------
    series : pd.Series
        Raw column Series from caller DataFrame.
    name : str
        Canonical or alias column name for error messages.
    index : pd.DatetimeIndex
        UTC index to align the returned Series onto.
    non_negative : bool, default False
        When True, reject any element ``< 0.0``.
    min_value : Optional[float], default None
        Optional inclusive lower bound.
    max_value : Optional[float], default None
        Optional inclusive upper bound.

    Returns
    -------
    pd.Series
        Validated ``float64`` Series indexed by ``index``.
    """
    validated = _validate_numeric_series(series, name, non_negative=non_negative)
    numeric_array = validated.to_numpy(dtype="float64")
    if min_value is not None and (numeric_array < min_value).any():
        raise ValueError(f"weather column '{name}' must be >= {min_value}")
    if max_value is not None and (numeric_array > max_value).any():
        raise ValueError(f"weather column '{name}' must be <= {max_value}")
    return pd.Series(numeric_array, index=index, dtype="float64", name=name)


def _resolve_alias_column(
    weather_df: pd.DataFrame,
    canonical_name: str,
    index: pd.DatetimeIndex,
    *,
    non_negative: bool = False,
    min_value: Optional[float] = None,
    max_value: Optional[float] = None,
) -> pd.Series:
    """Resolve and validate canonical/aliased weather columns without mutating input."""
    candidates = _ALIASES[canonical_name]
    present = [col for col in candidates if col in weather_df.columns]
    if not present:
        raise ValueError(
            f"weather_df is missing '{canonical_name}' (accepted aliases: {list(candidates)})"
        )

    validated_aliases = [
        _validate_numeric_column(
            weather_df[col],
            col,
            index,
            non_negative=non_negative,
            min_value=min_value,
            max_value=max_value,
        )
        for col in present
    ]
    primary = validated_aliases[0]
    for alternate in validated_aliases[1:]:
        if not np.array_equal(primary.to_numpy(), alternate.to_numpy()):
            raise ValueError(
                f"conflicting values supplied for aliases of '{canonical_name}': {present}"
            )
    return primary.rename(canonical_name)


def _calculate_forecast_poa(
    solar_position: pd.DataFrame,
    ghi_wm2: pd.Series,
    dni_wm2: pd.Series,
    dhi_wm2: pd.Series,
    config: PlantConfig,
) -> pd.Series:
    """Transpose forecast GHI/DNI/DHI irradiance onto the array plane and clamp night to 0.0."""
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
    poa = poa.where(solar_position["apparent_zenith"] < HORIZON_ZENITH_DEG, 0.0)
    if not np.isfinite(poa.to_numpy()).all():
        raise ValueError("calculated forecast POA contains NaN or Inf values")
    return pd.Series(poa.to_numpy(), index=solar_position.index, dtype="float64", name="poa_wm2")


def _compute_cyclical_encodings(times_utc: pd.DatetimeIndex) -> dict[str, np.ndarray]:
    """Compute UTC fractional-hour and day-of-year sine/cosine cyclical features."""
    fractional_hour = (
        times_utc.hour.to_numpy(dtype="float64")
        + times_utc.minute.to_numpy(dtype="float64") / SECONDS_PER_MINUTE
        + times_utc.second.to_numpy(dtype="float64") / SECONDS_PER_HOUR
    )
    hour_angle = FULL_CIRCLE_RAD * (fractional_hour / HOURS_PER_DAY)
    doy_angle = FULL_CIRCLE_RAD * (times_utc.day_of_year.to_numpy(dtype="float64") / DAYS_PER_YEAR)
    return {
        "hour_sin": np.sin(hour_angle),
        "hour_cos": np.cos(hour_angle),
        "doy_sin": np.sin(doy_angle),
        "doy_cos": np.cos(doy_angle),
    }


def _require_irradiance_series(
    weather_df: pd.DataFrame,
    column_name: str,
    times_utc: pd.DatetimeIndex,
) -> pd.Series:
    """Require presence and non-negative numeric validity for an irradiance column."""
    if column_name not in weather_df.columns:
        raise ValueError(f"weather_df is missing required column '{column_name}'")
    return _validate_numeric_column(weather_df[column_name], column_name, times_utc, non_negative=True)


def _compute_kc(
    times_utc: pd.DatetimeIndex,
    config: PlantConfig,
    solpos: pd.DataFrame,
    ghi: pd.Series,
    night: pd.Series,
) -> np.ndarray:
    """Compute bounded clearness index kc, safely zeroed at night or low clear-sky GHI."""
    location = pvlib.location.Location(config.lat, config.lon, tz="UTC", altitude=config.elevation_m)
    clear_sky_ghi = (
        location.get_clearsky(times_utc, model="ineichen", solar_position=solpos)["ghi"]
        .to_numpy(dtype="float64")
    )
    day_clear_ghi = (clear_sky_ghi > MIN_CLEAR_SKY_GHI_WM2) & (~night.to_numpy())
    kc_raw = np.divide(
        ghi.to_numpy(),
        clear_sky_ghi,
        out=np.zeros(len(times_utc), dtype="float64"),
        where=day_clear_ghi,
    )
    return np.where(day_clear_ghi, np.clip(kc_raw, 0.0, MAX_KC_CLIP), 0.0)


def _validate_geometry_offset(geometry_offset: object) -> pd.Timedelta:
    """Validate that ``geometry_offset`` is a non-NA pandas Timedelta."""
    if isinstance(geometry_offset, (bool, np.bool_)) or not isinstance(geometry_offset, pd.Timedelta):
        raise ValueError(
            f"geometry_offset must be a pandas Timedelta, got {type(geometry_offset).__name__}"
        )
    if pd.isna(geometry_offset):
        raise ValueError("geometry_offset must not be NaT")
    return geometry_offset


def _validate_soiling_loss_series(
    soiling_loss_pct: Optional[pd.Series],
    expected_index: pd.Index,
) -> Optional[pd.Series]:
    """Validate optional soiling loss percentages strictly within [0.0, 100.0)."""
    if soiling_loss_pct is None:
        return None
    validated = _validate_numeric_series(
        soiling_loss_pct,
        "soiling_loss_pct",
        expected_index=expected_index,
        non_negative=True,
    )
    if (validated.to_numpy(dtype="float64") >= MAX_SOILING_LOSS_PCT).any():
        raise ValueError(f"soiling_loss_pct must be < {MAX_SOILING_LOSS_PCT}")
    return validated


def _extract_validated_weather(
    weather_df: pd.DataFrame,
    times_utc: pd.DatetimeIndex,
    geometry_times_utc: pd.DatetimeIndex,
) -> dict[str, pd.Series]:
    """Extract and validate canonical and aliased weather series without mutating caller data."""
    return {
        "ghi": _require_irradiance_series(weather_df, "ghi_wm2", geometry_times_utc),
        "dni": _require_irradiance_series(weather_df, "dni_wm2", geometry_times_utc),
        "dhi": _require_irradiance_series(weather_df, "dhi_wm2", geometry_times_utc),
        "cloud": _resolve_alias_column(
            weather_df,
            "cloud_cover",
            times_utc,
            min_value=MIN_CLOUD_COVER_PCT,
            max_value=MAX_CLOUD_COVER_PCT,
        ),
        "temp_air": _resolve_alias_column(weather_df, "temp_air_c", geometry_times_utc),
        "wind": _resolve_alias_column(weather_df, "wind_ms", geometry_times_utc, non_negative=True),
    }


def build_features(
    weather_df: pd.DataFrame,
    config: PlantConfig,
    *,
    geometry_offset: pd.Timedelta = HOURLY_LABEL_TO_CENTER,
) -> pd.DataFrame:
    """Build the locked 16-column PGML feature matrix from weather inputs.

    By default (``geometry_offset=HOURLY_LABEL_TO_CENTER``, 30 minutes), solar
    geometry and clear-sky physics are evaluated at the midpoint ``ts_utc - offset``
    to match right-labeled preceding-hour aggregations, while keeping output
    timestamps and cyclical encodings anchored to ``ts_utc``.

    Parameters
    ----------
    weather_df : pd.DataFrame
        Hourly weather forecast or historical weather DataFrame with either a
        timezone-aware ``ts_utc`` column or ``DatetimeIndex``, irradiance columns
        (``ghi_wm2``, ``dni_wm2``, ``dhi_wm2``), and weather aliases for
        ``cloud_cover``, ``temp_air_c``, and ``wind_ms``.
    config : PlantConfig
        Immutable plant configuration.
    geometry_offset : pd.Timedelta, default HOURLY_LABEL_TO_CENTER
        Backward shift applied when computing instantaneous solar geometry and
        clear-sky irradiance/power (``pd.Timedelta(0)`` uses label timestamps directly).

    Returns
    -------
    pd.DataFrame
        ``float64`` DataFrame indexed in UTC with columns ordered exactly as
        ``FEATURE_COLUMNS``.

    Raises
    ------
    TypeError
        If ``weather_df`` is not a ``DataFrame`` or ``config`` is not a ``PlantConfig``.
    ValueError
        If input columns, timestamps, numeric dtypes, ``geometry_offset``, or
        physical bounds are invalid.
    """
    if not isinstance(weather_df, pd.DataFrame):
        raise TypeError(f"weather_df must be a pandas DataFrame, got {type(weather_df).__name__}")
    if not isinstance(config, PlantConfig):
        raise TypeError(f"config must be a PlantConfig, got {type(config).__name__}")
    _validate_finite_float(config.capacity_kwp, "config.capacity_kwp", strictly_positive=True)
    offset = _validate_geometry_offset(geometry_offset)
    if weather_df.empty:
        raise ValueError("weather_df must not be empty")

    times_utc = _extract_utc_index(weather_df)
    geometry_times_utc = times_utc - offset
    weather = _extract_validated_weather(weather_df, times_utc, geometry_times_utc)

    solpos = calculate_solar_position(geometry_times_utc, config)
    poa_forecast = _calculate_forecast_poa(
        solpos, weather["ghi"], weather["dni"], weather["dhi"], config
    )
    temp_module_c = calculate_faiman_cell_temperature(
        poa_forecast, weather["temp_air"], weather["wind"]
    )
    poa_clear_wm2 = calculate_clear_sky_poa(geometry_times_utc, config)
    clear_temp = calculate_faiman_cell_temperature(
        poa_clear_wm2, weather["temp_air"], weather["wind"]
    )
    clear_sky_kw = calculate_clear_sky_power(geometry_times_utc, config, cell_temp_c=clear_temp)
    night = is_night(
        clear_sky_kw,
        threshold_kw=config.night_threshold_kw,
        apparent_zenith_deg=solpos["apparent_zenith"],
    )
    kc = _compute_kc(geometry_times_utc, config, solpos, weather["ghi"], night)
    clear_sky_pu = np.where(
        night.to_numpy(),
        0.0,
        np.clip(clear_sky_kw.to_numpy() / config.capacity_kwp, 0.0, None),
    )

    cyclical = _compute_cyclical_encodings(times_utc)
    feature_matrix = pd.DataFrame(
        {
            "ghi_wm2": weather["ghi"].to_numpy(),
            "dni_wm2": weather["dni"].to_numpy(),
            "dhi_wm2": weather["dhi"].to_numpy(),
            "poa_clear_wm2": poa_clear_wm2.to_numpy(),
            "clear_sky_pu": clear_sky_pu,
            "kc": kc,
            "cloud_cover": weather["cloud"].to_numpy(),
            "temp_air_c": weather["temp_air"].to_numpy(),
            "temp_module_c": temp_module_c.to_numpy(),
            "wind_ms": weather["wind"].to_numpy(),
            "solar_elevation": solpos["apparent_elevation"].to_numpy(),
            "solar_azimuth": solpos["azimuth"].to_numpy(),
            **cyclical,
        },
        index=times_utc,
    ).loc[:, list(FEATURE_COLUMNS)].astype("float64")

    if not np.isfinite(feature_matrix.to_numpy()).all():
        raise ValueError("feature matrix contains NaN or Inf values")
    return feature_matrix


def make_target(
    actual_power_kw: pd.Series,
    clear_sky_kw: pd.Series,
    *,
    night_threshold_kw: float = DEFAULT_NIGHT_THRESHOLD_KW,
    apparent_zenith_deg: Optional[pd.Series] = None,
    soiling_loss_pct: Optional[pd.Series] = None,
) -> pd.DataFrame:
    """Compute daytime clear-sky target ratio ``r`` and sample weights for training.

    Parameters
    ----------
    actual_power_kw : pd.Series
        Measured AC output power in kW.
    clear_sky_kw : pd.Series
        Calibrated, temperature-derated clear-sky AC ceiling in kW.
    night_threshold_kw : float, default 0.1
        Minimum clear-sky power threshold separating daytime training samples from night.
    apparent_zenith_deg : Optional[pd.Series], default None
        Optional apparent solar zenith angles in degrees for horizon night masking.
    soiling_loss_pct : Optional[pd.Series], default None
        Optional daily soiling loss percentages in ``[0.0, 100.0)`` used to normalize
        historical measured power to a clean target ratio so ``forecast_job`` does not
        double-count soiling.

    Returns
    -------
    pd.DataFrame
        Daytime-only ``float64`` DataFrame with columns ``['target_ratio', 'sample_weight']``
        where ``target_ratio = clip(actual_power_kw / (clear_sky_kw * cleanliness), 0.0, 1.25)``
        (with ``cleanliness = 1.0 - soiling_loss_pct / 100.0`` when supplied, else ``1.0``) and
        ``sample_weight = clear_sky_kw ** 2`` so minimizing weighted ratio MSE equals
        power-space MSE (``ΔP^2 = clear_sky_kw^2 * (r - r_hat)^2``). Returns an empty
        ``float64`` DataFrame with the same columns when all rows are classified as night.

    Raises
    ------
    ValueError
        If inputs contain non-numeric/boolean/non-finite values, mismatched indices,
        invalid ``night_threshold_kw``, or ``soiling_loss_pct`` outside ``[0.0, 100.0)``.
    """
    threshold_clean = _validate_finite_float(
        night_threshold_kw, "night_threshold_kw", non_negative=True
    )
    clear_clean = _validate_numeric_series(clear_sky_kw, "clear_sky_kw", non_negative=True)
    actual_clean = _validate_numeric_series(
        actual_power_kw, "actual_power_kw", expected_index=clear_clean.index
    )
    soiling_clean = _validate_soiling_loss_series(soiling_loss_pct, clear_clean.index)
    night_mask = is_night(
        clear_clean,
        threshold_kw=threshold_clean,
        apparent_zenith_deg=apparent_zenith_deg,
    )
    day_mask = (~night_mask) & (clear_clean > 0.0)

    if not day_mask.any():
        return pd.DataFrame(
            {
                "target_ratio": pd.Series(dtype="float64"),
                "sample_weight": pd.Series(dtype="float64"),
            },
            index=clear_clean.index[day_mask],
        )

    actual_day = actual_clean.loc[day_mask].to_numpy(dtype="float64")
    clear_day = clear_clean.loc[day_mask].to_numpy(dtype="float64")
    if soiling_clean is None:
        effective_clear_day = clear_day
    else:
        soiling_day = soiling_clean.loc[day_mask].to_numpy(dtype="float64")
        cleanliness = 1.0 - (soiling_day / PERCENT_TO_FRACTION_DIVISOR)
        effective_clear_day = clear_day * cleanliness

    target_ratio = np.clip(actual_day / effective_clear_day, 0.0, MAX_RATIO_CLIP)
    sample_weight = clear_day ** 2
    return pd.DataFrame(
        {"target_ratio": target_ratio, "sample_weight": sample_weight},
        index=clear_clean.index[day_mask],
    ).astype("float64")


def extract_features(
    telemetry_df: pd.DataFrame,
    config: Optional[PlantConfig] = None,
    *,
    geometry_offset: pd.Timedelta = HOURLY_LABEL_TO_CENTER,
) -> pd.DataFrame:
    """Backward-compatible wrapper calling ``build_features`` with default Site 14 config."""
    return build_features(
        telemetry_df,
        config if config is not None else PlantConfig(),
        geometry_offset=geometry_offset,
    )
