"""Pure IEC 61724-1 daily PR_tc calculation and causal soiling/fault state engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np
import pandas as pd

from .config import PlantConfig
from .physics import _ensure_utc_index, _validate_finite_float, calculate_faiman_cell_temperature

STATUS_OK: str = "OK"
STATUS_WATCH: str = "WATCH"
STATUS_CLEAN: str = "CLEAN"
EVENT_RECOVERY: str = "recovery"
EVENT_FAULT_SUSPECT: str = "fault_suspect"

DEFAULT_CLIP_MARGIN: float = 0.01
DEFAULT_MIN_POA_WM2: float = 500.0
MIN_VALID_HOURS_PER_DAY: int = 4
SMOOTH_WINDOW_DAYS: int = 7
BASELINE_WINDOW_DAYS: int = 14
REF_FLOOR_MARGIN: float = 0.015
WATCH_THRESHOLD_PCT: float = 2.0
CLEAN_THRESHOLD_PCT: float = 4.0
RECOVERY_REL_STEP: float = 0.02
RECOVERY_CONFIRM_RETENTION: float = 0.5
RECOVERY_LOOKBACK_DAYS: int = 3
FAULT_DROP_REL_THRESHOLD: float = 0.10
STC_IRRADIANCE_WM2: float = 1000.0
DIAGNOSTIC_BASELINE_RATIO_MIN: float = 0.90

_MAX_PCT: float = 100.0
_MIN_FAULT_HISTORY_DAYS: int = 3
_VALID_QUALITY_FLAGS: frozenset[str] = frozenset(
    {"ok", "interpolated", "missing", "fault_suspect", "out_of_range"}
)
_FLAG_OK: str = "ok"
_DAILY_PR_COLUMNS: tuple[str, ...] = (
    "date_utc",
    "valid_hours",
    "pr_tc",
    "is_valid_day",
    "has_fault_flag",
)
_SOILING_STATE_COLUMNS: tuple[str, ...] = (
    "date_utc",
    "valid_hours",
    "pr_tc",
    "pr_smooth",
    "ref_pr",
    "soiling_loss_pct",
    "status",
    "is_recovery_event",
    "event",
    "is_baseline_ready",
)

__all__ = [
    "STATUS_OK",
    "STATUS_WATCH",
    "STATUS_CLEAN",
    "EVENT_RECOVERY",
    "EVENT_FAULT_SUSPECT",
    "DEFAULT_CLIP_MARGIN",
    "DEFAULT_MIN_POA_WM2",
    "MIN_VALID_HOURS_PER_DAY",
    "SMOOTH_WINDOW_DAYS",
    "BASELINE_WINDOW_DAYS",
    "REF_FLOOR_MARGIN",
    "WATCH_THRESHOLD_PCT",
    "CLEAN_THRESHOLD_PCT",
    "RECOVERY_REL_STEP",
    "RECOVERY_CONFIRM_RETENTION",
    "RECOVERY_LOOKBACK_DAYS",
    "FAULT_DROP_REL_THRESHOLD",
    "STC_IRRADIANCE_WM2",
    "DIAGNOSTIC_BASELINE_RATIO_MIN",
    "compute_daily_pr_tc",
    "evaluate_soiling_state",
    "analyze_plant_soiling",
]


def _validate_plant_config(config: Optional[PlantConfig]) -> PlantConfig:
    """Validate optional PlantConfig (defaulting to Site 14) and core numerical bounds."""
    resolved = PlantConfig() if config is None else config
    if not isinstance(resolved, PlantConfig):
        raise TypeError(f"config must be a PlantConfig, got {type(resolved).__name__}")
    _validate_finite_float(resolved.capacity_kwp, "config.capacity_kwp", strictly_positive=True)
    _validate_finite_float(
        resolved.inverter_ac_cap_kw, "config.inverter_ac_cap_kw", strictly_positive=True
    )
    _validate_finite_float(resolved.gamma_per_c, "config.gamma_per_c")
    _validate_finite_float(resolved.ref_temp_c, "config.ref_temp_c")
    _validate_finite_float(
        resolved.calibration_factor, "config.calibration_factor", strictly_positive=True
    )
    return resolved


def _validate_positive_int(value: object, name: str) -> int:
    """Validate that a parameter is a strict non-bool integer >= 1."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must be an integer, got {type(value).__name__}")
    parsed = int(value)
    if parsed < 1:
        raise ValueError(f"{name} must be >= 1, got {parsed}")
    return parsed


