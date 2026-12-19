"""Pure physical validation guardrails (H1-H5), soft alerts (S1), and drift summaries."""

from __future__ import annotations

import math
from numbers import Real
from typing import Any, NamedTuple, Optional

import numpy as np
import pandas as pd

from .config import PlantConfig
from .physics import _align_series_index, _validate_finite_float, _validate_numeric_series

RULE_NONE: str = "NONE"
RULE_H1_NAN_OR_INF: str = "H1_NAN_OR_INF"
RULE_H2_NIGHT_ZERO: str = "H2_NIGHT_ZERO"
RULE_H3_NEGATIVE_CLIP: str = "H3_NEGATIVE_CLIP"
RULE_H4_CLEAR_SKY_CAP: str = "H4_CLEAR_SKY_CAP"
RULE_H5_CAPACITY_CAP: str = "H5_CAPACITY_CAP"
RULE_S1_LOW_CLEAR_DAY_WARN: str = "S1_LOW_CLEAR_DAY_WARN"

NIGHT_NOISE_THRESHOLD_KW: float = 0.01
CLEAR_SKY_ENHANCEMENT_FACTOR: float = 1.25
S1_MIN_CLEAR_SKY_PU: float = 0.35
S1_MAX_CLOUD_COVER_PCT: float = 20.0
S1_MIN_RATIO_OF_CLEAR_SKY: float = 0.15
DRIFT_WARNING_RATE: float = 0.05
DRIFT_CRITICAL_RATE: float = 0.15

_MAX_CLOUD_COVER_PCT: float = 100.0
_TRACKED_RULES: tuple[str, ...] = (
    RULE_H1_NAN_OR_INF,
    RULE_H2_NIGHT_ZERO,
    RULE_H3_NEGATIVE_CLIP,
    RULE_H4_CLEAR_SKY_CAP,
    RULE_H5_CAPACITY_CAP,
    RULE_S1_LOW_CLEAR_DAY_WARN,
)
_DRIFT_STATUS_OK: str = "OK"
_DRIFT_STATUS_WARNING: str = "WARNING"
_DRIFT_STATUS_CRITICAL: str = "CRITICAL"
_VALIDATION_COLUMNS: tuple[str, ...] = (
    "final_kw",
    "guardrail_activated",
    "rule_hit",
    "fallback_used",
)

