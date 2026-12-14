"""Deterministic physical guardrails for solar-power model predictions."""

from __future__ import annotations

import math
from numbers import Real
from typing import NamedTuple


CLEAR_SKY_HEADROOM_FACTOR: float = 1.1
H2_NOISE_THRESHOLD_KW: float = 0.01
S1_MIN_CLEAR_SKY_KW: float = 2.0
S1_MAX_CLOUD_COVER_PCT: float = 20.0
S1_MIN_PREDICTION_RATIO: float = 0.15


class GuardrailResult(NamedTuple):
    """Validated prediction and the intervention metadata persisted by the worker."""

    final_kw: float
    guardrail_activated: bool
    rule_hit: str | None
    fallback_used: bool


def _finite_real(value: object, name: str) -> float:
    """Return a finite float from a real scalar, rejecting booleans and other types."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number, got {type(value).__name__}")

    try:
        numeric = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a finite real number") from exc

    if not math.isfinite(numeric):
        raise ValueError(f"{name} must be finite, got {numeric}")
    return numeric


def _model_output(value: object) -> float:
    """Convert a model output to float while allowing NaN/Inf for H1 handling."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"raw_model_kw must be a real number, got {type(value).__name__}")

    try:
        return float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError("raw_model_kw must be a numeric scalar") from exc


def apply_guardrails(
    raw_model_kw: float,
    clear_sky_kw: float,
    is_night: bool,
    inverter_max_kw: float,
    capacity_kwp: float,
    *,
    cloud_cover: float | None = None,
) -> GuardrailResult:
    """Apply H1-H5 physical limits and, when cloud cover is provided, S1 warning.

    H1 replaces a non-finite model output with the deterministic reference value:
    zero at night, otherwise the clear-sky reference power limited by the inverter
    and array nameplate ratings. H2-H5 are applied in specification order.

    S1 is informational only. It is evaluated only when no hard guardrail has
    activated, and it never changes ``final_kw``. ``cloud_cover`` is optional to
    retain compatibility with callers that only provide the original five inputs.

    Raises:
        ValueError: If a required physical input is invalid or outside its domain.
    """
    if not isinstance(is_night, bool):
        # NumPy's scalar boolean is accepted without making NumPy a runtime import.
        if type(is_night).__name__ in {"bool", "bool_"} and type(is_night).__module__.startswith("numpy"):
            is_night = bool(is_night)
        else:
            raise ValueError(f"is_night must be a boolean, got {type(is_night).__name__}")

    clear_sky = _finite_real(clear_sky_kw, "clear_sky_kw")
    inverter_cap = _finite_real(inverter_max_kw, "inverter_max_kw")
    array_capacity = _finite_real(capacity_kwp, "capacity_kwp")

    if clear_sky < 0.0:
        raise ValueError(f"clear_sky_kw must be non-negative, got {clear_sky}")
    if inverter_cap <= 0.0:
        raise ValueError(f"inverter_max_kw must be positive, got {inverter_cap}")
    if array_capacity <= 0.0:
        raise ValueError(f"capacity_kwp must be positive, got {array_capacity}")

    cloud: float | None = None
    if cloud_cover is not None:
        cloud = _finite_real(cloud_cover, "cloud_cover")
        if not 0.0 <= cloud <= 100.0:
            raise ValueError(f"cloud_cover must be within [0.0, 100.0], got {cloud}")
    raw = _model_output(raw_model_kw)
    capacity_limit = min(inverter_cap, array_capacity)

    # H1: a non-finite model result cannot be passed through as a forecast.
    if not math.isfinite(raw):
        fallback = 0.0 if is_night else min(clear_sky, capacity_limit)
        return GuardrailResult(
            final_kw=float(fallback),
            guardrail_activated=True,
            rule_hit="H1_NAN_OR_INF",
            fallback_used=True,
        )

    # H2: nighttime output is zero regardless of model output sign.
    if is_night and raw != 0.0:
        return GuardrailResult(
            final_kw=0.0,
            guardrail_activated=abs(raw) > H2_NOISE_THRESHOLD_KW,
            rule_hit="H2_NIGHT_ZERO",
            fallback_used=False,
        )

    final_kw = raw
    guardrail_activated = False
    rule_hit: str | None = None

    # H3: negative generation is physically invalid.
    if final_kw < 0.0:
        final_kw = 0.0
        guardrail_activated = True
        rule_hit = "H3_NEGATIVE_CLIP"

    # H4: preserve the 10% clear-sky headroom allowed by the modeling contract.
    clear_sky_limit = CLEAR_SKY_HEADROOM_FACTOR * clear_sky
    if final_kw > clear_sky_limit:
        final_kw = clear_sky_limit
        guardrail_activated = True
        if rule_hit is None:
            rule_hit = "H4_CLEAR_SKY_CAP"

    # H5: the stricter of inverter and DC nameplate ratings is authoritative.
    if final_kw > capacity_limit:
        final_kw = capacity_limit
        guardrail_activated = True
        if rule_hit is None:
            rule_hit = "H5_CAPACITY_CAP"

    # S1 only raises a warning; it deliberately does not alter the prediction.
    if (
        rule_hit is None
        and not is_night
        and cloud is not None
        and clear_sky >= S1_MIN_CLEAR_SKY_KW
        and cloud < S1_MAX_CLOUD_COVER_PCT
        and final_kw < S1_MIN_PREDICTION_RATIO * clear_sky
    ):
        rule_hit = "S1_LOW_CLEAR_DAY_WARN"

    return GuardrailResult(
        final_kw=float(final_kw),
        guardrail_activated=guardrail_activated,
        rule_hit=rule_hit,
        fallback_used=False,
    )


__all__ = [
    "CLEAR_SKY_HEADROOM_FACTOR",
    "H2_NOISE_THRESHOLD_KW",
    "S1_MIN_CLEAR_SKY_KW",
    "S1_MAX_CLOUD_COVER_PCT",
    "S1_MIN_PREDICTION_RATIO",
    "GuardrailResult",
    "apply_guardrails",
]