def _parse_single_aware_timestamp(raw_ts: object) -> pd.Timestamp:
    """Parse one non-numeric value into a UTC Timestamp, rejecting naive inputs."""
    if pd.isna(raw_ts):
        raise ValueError("timestamps must not contain NaT or missing values")
    if isinstance(raw_ts, (bool, np.bool_, int, float, np.integer, np.floating)):
        raise ValueError(
            f"timestamps must be datetime strings or timestamps, got {type(raw_ts).__name__}"
        )
    try:
        parsed_ts = pd.Timestamp(raw_ts)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"invalid timestamp {raw_ts!r}: {exc}") from exc
    if pd.isna(parsed_ts) or parsed_ts.tzinfo is None:
        raise ValueError("timestamps must be timezone-aware")
    return parsed_ts.tz_convert("UTC")


def _extract_utc_timestamps(hourly_df: pd.DataFrame) -> pd.DatetimeIndex:
    """Extract unique, chronologically sorted UTC timestamps without mutating caller DataFrame."""
    if "ts_utc" not in hourly_df.columns:
        times_utc = _ensure_utc_index(hourly_df.index)
    else:
        ts_col = hourly_df["ts_utc"]
        if len(ts_col) == 0:
            raise ValueError("hourly_df must not be empty")
        if isinstance(ts_col.dtype, pd.DatetimeTZDtype):
            if ts_col.isna().any():
                raise ValueError("timestamps must not contain NaT values")
            times_utc = pd.DatetimeIndex(ts_col).tz_convert("UTC")
        elif pd.api.types.is_datetime64_any_dtype(ts_col):
            raise ValueError("timestamps must be timezone-aware")
        elif pd.api.types.is_timedelta64_dtype(ts_col):
            raise ValueError(f"timestamps must be datetime values, got {ts_col.dtype}")
        else:
            times_utc = pd.DatetimeIndex(
                [_parse_single_aware_timestamp(raw_ts) for raw_ts in ts_col.tolist()],
                name="ts_utc",
            )

    if not times_utc.is_unique:
        raise ValueError("timestamps must not contain duplicate values")
    if not times_utc.is_monotonic_increasing:
        raise ValueError("timestamps must be sorted in chronological order")
    return times_utc


def _coerce_numeric_array_allowing_nonfinite(series: pd.Series, name: str) -> np.ndarray:
    """Coerce a Series to float64 while rejecting bool/non-numeric dtypes and preserving NaN/Inf."""
    if pd.api.types.is_bool_dtype(series) or (
        series.dtype == object and series.map(lambda elem: isinstance(elem, (bool, np.bool_))).any()
    ):
        raise ValueError(f"column '{name}' must be numeric, not boolean")
    if (
        pd.api.types.is_string_dtype(series)
        or pd.api.types.is_datetime64_any_dtype(series)
        or pd.api.types.is_timedelta64_dtype(series)
    ):
        raise ValueError(f"column '{name}' must have numeric dtype, got {series.dtype}")
    try:
        return series.to_numpy(dtype="float64", na_value=np.nan)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"column '{name}' must contain numeric values: {exc}") from exc


def _resolve_optional_pair(
    hourly_df: pd.DataFrame,
    primary: str,
    alternate: str,
) -> Optional[np.ndarray]:
    """Resolve two optional aliased columns, rejecting conflicting finite values."""
    has_primary = primary in hourly_df.columns
    has_alternate = alternate in hourly_df.columns
    if not has_primary and not has_alternate:
        return None
    if has_primary and not has_alternate:
        return _coerce_numeric_array_allowing_nonfinite(hourly_df[primary], primary)
    if has_alternate and not has_primary:
        return _coerce_numeric_array_allowing_nonfinite(hourly_df[alternate], alternate)

    arr_a = _coerce_numeric_array_allowing_nonfinite(hourly_df[primary], primary)
    arr_b = _coerce_numeric_array_allowing_nonfinite(hourly_df[alternate], alternate)
    if not np.array_equal(arr_a, arr_b, equal_nan=True):
        raise ValueError(f"conflicting values supplied for '{primary}' and '{alternate}'")
    return arr_a


