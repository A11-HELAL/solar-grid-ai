"""Pure deterministic synthetic telemetry, soiling ramp, rain reset, and fault simulator."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Optional

import numpy as np
import pandas as pd

from .config import PlantConfig
from .physics import (
    _ensure_utc_index,
    _validate_finite_float,
    calculate_clear_sky_poa,
    calculate_clear_sky_power,
    calculate_faiman_cell_temperature,
)

SOILING_RATE_CLEAN: float = 0.0
SOILING_RATE_ALICE_SPRINGS: float = 0.0007
SOILING_RATE_MODERATE: float = 0.0015
SOILING_RATE_HEAVY: float = 0.0030

_DEFAULT_INVERTER_TO_DC_RATIO: float = 5.0 / 5.4
_MAX_SOILING_LOSS_FRACTION: float = 0.95
_DIURNAL_PEAK_SHIFT_HOURS: float = 4.0
_HOURS_PER_DAY: float = 24.0
_SECONDS_PER_MINUTE: float = 60.0
_SECONDS_PER_HOUR: float = 3600.0
_SIM_COLUMNS: tuple[str, ...] = (
    "power_kw",
    "poa_wm2",
    "temp_ambient_c",
    "temp_module_c",
    "wind_speed_ms",
    "clear_sky_kw",
    "soiling_factor",
    "quality_flag",
)

__all__ = [
    "SOILING_RATE_CLEAN",
    "SOILING_RATE_ALICE_SPRINGS",
    "SOILING_RATE_MODERATE",
    "SOILING_RATE_HEAVY",
    "generate_synthetic_profile",
]


def _validate_non_negative_int(value: object, name: str) -> int:
    """Validate strict non-bool integer >= 0."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must be an integer, got {type(value).__name__}")
    parsed = int(value)
    if parsed < 0:
        raise ValueError(f"{name} must be >= 0, got {parsed}")
    return parsed


def _validate_rain_days(rain_days: Optional[Sequence[int]]) -> frozenset[int]:
    """Validate optional rain day offsets as non-negative strict integers."""
    if rain_days is None:
        return frozenset()
    if isinstance(rain_days, (str, bytes)) or not isinstance(rain_days, Sequence):
        raise ValueError(f"rain_days must be a sequence of integers, got {type(rain_days).__name__}")
    return frozenset(_validate_non_negative_int(day, "rain_days element") for day in rain_days)


def _resolve_effective_config(
    config: Optional[PlantConfig],
    capacity_kwp: float,
) -> PlantConfig:
    """Resolve effective PlantConfig from explicit config or scaled capacity_kwp."""
    capacity_clean = _validate_finite_float(capacity_kwp, "capacity_kwp", strictly_positive=True)
    if config is None:
        return PlantConfig(
            capacity_kwp=capacity_clean,
            inverter_ac_cap_kw=capacity_clean * _DEFAULT_INVERTER_TO_DC_RATIO,
        )
    if not isinstance(config, PlantConfig):
        raise TypeError(f"config must be a PlantConfig, got {type(config).__name__}")
    _validate_finite_float(config.capacity_kwp, "config.capacity_kwp", strictly_positive=True)
    _validate_finite_float(
        config.inverter_ac_cap_kw, "config.inverter_ac_cap_kw", strictly_positive=True
    )
    return config


