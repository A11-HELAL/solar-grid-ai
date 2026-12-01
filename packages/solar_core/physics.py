"""Pure physics functions: solar position, clear-sky irradiance, Faiman thermal model, and night masking."""

from numbers import Real
from typing import Optional

import numpy as np
import pandas as pd
import pvlib

from .config import PlantConfig

STC_IRRADIANCE_WM2: float = 1000.0
HORIZON_ZENITH_DEG: float = 90.0
DEFAULT_FAIMAN_U0: float = 25.0
DEFAULT_FAIMAN_U1: float = 6.84
DEFAULT_NIGHT_THRESHOLD_KW: float = 0.1
MIN_LAT_DEG: float = -90.0
MAX_LAT_DEG: float = 90.0
MIN_LON_DEG: float = -180.0
MAX_LON_DEG: float = 180.0
MIN_ELEVATION_M: float = -500.0
MAX_TILT_DEG: float = 90.0
MAX_AZIMUTH_DEG: float = 360.0
MAX_CALIBRATION_FACTOR: float = 1.5
SOLAR_POSITION_COLUMNS: tuple[str, ...] = (
    "apparent_zenith",
    "zenith",
    "apparent_elevation",
    "elevation",
    "azimuth",
)

__all__ = [
    "STC_IRRADIANCE_WM2",
    "HORIZON_ZENITH_DEG",
    "DEFAULT_FAIMAN_U0",
    "DEFAULT_FAIMAN_U1",
    "DEFAULT_NIGHT_THRESHOLD_KW",
    "calculate_solar_position",
    "calculate_clear_sky_poa",
    "calculate_faiman_cell_temperature",
    "calculate_clear_sky_power",
    "is_night",
    "compute_solar_position",
    "compute_clear_sky_power",
]


