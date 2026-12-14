"""Pure physical validation guards (H1-H5) and health anomaly checks."""

import math
from typing import NamedTuple


class GuardrailResult(NamedTuple):
    final_kw: float
    guardrail_activated: bool
    rule_hit: str
    fallback_used: bool


def apply_guardrails(
    raw_model_kw: float,
    clear_sky_kw: float,
    is_night: bool,
    inverter_max_kw: float,
    capacity_kwp: float,
) -> GuardrailResult:
    """Enforce hard physical guardrails H1 through H5."""
    # H1: model output must be usable before any arithmetic is performed.
    # There is no model-specific fallback available to this pure function, so
    # zero is the safe finite value and callers are told to use their fallback.
    if not math.isfinite(raw_model_kw):
        return GuardrailResult(
            final_kw=0.0,
            guardrail_activated=True,
            rule_hit="H1_NAN_OR_INF",
            fallback_used=True,
        )

    # H2: nighttime production is exactly zero.  A zero prediction already
    # satisfies the rule and should not be reported as an intervention.
    if is_night and raw_model_kw > 0.0:
        return GuardrailResult(
            final_kw=0.0,
            guardrail_activated=True,
            rule_hit="H2_NIGHT_ZERO",
            fallback_used=False,
        )

    # H3: predictions cannot be negative.
    if raw_model_kw < 0.0:
        return GuardrailResult(
            final_kw=0.0,
            guardrail_activated=True,
            rule_hit="H3_NEGATIVE_CLIP",
            fallback_used=False,
        )

    # H4: allow a documented 10% headroom above clear-sky power.
    final_kw = raw_model_kw
    rule_hit = ""
    clear_sky_cap = 1.1 * clear_sky_kw
    if final_kw > clear_sky_cap:
        final_kw = clear_sky_cap
        rule_hit = "H4_CLEAR_SKY_CAP"

    # H5: enforce both the inverter and nameplate ceilings.  This check is
    # intentionally after H4 so both ceilings are enforced when they overlap.
    capacity_cap = min(inverter_max_kw, capacity_kwp)
    if final_kw > capacity_cap:
        return GuardrailResult(
            final_kw=capacity_cap,
            guardrail_activated=True,
            rule_hit="H5_CAPACITY_CAP",
            fallback_used=False,
        )

    if rule_hit:
        return GuardrailResult(
            final_kw=final_kw,
            guardrail_activated=True,
            rule_hit=rule_hit,
            fallback_used=False,
        )

    return GuardrailResult(
        final_kw=raw_model_kw,
        guardrail_activated=False,
        rule_hit="",
        fallback_used=False,
    )