def _resolve_module_temperature(
    hourly_df: pd.DataFrame,
    poa_arr: np.ndarray,
    times_utc: pd.DatetimeIndex,
) -> np.ndarray:
    """Resolve ``temp_module_c`` directly or derive it via Faiman from air temperature and wind."""
    if "temp_module_c" in hourly_df.columns:
        return _coerce_numeric_array_allowing_nonfinite(hourly_df["temp_module_c"], "temp_module_c")

    temp_air_arr = _resolve_optional_pair(hourly_df, "temp_ambient_c", "temp_air_c")
    if temp_air_arr is None:
        raise ValueError(
            "hourly_df must contain 'temp_module_c' or ambient air temperature "
            "('temp_ambient_c' / 'temp_air_c')"
        )

    wind_arr = _resolve_optional_pair(hourly_df, "wind_speed_ms", "wind_ms")
    if wind_arr is None:
        wind_arr = np.zeros(len(times_utc), dtype="float64")

    valid_faiman = (
        np.isfinite(poa_arr)
        & (poa_arr >= 0.0)
        & np.isfinite(temp_air_arr)
        & np.isfinite(wind_arr)
        & (wind_arr >= 0.0)
    )
    temp_module_arr = np.full(len(times_utc), np.nan, dtype="float64")
    if valid_faiman.any():
        sub_index = times_utc[valid_faiman]
        derived = calculate_faiman_cell_temperature(
            pd.Series(poa_arr[valid_faiman], index=sub_index, dtype="float64"),
            pd.Series(temp_air_arr[valid_faiman], index=sub_index, dtype="float64"),
            pd.Series(wind_arr[valid_faiman], index=sub_index, dtype="float64"),
        )
        temp_module_arr[valid_faiman] = derived.to_numpy(dtype="float64")
    return temp_module_arr