def _ensure_utc_index(times: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Validate a non-empty timezone-aware DatetimeIndex and convert it to UTC.

    Parameters
    ----------
    times : pd.DatetimeIndex
        Input timestamp index. Must be timezone-aware and non-empty.

    Returns
    -------
    pd.DatetimeIndex
        Timestamps normalized to UTC.

    Raises
    ------
    ValueError
        If ``times`` is not a ``DatetimeIndex``, is empty, contains ``NaT``,
        or is timezone-naive.
    """
    if not isinstance(times, pd.DatetimeIndex):
        raise ValueError(f"times must be a pandas DatetimeIndex, got {type(times).__name__}")
    if len(times) == 0:
        raise ValueError("times must not be empty")
    if times.tz is None:
        raise ValueError("times must be timezone-aware (tz must not be None)")
    if times.isna().any():
        raise ValueError("times must not contain NaT values")
    return times.tz_convert("UTC")


def _validate_finite_float(
    value: float,
    name: str,
    *,
    strictly_positive: bool = False,
    non_negative: bool = False,
) -> float:
    """Validate that a scalar argument is a finite real number within bounds.

    Parameters
    ----------
    value : float
        Scalar value to validate.
    name : str
        Parameter name for error context.
    strictly_positive : bool, default False
        When True, require ``value > 0.0``.
    non_negative : bool, default False
        When True, require ``value >= 0.0``.

    Returns
    -------
    float
        Validated finite float scalar.

    Raises
    ------
    ValueError
        If ``value`` is boolean, non-real, non-finite, or violates sign bounds.
    """
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite real number, got {type(value).__name__}")

    numeric_value = float(value)
    if not np.isfinite(numeric_value):
        raise ValueError(f"{name} must be finite, got {value}")
    if strictly_positive and numeric_value <= 0.0:
        raise ValueError(f"{name} must be strictly positive (> 0), got {numeric_value}")
    if non_negative and numeric_value < 0.0:
        raise ValueError(f"{name} must be non-negative (>= 0), got {numeric_value}")
    return numeric_value


def _align_series_index(
    series: pd.Series,
    name: str,
    expected_index: pd.Index,
) -> pd.Index:
    """Verify index equality, normalizing tz-aware DatetimeIndex instants to UTC."""
    series_index = series.index
    if (
        isinstance(series_index, pd.DatetimeIndex)
        and series_index.tz is not None
        and isinstance(expected_index, pd.DatetimeIndex)
        and expected_index.tz is not None
    ):
        series_utc = series_index.tz_convert("UTC")
        expected_utc = expected_index.tz_convert("UTC")
        if not series_utc.equals(expected_utc):
            raise ValueError(f"{name} index does not match expected index")
        # Return expected_index so downstream pandas arithmetic never fails on tz differences.
        return expected_index

    if not series_index.equals(expected_index):
        raise ValueError(f"{name} index does not match expected index")
    return series_index


def _validate_numeric_series(
    series: pd.Series,
    name: str,
    *,
    expected_index: Optional[pd.Index] = None,
    non_negative: bool = False,
) -> pd.Series:
    """Validate that a pandas Series is non-empty, numeric, finite, and index-aligned.

    Parameters
    ----------
    series : pd.Series
        Input series to validate.
    name : str
        Series name for error context.
    expected_index : Optional[pd.Index], default None
        Optional index to match against ``series.index``.
    non_negative : bool, default False
        When True, reject any element strictly less than ``0.0``.

    Returns
    -------
    pd.Series
        Validated ``float64`` Series.

    Raises
    ------
    ValueError
        If ``series`` is not a Series, is empty, has boolean/non-numeric dtype,
        mismatches ``expected_index``, contains NaN/Inf, or violates ``non_negative``.
    """
    if not isinstance(series, pd.Series):
        raise ValueError(f"{name} must be a pandas Series, got {type(series).__name__}")
    if len(series) == 0:
        raise ValueError(f"{name} must not be empty")
    if pd.api.types.is_bool_dtype(series) or (
        series.dtype == object and series.map(lambda elem: isinstance(elem, (bool, np.bool_))).any()
    ):
        raise ValueError(f"{name} must be numeric, not boolean")
    if (
        pd.api.types.is_string_dtype(series)
        or pd.api.types.is_datetime64_any_dtype(series)
        or pd.api.types.is_timedelta64_dtype(series)
    ):
        raise ValueError(f"{name} must have numeric dtype, got {series.dtype}")

    target_index = (
        _align_series_index(series, name, expected_index)
        if expected_index is not None
        else series.index
    )

    try:
        numeric_array = series.to_numpy(dtype="float64", na_value=np.nan)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must contain numeric values: {exc}") from exc

    if not np.isfinite(numeric_array).all():
        raise ValueError(f"{name} must not contain NaN or Inf values")
    if non_negative and (numeric_array < 0.0).any():
        raise ValueError(f"{name} must be non-negative (>= 0)")

    return pd.Series(numeric_array, index=target_index, dtype="float64", name=series.name)


def calculate_solar_position(
    times: pd.DatetimeIndex,
    config: PlantConfig,
) -> pd.DataFrame:
    """Calculate solar position angles for the plant location.

    Parameters
    ----------
    times : pd.DatetimeIndex
        Timezone-aware timestamps. Must have valid tz (normalized to UTC).
    config : PlantConfig
        Plant configuration containing ``lat``, ``lon``, and ``elevation_m``.

    Returns
    -------
    pd.DataFrame
        DataFrame indexed by UTC timestamps with columns:
        ``apparent_zenith``, ``zenith``, ``apparent_elevation``, ``elevation``, ``azimuth``.

    Raises
    ------
    ValueError
        If ``times`` is not timezone-aware, is empty, or is not a ``DatetimeIndex``.
    """
    times_utc = _ensure_utc_index(times)
    solar_pos = pvlib.solarposition.get_solarposition(
        times_utc,
        config.lat,
        config.lon,
        altitude=config.elevation_m,
    )
    return solar_pos[list(SOLAR_POSITION_COLUMNS)].copy()


def calculate_clear_sky_poa(
    times: pd.DatetimeIndex,
    config: PlantConfig,
) -> pd.Series:
    """Calculate transposed plane-of-array clear-sky irradiance (W/m^2).

    Parameters
    ----------
    times : pd.DatetimeIndex
        Timezone-aware timestamps.
    config : PlantConfig
        Plant configuration containing site coordinates, ``tilt_deg``, and ``azimuth_deg``.

    Returns
    -------
    pd.Series
        POA global irradiance in W/m^2 with name ``'poa_clear_sky'``,
        clamped to ``0.0`` when the sun is below the horizon or values are negative.

    Raises
    ------
    ValueError
        If ``times`` is not timezone-aware, is empty, or produces non-finite irradiance.
    """
    times_utc = _ensure_utc_index(times)
    solpos = calculate_solar_position(times_utc, config)
    location = pvlib.location.Location(
        config.lat,
        config.lon,
        tz="UTC",
        altitude=config.elevation_m,
    )
    # Pass precomputed solpos to avoid running solar ephemeris twice.
    clearsky = location.get_clearsky(times_utc, model="ineichen", solar_position=solpos)
    transposed = pvlib.irradiance.get_total_irradiance(
        surface_tilt=config.tilt_deg,
        surface_azimuth=config.azimuth_deg,
        solar_zenith=solpos["apparent_zenith"],
        solar_azimuth=solpos["azimuth"],
        dni=clearsky["dni"],
        ghi=clearsky["ghi"],
        dhi=clearsky["dhi"],
    )

    poa_global = transposed["poa_global"].astype("float64")
    poa_global = poa_global.where(solpos["apparent_zenith"] < HORIZON_ZENITH_DEG, 0.0).clip(lower=0.0)

    if not np.isfinite(poa_global.to_numpy()).all():
        raise ValueError("Calculated clear-sky POA contains NaN or Inf values")

    return pd.Series(poa_global.to_numpy(), index=times_utc, dtype="float64", name="poa_clear_sky")


def calculate_faiman_cell_temperature(
    poa_wm2: pd.Series,
    temp_air_c: pd.Series,
    wind_speed_ms: Optional[pd.Series] = None,
    u0: float = DEFAULT_FAIMAN_U0,
    u1: float = DEFAULT_FAIMAN_U1,
) -> pd.Series:
    """Calculate PV cell/module temperature using the empirical Faiman model.

    Parameters
    ----------
    poa_wm2 : pd.Series
        Plane-of-array irradiance in W/m^2. Must be non-negative.
    temp_air_c : pd.Series
        Ambient air temperature in deg C.
    wind_speed_ms : Optional[pd.Series], default None
        Wind speed at 10m height in m/s. If ``None``, defaults to a deterministic
        ``0.0`` m/s Series aligned to ``poa_wm2.index``.
    u0 : float, default 25.0
        Combined heat loss factor coefficient in W/(m^2 * C). Must be ``> 0``.
    u1 : float, default 6.84
        Combined heat loss factor wind speed coefficient in W/(m^2 * C * (m/s)). Must be ``> 0``.

    Returns
    -------
    pd.Series
        Module/cell temperature in deg C with name ``'temp_cell_c'``.

    Raises
    ------
    ValueError
        If inputs contain NaN/Inf, negative irradiance or wind speed, non-positive
        ``u0`` or ``u1``, boolean dtypes, or mismatched indices.
    """
    u0_clean = _validate_finite_float(u0, "u0", strictly_positive=True)
    u1_clean = _validate_finite_float(u1, "u1", strictly_positive=True)
    poa_clean = _validate_numeric_series(poa_wm2, "poa_wm2", non_negative=True)
    temp_clean = _validate_numeric_series(temp_air_c, "temp_air_c", expected_index=poa_clean.index)

    if wind_speed_ms is None:
        wind_clean = pd.Series(0.0, index=poa_clean.index, dtype="float64")
    else:
        wind_clean = _validate_numeric_series(
            wind_speed_ms,
            "wind_speed_ms",
            expected_index=poa_clean.index,
            non_negative=True,
        )

    faiman_temp = pvlib.temperature.faiman(
        poa_global=poa_clean,
        temp_air=temp_clean,
        wind_speed=wind_clean,
        u0=u0_clean,
        u1=u1_clean,
    )
    cell_temp_series = pd.Series(
        faiman_temp.to_numpy(dtype="float64"),
        index=poa_clean.index,
        dtype="float64",
        name="temp_cell_c",
    )
    if not np.isfinite(cell_temp_series.to_numpy()).all():
        raise ValueError("Calculated Faiman cell temperature contains NaN or Inf values")
    return cell_temp_series


def calculate_clear_sky_power(
    times: pd.DatetimeIndex,
    config: PlantConfig,
    cell_temp_c: Optional[pd.Series] = None,
) -> pd.Series:
    """Calculate calibrated, temperature-derated clear-sky AC power (kW).

    Parameters
    ----------
    times : pd.DatetimeIndex
        Timezone-aware timestamps.
    config : PlantConfig
        Plant configuration containing ``capacity_kwp``, ``calibration_factor``,
        ``gamma_per_c``, ``ref_temp_c``, and ``inverter_ac_cap_kw``.
    cell_temp_c : Optional[pd.Series], default None
        PV cell/module temperature in deg C. If ``None``, thermal derating is ``1.0``.

    Returns
    -------
    pd.Series
        Calibrated clear-sky power in kW with name ``'clear_sky_power_kw'``,
        clipped to ``config.inverter_ac_cap_kw`` and clamped to ``0.0``
        at night or below ``config.night_threshold_kw``.

    Raises
    ------
    ValueError
        If ``times`` is invalid or ``cell_temp_c`` fails validation or index alignment.
    """
    times_utc = _ensure_utc_index(times)
    poa = calculate_clear_sky_poa(times_utc, config)
    p_stc = config.capacity_kwp * (poa / STC_IRRADIANCE_WM2) * config.calibration_factor

    if cell_temp_c is not None:
        temp_clean = _validate_numeric_series(cell_temp_c, "cell_temp_c", expected_index=poa.index)
        eta_thermal: pd.Series | float = 1.0 + config.gamma_per_c * (temp_clean - config.ref_temp_c)
    else:
        eta_thermal = 1.0

    power = (p_stc * eta_thermal).clip(lower=0.0, upper=config.inverter_ac_cap_kw)
    # Enforce Decision #1 and MR4: zero sub-horizon and sub-threshold twilight output.
    power = power.where((poa > 0.0) & (power >= config.night_threshold_kw), 0.0)

    return pd.Series(
        power.to_numpy(dtype="float64"),
        index=times_utc,
        dtype="float64",
        name="clear_sky_power_kw",
    )


def is_night(
    clear_sky_power_kw: pd.Series,
    threshold_kw: float = DEFAULT_NIGHT_THRESHOLD_KW,
    apparent_zenith_deg: Optional[pd.Series] = None,
) -> pd.Series:
    """Classify daytime vs nighttime based on clear-sky power threshold and solar zenith.

    Parameters
    ----------
    clear_sky_power_kw : pd.Series
        Calculated or measured clear-sky power in kW.
    threshold_kw : float, default 0.1
        Power threshold below which ``is_night`` is True (Engineering Decision #1).
    apparent_zenith_deg : Optional[pd.Series], default None
        Apparent solar zenith angle in degrees. When provided, any timestamp with
        ``apparent_zenith_deg >= 90.0`` is also classified as night.

    Returns
    -------
    pd.Series
        Boolean Series with name ``'is_night'`` where True indicates nighttime.

    Raises
    ------
    ValueError
        If ``threshold_kw`` is invalid or input Series fail numeric/index validation.
    """
    threshold_clean = _validate_finite_float(threshold_kw, "threshold_kw", non_negative=True)
    power_clean = _validate_numeric_series(clear_sky_power_kw, "clear_sky_power_kw")
    night_mask = power_clean < threshold_clean

    if apparent_zenith_deg is not None:
        zenith_clean = _validate_numeric_series(
            apparent_zenith_deg,
            "apparent_zenith_deg",
            expected_index=power_clean.index,
        )
        night_mask = night_mask | (zenith_clean >= HORIZON_ZENITH_DEG)

    return pd.Series(
        night_mask.to_numpy(dtype=bool),
        index=power_clean.index,
        dtype=bool,
        name="is_night",
    )


def compute_solar_position(
    timestamps_utc: pd.DatetimeIndex,
    lat: float,
    lon: float,
    elevation_m: float,
) -> pd.DataFrame:
    """Backward-compatibility wrapper delegating to ``calculate_solar_position``.

    Parameters
    ----------
    timestamps_utc : pd.DatetimeIndex
        Timezone-aware timestamps.
    lat : float
        Site latitude in decimal degrees.
    lon : float
        Site longitude in decimal degrees.
    elevation_m : float
        Site elevation above sea level in meters.

    Returns
    -------
    pd.DataFrame
        Solar position angles from ``calculate_solar_position``.
    """
    lat_clean = _validate_finite_float(lat, "lat")
    lon_clean = _validate_finite_float(lon, "lon")
    elevation_clean = _validate_finite_float(elevation_m, "elevation_m")
    if not (MIN_LAT_DEG <= lat_clean <= MAX_LAT_DEG):
        raise ValueError(f"lat must be within [{MIN_LAT_DEG}, {MAX_LAT_DEG}], got {lat_clean}")
    if not (MIN_LON_DEG <= lon_clean <= MAX_LON_DEG):
        raise ValueError(f"lon must be within [{MIN_LON_DEG}, {MAX_LON_DEG}], got {lon_clean}")
    if elevation_clean < MIN_ELEVATION_M:
        raise ValueError(f"elevation_m must be >= {MIN_ELEVATION_M}, got {elevation_clean}")

    config = PlantConfig(lat=lat_clean, lon=lon_clean, elevation_m=elevation_clean)
    return calculate_solar_position(timestamps_utc, config)


def compute_clear_sky_power(
    solar_position: pd.DataFrame,
    capacity_kwp: float,
    tilt_deg: float,
    azimuth_deg: float,
    gamma_per_c: float,
    calibration_factor: float,
) -> pd.Series:
    """Backward-compatibility wrapper delegating to ``calculate_clear_sky_power``.

    Parameters
    ----------
    solar_position : pd.DataFrame
        Solar position DataFrame whose index supplies the evaluation timestamps.
    capacity_kwp : float
        DC array nameplate capacity in kWp.
    tilt_deg : float
        Array tilt angle in degrees within [0.0, 90.0].
    azimuth_deg : float
        Array azimuth angle in degrees within [0.0, 360.0) (0 = North).
    gamma_per_c : float
        Module power temperature coefficient per deg C (must be < 0.0).
    calibration_factor : float
        Site empirical calibration factor within (0.0, 1.5].

    Returns
    -------
    pd.Series
        Modeled clear-sky AC power in kW from ``calculate_clear_sky_power``.
    """
    if not isinstance(solar_position, pd.DataFrame) or not isinstance(
        solar_position.index, pd.DatetimeIndex
    ):
        raise ValueError("solar_position must be a pandas DataFrame with a DatetimeIndex")

    capacity_clean = _validate_finite_float(capacity_kwp, "capacity_kwp", strictly_positive=True)
    tilt_clean = _validate_finite_float(tilt_deg, "tilt_deg", non_negative=True)
    azimuth_clean = _validate_finite_float(azimuth_deg, "azimuth_deg", non_negative=True)
    gamma_clean = _validate_finite_float(gamma_per_c, "gamma_per_c")
    calibration_clean = _validate_finite_float(
        calibration_factor, "calibration_factor", strictly_positive=True
    )

    if tilt_clean > MAX_TILT_DEG:
        raise ValueError(f"tilt_deg must be within [0.0, {MAX_TILT_DEG}], got {tilt_clean}")
    if azimuth_clean >= MAX_AZIMUTH_DEG:
        raise ValueError(f"azimuth_deg must be within [0.0, {MAX_AZIMUTH_DEG}), got {azimuth_clean}")
    if gamma_clean >= 0.0:
        raise ValueError(f"gamma_per_c must be negative, got {gamma_clean}")
    if calibration_clean > MAX_CALIBRATION_FACTOR:
        raise ValueError(
            f"calibration_factor must be within (0.0, {MAX_CALIBRATION_FACTOR}], got {calibration_clean}"
        )

    config = PlantConfig(
        capacity_kwp=capacity_clean,
        tilt_deg=tilt_clean,
        azimuth_deg=azimuth_clean,
        gamma_per_c=gamma_clean,
        calibration_factor=calibration_clean,
    )
    return calculate_clear_sky_power(solar_position.index, config)
