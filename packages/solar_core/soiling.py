"""Pure daily soiling and plant-performance analysis."""

from __future__ import annotations

from numbers import Real
from typing import Final

import numpy as np
import pandas as pd

from .config import PlantConfig

_REQUIRED_COLUMNS: Final[frozenset[str]] = frozenset({"power_kw", "poa_wm2", "temp_module_c"})
_QUALITY_FLAGS: Final[frozenset[str]] = frozenset(
    {"ok", "interpolated", "missing", "fault_suspect", "out_of_range"}
)
_MIN_VALID_HOURS: Final[int] = 4
_RECOVERY_DELTA: Final[float] = 0.02
_FAULT_DROP: Final[float] = 0.10


def _finite_parameter(value: object, name: str, *, minimum: float | None = None) -> float:
    """Validate a finite numeric scalar used as a function parameter."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite numeric scalar")
    result = float(value)
    if not np.isfinite(result):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and result < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    return result


def _validate_index(index: pd.Index) -> pd.DatetimeIndex:
    """Validate and normalize an hourly, timezone-aware index to UTC."""
    if not isinstance(index, pd.DatetimeIndex):
        raise ValueError("hourly_df must use a timezone-aware DatetimeIndex")
    if index.tz is None:
        raise ValueError("timestamps must be timezone-aware")
    if not index.is_unique:
        raise ValueError("duplicate timestamps are not allowed")
    if not index.is_monotonic_increasing:
        raise ValueError("timestamps must be chronological")
    utc_index = index.tz_convert("UTC")
    if not utc_index.is_unique:
        raise ValueError("duplicate UTC instants are not allowed")
    if (utc_index.minute != 0).any() or (utc_index.second != 0).any() or (
        utc_index.microsecond != 0
    ).any():
        raise ValueError("timestamps must represent whole-hour observations")
    return utc_index


def _validate_numeric_column(frame: pd.DataFrame, column: str) -> None:
    """Reject non-numeric or boolean telemetry columns without coercion."""
    series = frame[column]
    if pd.api.types.is_bool_dtype(series) or not pd.api.types.is_numeric_dtype(series):
        raise ValueError(f"{column} must be numeric")


def _daily_pr(
    frame: pd.DataFrame,
    config: PlantConfig,
    inverter_ceiling_kw: float,
    min_poa_wm2: float,
) -> tuple[pd.Series, pd.Series]:
    """Return daily PR and daily fault evidence from qualifying observations."""
    for column in _REQUIRED_COLUMNS:
        _validate_numeric_column(frame, column)

    values = frame[["power_kw", "poa_wm2", "temp_module_c"]].to_numpy(dtype=float)
    finite = pd.Series(np.isfinite(values).all(axis=1), index=frame.index)
    thermal_factor = 1.0 + config.gamma_per_c * (frame["temp_module_c"] - config.ref_temp_c)
    valid = (
        finite
        & frame["poa_wm2"].ge(min_poa_wm2)
        & frame["power_kw"].ge(0.0)
        & frame["power_kw"].lt(inverter_ceiling_kw)
        & thermal_factor.gt(0.0)
        & np.isfinite(thermal_factor)
    )
    if "quality_flag" in frame:
        flags = frame["quality_flag"].astype("string")
        valid &= flags.eq("ok")
        fault_rows = flags.eq("fault_suspect")
    else:
        fault_rows = pd.Series(False, index=frame.index)

    eligible = frame.loc[valid].copy()
    if eligible.empty:
        return pd.Series(dtype="float64"), pd.Series(dtype="bool")
    eligible["_thermal_factor"] = thermal_factor.loc[valid]
    eligible["_denominator"] = (
        eligible["poa_wm2"] / 1000.0 * config.capacity_kwp * eligible["_thermal_factor"]
    )
    eligible = eligible.loc[
        np.isfinite(eligible["_denominator"]) & eligible["_denominator"].gt(0.0)
    ]
    eligible["_date_utc"] = eligible.index.normalize()
    grouped = eligible.groupby("_date_utc", sort=True)
    daily_pr = grouped["power_kw"].sum(min_count=_MIN_VALID_HOURS).div(
        grouped["_denominator"].sum(min_count=_MIN_VALID_HOURS)
    )
    daily_pr = daily_pr.where(grouped.size().ge(_MIN_VALID_HOURS)).astype("float64")
    fault_daily = fault_rows.groupby(fault_rows.index.normalize()).any().astype(bool)
    return daily_pr, fault_daily


def _classify(loss: float) -> str:
    """Map a bounded loss percentage to the locked health-status enum."""
    if loss < 2.0:
        return "OK"
    if loss < 4.0:
        return "WATCH"
    return "CLEAN"


def compute_daily_pr_tc(
    hourly_df: pd.DataFrame,
    inverter_ceiling_kw: float = 4.95,
    min_poa_wm2: float = 500.0,
    *,
    plant_config: PlantConfig | None = None,
) -> pd.DataFrame:
    """Calculate daily temperature-corrected PR and soiling metrics.

    Daily PR uses an irradiance/thermal-energy weighted ratio of sums:
    ``sum(power_kw) / sum((poa_wm2 / 1000) * capacity_kwp * thermal_factor)``.
    The seven-day median is calendar-based and unavailable values remain NaN.

    An absolute calibration floor conflicts with MR7: scaling all power by 0.9
    scales PR, so an absolute floor cannot preserve scale-invariant loss/status.
    The reference therefore applies the 1.5% floor relative to the observed
    clean scale. This preserves MR7 and is documented as the resolution of that
    specification conflict; ``soiling_loss_pct`` is NaN before a reference exists.
    """
    if not isinstance(hourly_df, pd.DataFrame) or hourly_df.empty:
        raise ValueError("hourly_df must be a non-empty pandas DataFrame")
    if not _REQUIRED_COLUMNS.issubset(hourly_df.columns):
        missing = sorted(_REQUIRED_COLUMNS.difference(hourly_df.columns))
        raise ValueError(f"missing required columns: {missing}")
    inverter_ceiling = _finite_parameter(inverter_ceiling_kw, "inverter_ceiling_kw", minimum=0.0)
    min_poa = _finite_parameter(min_poa_wm2, "min_poa_wm2", minimum=0.0)
    config = PlantConfig() if plant_config is None else plant_config
    if not isinstance(config, PlantConfig):
        raise ValueError("plant_config must be a PlantConfig")

    utc_index = _validate_index(hourly_df.index)
    source = hourly_df.copy(deep=True)
    source.index = utc_index
    if "quality_flag" in source:
        flags = source["quality_flag"].astype("string")
        observed = set(flags.dropna().unique().tolist())
        if not observed.issubset(_QUALITY_FLAGS):
            raise ValueError(f"unsupported quality_flag values: {sorted(observed - _QUALITY_FLAGS)}")

    daily_pr, flagged_faults = _daily_pr(source, config, inverter_ceiling, min_poa)
    dates = pd.date_range(
        utc_index.min().normalize(), utc_index.max().normalize(), freq="D", tz="UTC"
    )
    daily_pr = daily_pr.reindex(dates)
    flagged_faults = flagged_faults.reindex(dates, fill_value=False)
    smooth = daily_pr.rolling("7D", min_periods=1).median()

    reference = pd.Series(np.nan, index=dates, dtype="float64")
    loss = pd.Series(np.nan, index=dates, dtype="float64")
    status = pd.Series("OK", index=dates, dtype="object")
    recovery = pd.Series(False, index=dates, dtype=bool)
    event = pd.Series(pd.NA, index=dates, dtype="object")

    valid_smooth = smooth.dropna()
    if not valid_smooth.empty:
        first_date = valid_smooth.index.min()
        initial = valid_smooth.loc[: first_date + pd.Timedelta(days=13)]
        scale = float(initial.median())
        if np.isfinite(scale) and scale > 0.0:
            relative_floor = scale * 0.985
            candidates = smooth.rolling("14D", min_periods=1).median().clip(lower=relative_floor)
            reference = candidates.cummax().reindex(dates)
            available = smooth.notna() & reference.notna()
            loss.loc[available] = (
                (1.0 - smooth.loc[available] / reference.loc[available]) * 100.0
            ).clip(0.0, 100.0).round(12)
            status.loc[available] = loss.loc[available].map(_classify)

    reliable_history: list[float] = []
    for day in dates:
        current = daily_pr.loc[day]
        if bool(flagged_faults.loc[day]):
            event.loc[day] = "fault"
        if pd.isna(current):
            continue
        previous = reliable_history[-3:]
        is_fault = bool(flagged_faults.loc[day]) or (
            len(previous) == 3 and current <= (1.0 - _FAULT_DROP) * float(np.mean(previous))
        )
        if is_fault:
            event.loc[day] = "fault"
        else:
            prior_smooth = smooth.loc[: day - pd.Timedelta(days=1)].dropna().tail(3)
            if not prior_smooth.empty and float(smooth.loc[day] - prior_smooth.min()) >= _RECOVERY_DELTA:
                recovery.loc[day] = True
                event.loc[day] = "recovery"
        if not is_fault:
            reliable_history.append(float(current))

    result = pd.DataFrame(
        {
            "pr_tc": daily_pr,
            "pr_smooth": smooth,
            "ref_pr": reference,
            "soiling_loss_pct": loss,
            "status": status,
            "is_recovery_event": recovery,
            "event": event,
        },
        index=dates,
    )
    result.index.name = "date_utc"
    return result


__all__ = ["compute_daily_pr_tc"]