__all__ = [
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


CLEAR_SKY_HEADROOM_FACTOR: float = 1.1
H2_NOISE_THRESHOLD_KW: float = 0.01
S1_MIN_CLEAR_SKY_KW: float = 2.0
S1_MAX_CLOUD_COVER_PCT: float = 20.0
S1_MIN_PREDICTION_RATIO: float = 0.15


class GuardrailResult(NamedTuple):
    """Immutable outcome of scalar physical guardrail validation."""

    final_kw: float
    guardrail_activated: bool
    rule_hit: str | None
    fallback_used: bool


def _coerce_real_allowing_nonfinite(value: object, name: str) -> float:
    """Coerce a non-bool real scalar to float, keeping NaN/Inf for H1 handling."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number, got {type(value).__name__}")
    return float(value)


def _coerce_bool_scalar(value: object, name: str) -> bool:
    """Validate and return a strict boolean scalar (rejecting ints and strings)."""
    if not isinstance(value, (bool, np.bool_)):
        raise ValueError(f"{name} must be a boolean, got {type(value).__name__}")
    return bool(value)


def _validate_cloud_scalar(cloud_cover: Optional[float]) -> Optional[float]:
    """Validate optional scalar cloud cover percentage within [0.0, 100.0]."""
    if cloud_cover is None:
        return None
    cloud_clean = _validate_finite_float(cloud_cover, "cloud_cover", non_negative=True)
    if cloud_clean > _MAX_CLOUD_COVER_PCT:
        raise ValueError(f"cloud_cover must be <= {_MAX_CLOUD_COVER_PCT}, got {cloud_clean}")
    return cloud_clean


def _validate_bool_series(
    series: pd.Series,
    name: str,
    *,
    expected_index: Optional[pd.Index] = None,
    allow_empty: bool = False,
) -> pd.Series:
    """Validate a boolean pandas Series without NaNs and aligned to expected_index."""
    if not isinstance(series, pd.Series):
        raise ValueError(f"{name} must be a pandas Series, got {type(series).__name__}")
    if not allow_empty and len(series) == 0:
        raise ValueError(f"{name} must not be empty")

    target_index = (
        _align_series_index(series, name, expected_index)
        if expected_index is not None
        else series.index
    )
    if len(series) == 0:
        return pd.Series(dtype=bool, index=target_index, name=series.name)
    if pd.api.types.is_bool_dtype(series):
        if series.isna().any():
            raise ValueError(f"{name} must not contain missing values")
        return pd.Series(series.to_numpy(dtype=bool), index=target_index, dtype=bool, name=series.name)
    if series.dtype == object and series.map(lambda elem: isinstance(elem, (bool, np.bool_))).all():
        return pd.Series(series.to_numpy(dtype=bool), index=target_index, dtype=bool, name=series.name)
    raise ValueError(f"{name} must have boolean dtype, got {series.dtype}")


def _validate_raw_power_series(series: pd.Series, name: str) -> pd.Series:
    """Validate a non-empty numeric Series for raw model output, preserving NaN/Inf for H1."""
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
    try:
        numeric_array = series.to_numpy(dtype="float64", na_value=np.nan)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must contain numeric values: {exc}") from exc
    return pd.Series(numeric_array, index=series.index, dtype="float64", name=series.name)


def _apply_daytime_ceilings(
    raw_kw: float,
    clear_kw: float,
    inverter_kw: float,
    capacity_kwp: float,
    cloud_pct: Optional[float],
) -> GuardrailResult:
    """Apply H4 clear-sky cap, H5 hardware ceiling, and soft S1 suspicion check."""
    clear_sky_cap = CLEAR_SKY_ENHANCEMENT_FACTOR * clear_kw
    capacity_cap = min(inverter_kw, capacity_kwp)

    final_kw = raw_kw
    activated = False
    rule_hit = RULE_NONE

    if final_kw > clear_sky_cap:
        final_kw = clear_sky_cap
        activated = True
        rule_hit = RULE_H4_CLEAR_SKY_CAP

    if final_kw > capacity_cap:
        final_kw = capacity_cap
        activated = True
        rule_hit = RULE_H5_CAPACITY_CAP

    if not activated and cloud_pct is not None:
        clear_sky_pu = clear_kw / capacity_kwp
        if (
            clear_sky_pu >= S1_MIN_CLEAR_SKY_PU
            and cloud_pct < S1_MAX_CLOUD_COVER_PCT
            and final_kw < S1_MIN_RATIO_OF_CLEAR_SKY * clear_kw
        ):
            rule_hit = RULE_S1_LOW_CLEAR_DAY_WARN

    return GuardrailResult(
        final_kw=float(final_kw),
        guardrail_activated=activated,
        rule_hit=rule_hit,
        fallback_used=False,
    )


def apply_guardrails(
    raw_model_kw: float,
    clear_sky_kw: float,
    is_night: bool,
    inverter_max_kw: float,
    capacity_kwp: float,
    *,
    cloud_cover: Optional[float] = None,
    fallback_kw: float = 0.0,
) -> GuardrailResult:
    """Enforce hard physical guardrails H1-H5 and soft check S1 in priority order.

    Priority: ``H1_NAN_OR_INF`` > ``H2_NIGHT_ZERO`` > ``H3_NEGATIVE_CLIP`` >
    ``H5_CAPACITY_CAP`` / ``H4_CLEAR_SKY_CAP`` > ``S1_LOW_CLEAR_DAY_WARN`` (tag only).

    Raises
    ------
    ValueError
        If non-finite/negative/invalid physical bounds or boolean-as-float arguments
        are supplied for configuration, clear-sky, fallback, or cloud inputs.
    """
    raw_val = _coerce_real_allowing_nonfinite(raw_model_kw, "raw_model_kw")
    clear_clean = _validate_finite_float(clear_sky_kw, "clear_sky_kw", non_negative=True)
    night_flag = _coerce_bool_scalar(is_night, "is_night")
    inverter_clean = _validate_finite_float(inverter_max_kw, "inverter_max_kw", strictly_positive=True)
    capacity_clean = _validate_finite_float(capacity_kwp, "capacity_kwp", strictly_positive=True)
    cloud_clean = _validate_cloud_scalar(cloud_cover)
    fallback_clean = _validate_finite_float(fallback_kw, "fallback_kw", non_negative=True)

    if not math.isfinite(raw_val):
        day_fallback = min(
            fallback_clean,
            inverter_clean,
            capacity_clean,
            CLEAR_SKY_ENHANCEMENT_FACTOR * clear_clean,
        )
        final_kw = 0.0 if night_flag else max(0.0, day_fallback)
        return GuardrailResult(
            final_kw=float(final_kw),
            guardrail_activated=True,
            rule_hit=RULE_H1_NAN_OR_INF,
            fallback_used=True,
        )

    if night_flag:
        activated = abs(raw_val) > NIGHT_NOISE_THRESHOLD_KW
        return GuardrailResult(
            final_kw=0.0,
            guardrail_activated=activated,
            rule_hit=RULE_H2_NIGHT_ZERO if activated else RULE_NONE,
            fallback_used=False,
        )

    if raw_val < 0.0:
        return GuardrailResult(
            final_kw=0.0,
            guardrail_activated=True,
            rule_hit=RULE_H3_NEGATIVE_CLIP,
            fallback_used=False,
        )

    return _apply_daytime_ceilings(raw_val, clear_clean, inverter_clean, capacity_clean, cloud_clean)


def _resolve_cloud_array(
    cloud_cover: Optional[pd.Series],
    expected_index: pd.Index,
) -> Optional[np.ndarray]:
    """Validate optional batch cloud cover series within [0.0, 100.0] and return float64 array."""
    if cloud_cover is None:
        return None
    cloud_series = _validate_numeric_series(
        cloud_cover, "cloud_cover", expected_index=expected_index, non_negative=True
    )
    cloud_arr = cloud_series.to_numpy(dtype="float64")
    if (cloud_arr > _MAX_CLOUD_COVER_PCT).any():
        raise ValueError(f"cloud_cover must be <= {_MAX_CLOUD_COVER_PCT}")
    return cloud_arr


def _resolve_fallback_array(
    fallback_kw: pd.Series | float,
    expected_index: pd.Index,
) -> np.ndarray:
    """Validate scalar or Series fallback_kw and return aligned float64 array."""
    if isinstance(fallback_kw, pd.Series):
        return _validate_numeric_series(
            fallback_kw, "fallback_kw", expected_index=expected_index, non_negative=True
        ).to_numpy(dtype="float64")
    fallback_scalar = _validate_finite_float(fallback_kw, "fallback_kw", non_negative=True)
    return np.full(len(expected_index), fallback_scalar, dtype="float64")


def _vectorize_guardrails(
    raw_arr: np.ndarray,
    clear_arr: np.ndarray,
    night_arr: np.ndarray,
    fallback_arr: np.ndarray,
    cloud_arr: Optional[np.ndarray],
    config: PlantConfig,
    index: pd.Index,
) -> pd.DataFrame:
    """Compute H1-H5 and S1 outcomes vectorized over pre-validated numpy arrays."""
    is_h1 = ~np.isfinite(raw_arr)
    is_h2 = (~is_h1) & night_arr
    h2_active = is_h2 & (np.abs(raw_arr) > NIGHT_NOISE_THRESHOLD_KW)

    day_finite = (~is_h1) & (~night_arr)
    is_h3 = day_finite & (raw_arr < 0.0)
    day_nonneg = day_finite & (~is_h3)

    clear_cap = CLEAR_SKY_ENHANCEMENT_FACTOR * clear_arr
    cap_limit = min(config.inverter_ac_cap_kw, config.capacity_kwp)

    h1_day = np.clip(np.minimum(fallback_arr, np.minimum(cap_limit, clear_cap)), 0.0, None)
    h1_final = np.where(night_arr, 0.0, h1_day)

    h4_hit = day_nonneg & (raw_arr > clear_cap)
    after_h4 = np.where(h4_hit, clear_cap, raw_arr)
    h5_hit = day_nonneg & (after_h4 > cap_limit)
    pos_final = np.where(h5_hit, cap_limit, after_h4)
    pos_activated = h4_hit | h5_hit

    if cloud_arr is not None:
        is_s1 = (
            day_nonneg
            & (~pos_activated)
            & ((clear_arr / config.capacity_kwp) >= S1_MIN_CLEAR_SKY_PU)
            & (cloud_arr < S1_MAX_CLOUD_COVER_PCT)
            & (pos_final < S1_MIN_RATIO_OF_CLEAR_SKY * clear_arr)
        )
    else:
        is_s1 = np.zeros(len(index), dtype=bool)

    final_kw = np.where(is_h1, h1_final, np.where(is_h2 | is_h3, 0.0, pos_final))
    guardrail_activated = is_h1 | h2_active | is_h3 | pos_activated

    rule_hit = np.full(len(index), RULE_NONE, dtype=object)
    rule_hit[is_s1] = RULE_S1_LOW_CLEAR_DAY_WARN
    rule_hit[h4_hit & (~h5_hit)] = RULE_H4_CLEAR_SKY_CAP
    rule_hit[h5_hit] = RULE_H5_CAPACITY_CAP
    rule_hit[is_h3] = RULE_H3_NEGATIVE_CLIP
    rule_hit[h2_active] = RULE_H2_NIGHT_ZERO
    rule_hit[is_h1] = RULE_H1_NAN_OR_INF

    return pd.DataFrame(
        {
            "final_kw": final_kw.astype("float64"),
            "guardrail_activated": guardrail_activated.astype(bool),
            "rule_hit": pd.Series(rule_hit, index=index, dtype=object),
            "fallback_used": is_h1.astype(bool),
        },
        index=index,
    ).loc[:, list(_VALIDATION_COLUMNS)]


def validate_forecast_series(
    raw_model_kw: pd.Series,
    clear_sky_kw: pd.Series,
    is_night: pd.Series,
    config: PlantConfig,
    *,
    cloud_cover: Optional[pd.Series] = None,
    fallback_kw: pd.Series | float = 0.0,
) -> pd.DataFrame:
    """Apply physical guardrails H1-H5 and S1 vectorized across aligned forecast series.

    Parameters
    ----------
    raw_model_kw : pd.Series
        Raw model AC power forecast in kW (may contain NaN/Inf, handled by H1).
    clear_sky_kw : pd.Series
        Calibrated clear-sky ceiling in kW, aligned to ``raw_model_kw.index``.
    is_night : pd.Series
        Boolean night mask aligned to ``raw_model_kw.index``.
    config : PlantConfig
        Immutable plant configuration providing ``inverter_ac_cap_kw`` and ``capacity_kwp``.
    cloud_cover : Optional[pd.Series], default None
        Optional cloud cover percentage in ``[0.0, 100.0]`` enabling soft check S1.
    fallback_kw : pd.Series | float, default 0.0
        Deterministic daytime fallback kW used when H1 triggers.

    Returns
    -------
    pd.DataFrame
        DataFrame preserving ``raw_model_kw.index`` with columns
        ``['final_kw', 'guardrail_activated', 'rule_hit', 'fallback_used']``.

    Raises
    ------
    TypeError
        If ``config`` is not a ``PlantConfig``.
    ValueError
        If inputs are empty, non-numeric/boolean, out of bounds, or index-misaligned.
    """
    if not isinstance(config, PlantConfig):
        raise TypeError(f"config must be a PlantConfig, got {type(config).__name__}")
    _validate_finite_float(config.inverter_ac_cap_kw, "config.inverter_ac_cap_kw", strictly_positive=True)
    _validate_finite_float(config.capacity_kwp, "config.capacity_kwp", strictly_positive=True)

    raw_series = _validate_raw_power_series(raw_model_kw, "raw_model_kw")
    index = raw_series.index
    clear_series = _validate_numeric_series(
        clear_sky_kw, "clear_sky_kw", expected_index=index, non_negative=True
    )
    night_series = _validate_bool_series(is_night, "is_night", expected_index=index)
    cloud_arr = _resolve_cloud_array(cloud_cover, index)
    fallback_arr = _resolve_fallback_array(fallback_kw, index)

    return _vectorize_guardrails(
        raw_series.to_numpy(dtype="float64"),
        clear_series.to_numpy(dtype="float64"),
        night_series.to_numpy(dtype=bool),
        fallback_arr,
        cloud_arr,
        config,
        index,
    )


def _classify_drift_status(activation_rate: float) -> str:
    """Map daytime guardrail activation rate to OK, WARNING, or CRITICAL."""
    if activation_rate > DRIFT_CRITICAL_RATE:
        return _DRIFT_STATUS_CRITICAL
    if activation_rate > DRIFT_WARNING_RATE:
        return _DRIFT_STATUS_WARNING
    return _DRIFT_STATUS_OK


def summarize_guardrail_health(
    validation_df: pd.DataFrame,
    is_night: pd.Series,
) -> dict[str, Any]:
    """Summarize daytime guardrail activation rate, per-rule counts, and drift status.

    Evaluates daytime rows (``~is_night``) only. ``drift_status`` is ``"CRITICAL"``
    when ``activation_rate > 0.15``, ``"WARNING"`` when ``> 0.05``, else ``"OK"``.

    Raises
    ------
    TypeError
        If ``validation_df`` is not a pandas DataFrame.
    ValueError
        If required columns are missing, ``rule_hit`` contains nulls, or ``is_night``
        is invalid or misaligned.
    """
    if not isinstance(validation_df, pd.DataFrame):
        raise TypeError(
            f"validation_df must be a pandas DataFrame, got {type(validation_df).__name__}"
        )
    missing = sorted({"guardrail_activated", "rule_hit"} - set(validation_df.columns))
    if missing:
        raise ValueError(f"validation_df is missing required columns: {missing}")

    night_series = _validate_bool_series(
        is_night, "is_night", expected_index=validation_df.index, allow_empty=True
    )
    activated_series = _validate_bool_series(
        validation_df["guardrail_activated"],
        "guardrail_activated",
        expected_index=validation_df.index,
        allow_empty=True,
    )
    if validation_df["rule_hit"].isna().any():
        raise ValueError("validation_df['rule_hit'] must not contain missing values")

    day_mask = ~night_series.to_numpy(dtype=bool)
    daytime_hours = int(day_mask.sum())

    per_rule_counts: dict[str, int] = {rule: 0 for rule in _TRACKED_RULES}
    if daytime_hours == 0:
        return {
            "daytime_hours": 0,
            "activated_hours": 0,
            "activation_rate": 0.0,
            "per_rule_counts": per_rule_counts,
            "drift_status": _DRIFT_STATUS_OK,
        }

    activated_hours = int(activated_series.to_numpy(dtype=bool)[day_mask].sum())
    activation_rate = float(activated_hours / daytime_hours)

    day_rule_counts = validation_df.loc[day_mask, "rule_hit"].astype(str).value_counts()
    for rule in _TRACKED_RULES:
        per_rule_counts[rule] = int(day_rule_counts.get(rule, 0))

    return {
        "daytime_hours": daytime_hours,
        "activated_hours": activated_hours,
        "activation_rate": activation_rate,
        "per_rule_counts": per_rule_counts,
        "drift_status": _classify_drift_status(activation_rate),
    }