def _compute_daily_soiling_factors(
    dates_utc: np.ndarray,
    *,
    soiling_rate_per_day: float,
    soiling_start_day: int,
    rain_day_set: frozenset[int],
    rain_recovery_fraction: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute per-timestamp day offsets and causal daily ``soiling_factor`` values."""
    start_date = min(dates_utc)
    day_offsets = np.array([(dt - start_date).days for dt in dates_utc], dtype="int64")
    max_offset = int(day_offsets.max())

    loss = 0.0
    factor_by_offset = np.empty(max_offset + 1, dtype="float64")
    for offset in range(max_offset + 1):
        if offset < soiling_start_day:
            loss = 0.0
        elif offset in rain_day_set:
            loss = loss * (1.0 - rain_recovery_fraction)
        else:
            loss = min(_MAX_SOILING_LOSS_FRACTION, loss + soiling_rate_per_day)
        factor_by_offset[offset] = 1.0 - loss

    return day_offsets, factor_by_offset[day_offsets]


def _compute_diurnal_ambient_temp(
    times_utc: pd.DatetimeIndex,
    base_temp_c: float,
    amp_temp_c: float,
) -> np.ndarray:
    """Compute diurnal ambient temperature curve matching Alice Springs solar afternoon."""
    utc_hour = (
        times_utc.hour.to_numpy(dtype="float64")
        + times_utc.minute.to_numpy(dtype="float64") / _SECONDS_PER_MINUTE
        + times_utc.second.to_numpy(dtype="float64") / _SECONDS_PER_HOUR
    )
    return base_temp_c - amp_temp_c * np.cos(
        2.0 * np.pi * (utc_hour - _DIURNAL_PEAK_SHIFT_HOURS) / _HOURS_PER_DAY
    )


def generate_synthetic_profile(
    timestamps_utc: pd.DatetimeIndex,
    capacity_kwp: float = 5.4,
    *,
    config: Optional[PlantConfig] = None,
    soiling_rate_per_day: float = SOILING_RATE_CLEAN,
    soiling_start_day: int = 0,
    rain_days: Optional[Sequence[int]] = None,
    rain_recovery_fraction: float = 1.0,
    fault_day: Optional[int] = None,
    fault_drop_fraction: float = 0.0,
    ambient_temp_base_c: float = 25.0,
    ambient_temp_amp_c: float = 8.0,
    wind_speed_ms: float = 2.0,
    noise_std: float = 0.0,
    seed: int = 42,
) -> pd.DataFrame:
    """Generate deterministic physics-backed synthetic telemetry with soiling, rain, and faults."""
    times_utc = _ensure_utc_index(timestamps_utc)
    eff_config = _resolve_effective_config(config, capacity_kwp)

    rate_clean = _validate_finite_float(soiling_rate_per_day, "soiling_rate_per_day", non_negative=True)
    if rate_clean >= 1.0:
        raise ValueError(f"soiling_rate_per_day must be < 1.0, got {rate_clean}")
    start_day_clean = _validate_non_negative_int(soiling_start_day, "soiling_start_day")
    rain_day_set = _validate_rain_days(rain_days)

    rain_rec_clean = _validate_finite_float(
        rain_recovery_fraction, "rain_recovery_fraction", strictly_positive=True
    )
    if rain_rec_clean > 1.0:
        raise ValueError(f"rain_recovery_fraction must be <= 1.0, got {rain_rec_clean}")

    fault_day_clean: Optional[int] = (
        None if fault_day is None else _validate_non_negative_int(fault_day, "fault_day")
    )
    fault_drop_clean = _validate_finite_float(
        fault_drop_fraction, "fault_drop_fraction", non_negative=True
    )
    if fault_drop_clean > 1.0:
        raise ValueError(f"fault_drop_fraction must be <= 1.0, got {fault_drop_clean}")

    temp_base_clean = _validate_finite_float(ambient_temp_base_c, "ambient_temp_base_c")
    temp_amp_clean = _validate_finite_float(ambient_temp_amp_c, "ambient_temp_amp_c", non_negative=True)
    wind_clean = _validate_finite_float(wind_speed_ms, "wind_speed_ms", non_negative=True)
    noise_clean = _validate_finite_float(noise_std, "noise_std", non_negative=True)
    seed_clean = _validate_non_negative_int(seed, "seed")

    poa_wm2 = calculate_clear_sky_poa(times_utc, eff_config)
    temp_ambient_arr = _compute_diurnal_ambient_temp(times_utc, temp_base_clean, temp_amp_clean)
    temp_ambient_series = pd.Series(temp_ambient_arr, index=times_utc, dtype="float64")
    wind_series = pd.Series(wind_clean, index=times_utc, dtype="float64")
    temp_module_series = calculate_faiman_cell_temperature(poa_wm2, temp_ambient_series, wind_series)
    clear_sky_kw = calculate_clear_sky_power(times_utc, eff_config, cell_temp_c=temp_module_series)

    day_offsets, soiling_factor = _compute_daily_soiling_factors(
        times_utc.date,
        soiling_rate_per_day=rate_clean,
        soiling_start_day=start_day_clean,
        rain_day_set=rain_day_set,
        rain_recovery_fraction=rain_rec_clean,
    )

    clear_arr = clear_sky_kw.to_numpy(dtype="float64")
    power_arr = clear_arr * soiling_factor
    if noise_clean > 0.0:
        rng = np.random.default_rng(seed_clean)
        power_arr = power_arr * (1.0 + rng.normal(0.0, noise_clean, size=len(times_utc)))
    if fault_day_clean is not None:
        fault_mask = day_offsets == fault_day_clean
        power_arr = np.where(fault_mask, power_arr * (1.0 - fault_drop_clean), power_arr)

    power_arr = np.clip(power_arr, 0.0, eff_config.inverter_ac_cap_kw)
    power_arr = np.where(clear_arr == 0.0, 0.0, power_arr)

    out_index = pd.DatetimeIndex(times_utc, name="ts_utc")
    return pd.DataFrame(
        {
            "power_kw": power_arr,
            "poa_wm2": poa_wm2.to_numpy(dtype="float64"),
            "temp_ambient_c": temp_ambient_arr,
            "temp_module_c": temp_module_series.to_numpy(dtype="float64"),
            "wind_speed_ms": wind_series.to_numpy(dtype="float64"),
            "clear_sky_kw": clear_arr,
            "soiling_factor": soiling_factor,
            "quality_flag": pd.Series(["ok"] * len(times_utc), index=out_index, dtype=object),
        },
        index=out_index,
    ).loc[:, list(_SIM_COLUMNS)]