def _validate_quality_flags(hourly_df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Validate optional quality_flag values and return (is_ok_mask, is_fault_mask)."""
    n_rows = len(hourly_df)
    if "quality_flag" not in hourly_df.columns:
        return np.ones(n_rows, dtype=bool), np.zeros(n_rows, dtype=bool)

    flags = hourly_df["quality_flag"]
    non_null_mask = flags.notna().to_numpy(dtype=bool)
    non_null_values = flags[non_null_mask].tolist()
    invalid = [val for val in non_null_values if not isinstance(val, str) or val not in _VALID_QUALITY_FLAGS]
    if invalid:
        raise ValueError(f"invalid quality_flag values detected: {invalid[:5]!r}")

    flag_strings = flags.astype(object).to_numpy()
    is_ok = non_null_mask & (flag_strings == _FLAG_OK)
    is_fault = non_null_mask & (flag_strings == EVENT_FAULT_SUSPECT)
    return is_ok, is_fault


def compute_daily_pr_tc(
    hourly_df: pd.DataFrame,
    config: Optional[PlantConfig] = None,
    *,
    clip_margin: float = DEFAULT_CLIP_MARGIN,
    min_poa_wm2: float = DEFAULT_MIN_POA_WM2,
    min_valid_hours: int = MIN_VALID_HOURS_PER_DAY,
) -> pd.DataFrame:
    """Compute daily IEC 61724-1 temperature-corrected Performance Ratio (PR_tc).

    Only hours with ``quality_flag == 'ok'`` (when ``quality_flag`` is present),
    finite ``power_kw >= 0.0`` below ``inverter_ac_cap_kw * (1 - clip_margin)``,
    ``poa_wm2 >= min_poa_wm2``, finite ``temp_module_c``, and positive thermal
    correction factor count toward the daily numerator/denominator and ``min_valid_hours``.
    """
    if not isinstance(hourly_df, pd.DataFrame):
        raise TypeError(f"hourly_df must be a pandas DataFrame, got {type(hourly_df).__name__}")
    if hourly_df.empty:
        raise ValueError("hourly_df must not be empty")

    cfg = _validate_plant_config(config)
    clip_clean = _validate_finite_float(clip_margin, "clip_margin", non_negative=True)
    if clip_clean >= 1.0:
        raise ValueError(f"clip_margin must be < 1.0, got {clip_clean}")
    min_poa_clean = _validate_finite_float(min_poa_wm2, "min_poa_wm2", non_negative=True)
    min_hours_clean = _validate_positive_int(min_valid_hours, "min_valid_hours")

    times_utc = _extract_utc_timestamps(hourly_df)
    for col in ("power_kw", "poa_wm2"):
        if col not in hourly_df.columns:
            raise ValueError(f"hourly_df is missing required column '{col}'")

    power_arr = _coerce_numeric_array_allowing_nonfinite(hourly_df["power_kw"], "power_kw")
    poa_arr = _coerce_numeric_array_allowing_nonfinite(hourly_df["poa_wm2"], "poa_wm2")
    temp_mod_arr = _resolve_module_temperature(hourly_df, poa_arr, times_utc)
    is_ok_flag, is_fault_flag = _validate_quality_flags(hourly_df)

    ceiling_kw = cfg.inverter_ac_cap_kw * (1.0 - clip_clean)
    thermal_arr = 1.0 + cfg.gamma_per_c * (temp_mod_arr - cfg.ref_temp_c)
    eligible = (
        is_ok_flag
        & np.isfinite(power_arr)
        & (power_arr >= 0.0)
        & (power_arr < ceiling_kw)
        & np.isfinite(poa_arr)
        & (poa_arr >= min_poa_clean)
        & np.isfinite(temp_mod_arr)
        & np.isfinite(thermal_arr)
        & (thermal_arr > 0.0)
    )
    denom_kw = cfg.capacity_kwp * (poa_arr / STC_IRRADIANCE_WM2) * thermal_arr

    frame = pd.DataFrame(
        {
            "date_utc": times_utc.date,
            "eligible": eligible,
            "power_elig": np.where(eligible, power_arr, 0.0),
            "denom_elig": np.where(eligible, denom_kw, 0.0),
            "fault_flag": is_fault_flag,
        }
    )
    grouped = frame.groupby("date_utc", sort=True, as_index=False).agg(
        valid_hours=("eligible", "sum"),
        sum_power=("power_elig", "sum"),
        sum_denom=("denom_elig", "sum"),
        has_fault_flag=("fault_flag", "any"),
    )

    valid_hours_arr = grouped["valid_hours"].to_numpy(dtype="int64")
    sum_denom_arr = grouped["sum_denom"].to_numpy(dtype="float64")
    sum_power_arr = grouped["sum_power"].to_numpy(dtype="float64")
    is_valid_day = (valid_hours_arr >= min_hours_clean) & (sum_denom_arr > 0.0)
    pr_tc_arr = np.divide(
        sum_power_arr,
        sum_denom_arr,
        out=np.full(len(grouped), np.nan, dtype="float64"),
        where=is_valid_day,
    )

    return pd.DataFrame(
        {
            "date_utc": grouped["date_utc"],
            "valid_hours": pd.Series(valid_hours_arr, dtype="int64"),
            "pr_tc": pd.Series(pr_tc_arr, dtype="float64"),
            "is_valid_day": pd.Series(is_valid_day, dtype=bool),
            "has_fault_flag": pd.Series(grouped["has_fault_flag"].to_numpy(dtype=bool), dtype=bool),
        }
    ).loc[:, list(_DAILY_PR_COLUMNS)]


def _normalize_date_value(raw_value: object) -> Any:
    """Parse one date-like value into a normalized UTC calendar date object."""
    if raw_value is None or isinstance(
        raw_value, (bool, np.bool_, int, float, np.integer, np.floating)
    ):
        raise ValueError(f"date_utc values must be date-like, got {type(raw_value).__name__}")
    if pd.isna(raw_value):
        raise ValueError("date_utc must not contain NaT or missing values")
    try:
        ts = pd.Timestamp(raw_value)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"invalid date_utc value {raw_value!r}: {exc}") from exc
    if pd.isna(ts):
        raise ValueError("date_utc must not contain NaT or missing values")
    if ts.tzinfo is not None:
        ts = ts.tz_convert("UTC")
    return ts.date()


def _extract_valid_hours_column(daily_pr_df: pd.DataFrame) -> np.ndarray:
    """Validate optional ``valid_hours`` column as non-negative finite integers."""
    if "valid_hours" not in daily_pr_df.columns:
        return np.zeros(len(daily_pr_df), dtype="int64")
    vh_arr = _coerce_numeric_array_allowing_nonfinite(daily_pr_df["valid_hours"], "valid_hours")
    if (
        not np.isfinite(vh_arr).all()
        or (vh_arr < 0.0).any()
        or not np.array_equal(vh_arr, np.floor(vh_arr))
    ):
        raise ValueError("daily_pr_df['valid_hours'] must contain non-negative finite integers")
    return vh_arr.astype("int64")


def _extract_fault_flag_column(daily_pr_df: pd.DataFrame) -> np.ndarray:
    """Validate optional ``has_fault_flag`` column as non-null booleans."""
    if "has_fault_flag" not in daily_pr_df.columns:
        return np.zeros(len(daily_pr_df), dtype=bool)
    flags = daily_pr_df["has_fault_flag"]
    is_valid_bool = pd.api.types.is_bool_dtype(flags) or (
        flags.dtype == object and flags.map(lambda elem: isinstance(elem, (bool, np.bool_))).all()
    )
    if flags.isna().any() or not is_valid_bool:
        raise ValueError("daily_pr_df['has_fault_flag'] must have boolean dtype without missing values")
    return flags.to_numpy(dtype=bool)


def _prepare_sorted_daily_pr(daily_pr_df: pd.DataFrame) -> pd.DataFrame:
    """Validate and canonically sort a daily PR_tc DataFrame without mutating input."""
    missing = sorted({"date_utc", "pr_tc"} - set(daily_pr_df.columns))
    if missing:
        raise ValueError(f"daily_pr_df is missing required columns: {missing}")

    dates = [_normalize_date_value(val) for val in daily_pr_df["date_utc"].tolist()]
    if len(dates) != len(set(dates)):
        raise ValueError("daily_pr_df must not contain duplicate date_utc values")

    pr_arr = _coerce_numeric_array_allowing_nonfinite(daily_pr_df["pr_tc"], "pr_tc")
    if np.isinf(pr_arr).any():
        raise ValueError("daily_pr_df['pr_tc'] must not contain Inf values")
    finite_mask = np.isfinite(pr_arr)
    if (pr_arr[finite_mask] < 0.0).any():
        raise ValueError("daily_pr_df['pr_tc'] must be non-negative (>= 0)")

    return pd.DataFrame(
        {
            "date_utc": dates,
            "valid_hours": _extract_valid_hours_column(daily_pr_df),
            "pr_tc": pr_arr,
            "has_fault_flag": _extract_fault_flag_column(daily_pr_df),
        }
    ).sort_values("date_utc", kind="mergesort", ignore_index=True)


def _classify_soiling_status(loss_pct: float) -> str:
    """Map non-negative soiling loss percentage to OK, WATCH, or CLEAN."""
    if loss_pct >= CLEAN_THRESHOLD_PCT:
        return STATUS_CLEAN
    if loss_pct >= WATCH_THRESHOLD_PCT:
        return STATUS_WATCH
    return STATUS_OK


@dataclass
class _SoilingCausalTracker:
    """Strictly causal day-by-day tracker for baseline establishment, recovery, and faults."""

    smooth_window_days: int
    baseline_window_days: int
    established_baseline_ref: Optional[float] = None
    recent_valid_prs: list[float] = field(default_factory=list)
    regime_points: list[tuple[Any, float]] = field(default_factory=list)
    pending_recovery: Optional[tuple[Any, float, float]] = None
    last_soiling_loss_pct: float = 0.0
    last_ref_pr: Optional[float] = None

    def __post_init__(self) -> None:
        if self.last_ref_pr is None:
            self.last_ref_pr = self.established_baseline_ref

    def _window_pr_smooth(self, cur_date: Any) -> float:
        window_vals = [
            pr for dt, pr in self.regime_points if 0 <= (cur_date - dt).days < self.smooth_window_days
        ]
        if not window_vals:
            return float(np.nan)
        return float(np.median(window_vals))

    def _outputs_from_smooth(
        self,
        cur_date: Any,
        valid_hours: int,
        pr_tc: float,
        *,
        is_recovery_event: bool = False,
        event: Optional[str] = None,
    ) -> dict[str, Any]:
        pr_smooth = self._window_pr_smooth(cur_date)
        if (
            self.established_baseline_ref is None
            or not np.isfinite(pr_smooth)
            or self.last_ref_pr is None
        ):
            return {
                "date_utc": cur_date,
                "valid_hours": valid_hours,
                "pr_tc": pr_tc,
                "pr_smooth": pr_smooth,
                "ref_pr": np.nan,
                "soiling_loss_pct": np.nan,
                "status": None,
                "is_recovery_event": is_recovery_event,
                "event": event,
                "is_baseline_ready": False,
            }

        ref_pr = float(self.last_ref_pr)
        loss_pct = (
            float(np.clip((1.0 - pr_smooth / ref_pr) * _MAX_PCT, 0.0, _MAX_PCT))
            if ref_pr > 0.0
            else 0.0
        )
        return {
            "date_utc": cur_date,
            "valid_hours": valid_hours,
            "pr_tc": pr_tc,
            "pr_smooth": pr_smooth,
            "ref_pr": ref_pr,
            "soiling_loss_pct": loss_pct,
            "status": _classify_soiling_status(loss_pct),
            "is_recovery_event": is_recovery_event,
            "event": event,
            "is_baseline_ready": True,
        }

    def _is_fault_day(self, cur_pr: float, has_fault_flag: bool) -> bool:
        if has_fault_flag:
            return True
        if len(self.recent_valid_prs) < _MIN_FAULT_HISTORY_DAYS:
            return False
        prior_mean = float(np.mean(self.recent_valid_prs[-_MIN_FAULT_HISTORY_DAYS:]))
        return prior_mean > 0.0 and cur_pr < (1.0 - FAULT_DROP_REL_THRESHOLD) * prior_mean

    def _handle_recovery(self, cur_date: Any, cur_pr: float) -> tuple[bool, Optional[str]]:
        if self.established_baseline_ref is None:
            self.regime_points.append((cur_date, cur_pr))
            self.recent_valid_prs.append(cur_pr)
            return False, None

        if self.pending_recovery is not None:
            cand_date, base_pr, cand_pr = self.pending_recovery
            self.pending_recovery = None
            confirm_threshold = base_pr + RECOVERY_CONFIRM_RETENTION * (cand_pr - base_pr)
            if cur_pr >= confirm_threshold:
                self.regime_points = [(cand_date, cand_pr), (cur_date, cur_pr)]
                self.recent_valid_prs.append(cur_pr)
                return True, EVENT_RECOVERY
            self.regime_points.append((cur_date, cur_pr))
            self.recent_valid_prs.append(cur_pr)
            return False, None

        if (
            self.last_soiling_loss_pct > 0.0
            and self.last_ref_pr is not None
            and self.last_ref_pr > 0.0
            and len(self.recent_valid_prs) >= 1
        ):
            base_pr = float(np.median(self.recent_valid_prs[-RECOVERY_LOOKBACK_DAYS:]))
            if ((cur_pr - base_pr) / self.last_ref_pr) >= RECOVERY_REL_STEP:
                self.pending_recovery = (cur_date, base_pr, cur_pr)

        self.regime_points.append((cur_date, cur_pr))
        self.recent_valid_prs.append(cur_pr)
        return False, None

    def step(
        self,
        cur_date: Any,
        valid_hours: int,
        pr_tc: float,
        has_fault_flag: bool,
    ) -> dict[str, Any]:
        """Advance state by one UTC day and emit causal soiling metrics."""
        if not np.isfinite(pr_tc):
            event = EVENT_FAULT_SUSPECT if has_fault_flag else None
            return self._outputs_from_smooth(cur_date, valid_hours, pr_tc, event=event)

        if self._is_fault_day(pr_tc, has_fault_flag):
            return self._outputs_from_smooth(
                cur_date, valid_hours, pr_tc, event=EVENT_FAULT_SUSPECT
            )

        is_recovery_event, event = self._handle_recovery(cur_date, pr_tc)

        if self.established_baseline_ref is None:
            if len(self.regime_points) < self.baseline_window_days:
                return self._outputs_from_smooth(
                    cur_date, valid_hours, pr_tc, is_recovery_event=is_recovery_event, event=event
                )
            self.established_baseline_ref = float(
                np.median([p for _, p in self.regime_points[: self.baseline_window_days]])
            )

        raw_regime_ref = float(
            np.median([p for _, p in self.regime_points[: self.baseline_window_days]])
        )
        ref_floor = self.established_baseline_ref * (1.0 - REF_FLOOR_MARGIN)
        ref_pr = max(raw_regime_ref, ref_floor)
        self.last_ref_pr = ref_pr

        row = self._outputs_from_smooth(
            cur_date, valid_hours, pr_tc, is_recovery_event=is_recovery_event, event=event
        )
        self.last_soiling_loss_pct = float(row["soiling_loss_pct"])
        return row


def evaluate_soiling_state(
    daily_pr_df: pd.DataFrame,
    config: Optional[PlantConfig] = None,
    *,
    baseline_ref: Optional[float] = None,
    smooth_window_days: int = SMOOTH_WINDOW_DAYS,
    baseline_window_days: int = BASELINE_WINDOW_DAYS,
) -> pd.DataFrame:
    """Evaluate strictly causal daily soiling loss, status, rain recovery, and faults."""
    if not isinstance(daily_pr_df, pd.DataFrame):
        raise TypeError(f"daily_pr_df must be a pandas DataFrame, got {type(daily_pr_df).__name__}")

    _validate_plant_config(config)
    smooth_days = _validate_positive_int(smooth_window_days, "smooth_window_days")
    baseline_days = _validate_positive_int(baseline_window_days, "baseline_window_days")
    init_baseline: Optional[float] = None
    if baseline_ref is not None:
        init_baseline = _validate_finite_float(baseline_ref, "baseline_ref", strictly_positive=True)

    ordered = _prepare_sorted_daily_pr(daily_pr_df)
    if ordered.empty:
        return pd.DataFrame(
            {
                "date_utc": pd.Series(dtype=object),
                "valid_hours": pd.Series(dtype="int64"),
                "pr_tc": pd.Series(dtype="float64"),
                "pr_smooth": pd.Series(dtype="float64"),
                "ref_pr": pd.Series(dtype="float64"),
                "soiling_loss_pct": pd.Series(dtype="float64"),
                "status": pd.Series(dtype=object),
                "is_recovery_event": pd.Series(dtype=bool),
                "event": pd.Series(dtype=object),
                "is_baseline_ready": pd.Series(dtype=bool),
            }
        ).loc[:, list(_SOILING_STATE_COLUMNS)]

    tracker = _SoilingCausalTracker(
        smooth_window_days=smooth_days,
        baseline_window_days=baseline_days,
        established_baseline_ref=init_baseline,
        last_ref_pr=init_baseline,
    )
    rows = [
        tracker.step(cur_date, int(valid_hours), float(pr_tc), bool(has_fault_flag))
        for cur_date, valid_hours, pr_tc, has_fault_flag in ordered[
            ["date_utc", "valid_hours", "pr_tc", "has_fault_flag"]
        ].itertuples(index=False, name=None)
    ]

    result = pd.DataFrame(
        {
            "date_utc": pd.Series([r["date_utc"] for r in rows], dtype=object),
            "valid_hours": pd.Series([r["valid_hours"] for r in rows], dtype="int64"),
            "pr_tc": pd.Series([r["pr_tc"] for r in rows], dtype="float64"),
            "pr_smooth": pd.Series([r["pr_smooth"] for r in rows], dtype="float64"),
            "ref_pr": pd.Series([r["ref_pr"] for r in rows], dtype="float64"),
            "soiling_loss_pct": pd.Series([r["soiling_loss_pct"] for r in rows], dtype="float64"),
            "status": pd.Series([r["status"] for r in rows], dtype=object),
            "is_recovery_event": pd.Series([r["is_recovery_event"] for r in rows], dtype=bool),
            "event": pd.Series([r["event"] for r in rows], dtype=object),
            "is_baseline_ready": pd.Series([r["is_baseline_ready"] for r in rows], dtype=bool),
        }
    ).loc[:, list(_SOILING_STATE_COLUMNS)]
    return result


def analyze_plant_soiling(
    hourly_df: pd.DataFrame,
    config: Optional[PlantConfig] = None,
    *,
    clip_margin: float = DEFAULT_CLIP_MARGIN,
    min_poa_wm2: float = DEFAULT_MIN_POA_WM2,
    min_valid_hours: int = MIN_VALID_HOURS_PER_DAY,
    baseline_ref: Optional[float] = None,
) -> pd.DataFrame:
    """Compute daily IEC 61724-1 PR_tc and evaluate causal daily soiling state end-to-end."""
    daily_pr = compute_daily_pr_tc(
        hourly_df,
        config,
        clip_margin=clip_margin,
        min_poa_wm2=min_poa_wm2,
        min_valid_hours=min_valid_hours,
    )
    return evaluate_soiling_state(daily_pr, config, baseline_ref=baseline_ref)
