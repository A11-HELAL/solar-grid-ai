"""Unit, boundary, scale-invariance, and AST purity tests for Room 2 physical validator."""

import ast
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

import solar_core
from solar_core.config import PlantConfig
from solar_core.validator import (
    CLEAR_SKY_ENHANCEMENT_FACTOR,
    DRIFT_CRITICAL_RATE,
    DRIFT_WARNING_RATE,
    NIGHT_NOISE_THRESHOLD_KW,
    RULE_H1_NAN_OR_INF,
    RULE_H2_NIGHT_ZERO,
    RULE_H3_NEGATIVE_CLIP,
    RULE_H4_CLEAR_SKY_CAP,
    RULE_H5_CAPACITY_CAP,
    RULE_NONE,
    RULE_S1_LOW_CLEAR_DAY_WARN,
    S1_MAX_CLOUD_COVER_PCT,
    S1_MIN_CLEAR_SKY_PU,
    S1_MIN_RATIO_OF_CLEAR_SKY,
    GuardrailResult,
    apply_guardrails,
    summarize_guardrail_health,
    validate_forecast_series,
)

CAP_KWP = 5.4
INV_KW = 5.0


# ---------------------------------------------------------------------------
# Exports and constants
# ---------------------------------------------------------------------------


def test_validator_public_exports_and_locked_constants() -> None:
    """Verify solar_core exports all validator symbols and locked threshold constants."""
    assert RULE_NONE == "NONE"
    assert RULE_H1_NAN_OR_INF == "H1_NAN_OR_INF"
    assert RULE_H2_NIGHT_ZERO == "H2_NIGHT_ZERO"
    assert RULE_H3_NEGATIVE_CLIP == "H3_NEGATIVE_CLIP"
    assert RULE_H4_CLEAR_SKY_CAP == "H4_CLEAR_SKY_CAP"
    assert RULE_H5_CAPACITY_CAP == "H5_CAPACITY_CAP"
    assert RULE_S1_LOW_CLEAR_DAY_WARN == "S1_LOW_CLEAR_DAY_WARN"
    assert NIGHT_NOISE_THRESHOLD_KW == 0.01
    assert CLEAR_SKY_ENHANCEMENT_FACTOR == 1.25
    assert S1_MIN_CLEAR_SKY_PU == 0.35
    assert S1_MAX_CLOUD_COVER_PCT == 20.0
    assert S1_MIN_RATIO_OF_CLEAR_SKY == 0.15
    assert DRIFT_WARNING_RATE == 0.05
    assert DRIFT_CRITICAL_RATE == 0.15

    for symbol in (
        "GuardrailResult",
        "apply_guardrails",
        "validate_forecast_series",
        "summarize_guardrail_health",
        "RULE_NONE",
        "RULE_H1_NAN_OR_INF",
        "RULE_H2_NIGHT_ZERO",
        "RULE_H3_NEGATIVE_CLIP",
        "RULE_H4_CLEAR_SKY_CAP",
        "RULE_H5_CAPACITY_CAP",
        "RULE_S1_LOW_CLEAR_DAY_WARN",
    ):
        assert symbol in solar_core.__all__
        assert hasattr(solar_core, symbol)


# ---------------------------------------------------------------------------
# Scalar guardrail rules H1-H5 and S1
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad_raw", [float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(
    ("clear_kw", "is_night", "inverter_kw", "capacity_kwp", "fallback_kw", "expected_final"),
    [
        (0.0, True, INV_KW, CAP_KWP, 2.5, 0.0),
        (3.0, False, INV_KW, CAP_KWP, 0.0, 0.0),
        (3.0, False, INV_KW, CAP_KWP, 2.1, 2.1),
        (3.0, False, INV_KW, CAP_KWP, 4.5, 3.75),  # fallback capped at 1.25 * 3.0 = 3.75
        (4.5, False, INV_KW, CAP_KWP, 6.0, 5.0),   # fallback capped at inverter 5.0 < 1.25 * 4.5
        (4.5, False, 5.2, 4.8, 5.1, 4.8),          # fallback capped at capacity 4.8 < inverter 5.2
        (0.0, False, INV_KW, CAP_KWP, 2.0, 0.0),   # fallback capped at 1.25 * 0.0 = 0.0
    ],
    ids=[
        "night_ignores_fallback",
        "day_default_zero",
        "day_valid_fallback",
        "day_clearsky_capped_fallback",
        "day_inverter_capped_fallback",
        "day_capacity_capped_fallback",
        "day_zero_clearsky_caps_fallback",
    ],
)
def test_h1_nonfinite_triggers_fallback_with_highest_priority(
    bad_raw: float,
    clear_kw: float,
    is_night: bool,
    inverter_kw: float,
    capacity_kwp: float,
    fallback_kw: float,
    expected_final: float,
) -> None:
    """H1 must catch NaN/+Inf/-Inf first, zero at night, and cap daytime fallback."""
    res = apply_guardrails(
        bad_raw,
        clear_kw,
        is_night,
        inverter_kw,
        capacity_kwp,
        cloud_cover=5.0,
        fallback_kw=fallback_kw,
    )
    assert res == GuardrailResult(
        final_kw=pytest.approx(expected_final),
        guardrail_activated=True,
        rule_hit=RULE_H1_NAN_OR_INF,
        fallback_used=True,
    )


@pytest.mark.parametrize(
    ("raw_kw", "expected_activated", "expected_rule"),
    [
        (0.0, False, RULE_NONE),
        (0.005, False, RULE_NONE),
        (-0.005, False, RULE_NONE),
        (0.01, False, RULE_NONE),
        (-0.01, False, RULE_NONE),
        (0.011, True, RULE_H2_NIGHT_ZERO),
        (-0.011, True, RULE_H2_NIGHT_ZERO),
        (0.05, True, RULE_H2_NIGHT_ZERO),
        (-0.05, True, RULE_H2_NIGHT_ZERO),
    ],
)
def test_h2_night_zeroing_respects_noise_threshold(
    raw_kw: float,
    expected_activated: bool,
    expected_rule: str,
) -> None:
    """H2 always forces 0.0 kW at night and flags only when |raw_model_kw| > 0.01 kW."""
    res = apply_guardrails(raw_kw, 0.0, True, INV_KW, CAP_KWP, cloud_cover=0.0)
    assert res.final_kw == 0.0
    assert res.guardrail_activated is expected_activated
    assert res.rule_hit == expected_rule
    assert res.fallback_used is False


@pytest.mark.parametrize("raw_kw", [-0.001, -0.5, -10.0])
def test_h3_daytime_negative_clips_to_zero(raw_kw: float) -> None:
    """H3 clips negative daytime predictions to 0.0 kW and supersedes S1."""
    res = apply_guardrails(raw_kw, 4.0, False, INV_KW, CAP_KWP, cloud_cover=0.0)
    assert res == GuardrailResult(
        final_kw=0.0,
        guardrail_activated=True,
        rule_hit=RULE_H3_NEGATIVE_CLIP,
        fallback_used=False,
    )


@pytest.mark.parametrize(
    ("raw_kw", "clear_kw", "inverter_kw", "capacity_kwp", "expected_final", "expected_activated", "expected_rule"),
    [
        (2.30, 2.0, INV_KW, CAP_KWP, 2.30, False, RULE_NONE),             # 1.15 * 2.0 passes unclipped
        (2.50, 2.0, INV_KW, CAP_KWP, 2.50, False, RULE_NONE),             # exact 1.25 * 2.0 boundary
        (2.60, 2.0, INV_KW, CAP_KWP, 2.50, True, RULE_H4_CLEAR_SKY_CAP),  # 1.30 * 2.0 -> 2.50
        (5.30, 4.5, INV_KW, CAP_KWP, 5.00, True, RULE_H5_CAPACITY_CAP),   # <= 1.25*4.5 (5.625) but > 5.0
        (5.80, 4.5, INV_KW, CAP_KWP, 5.00, True, RULE_H5_CAPACITY_CAP),   # H5 overrides H4 (5.625 -> 5.0)
        (4.90, 4.5, 5.2, 4.8, 4.80, True, RULE_H5_CAPACITY_CAP),          # min(inverter, capacity) governs
        (0.20, 0.0, INV_KW, CAP_KWP, 0.00, True, RULE_H4_CLEAR_SKY_CAP),  # daytime zero clear_sky caps positive raw
    ],
    ids=[
        "cloud_enhancement_1_15_passes",
        "exact_1_25_boundary_passes",
        "h4_clips_1_30_to_1_25",
        "h5_clips_above_inverter_within_h4",
        "h5_overrides_h4_when_both_exceeded",
        "h5_uses_min_of_inverter_and_capacity",
        "zero_clear_sky_caps_positive_daytime",
    ],
)
def test_h4_and_h5_ceiling_precedence_and_cloud_enhancement(
    raw_kw: float,
    clear_kw: float,
    inverter_kw: float,
    capacity_kwp: float,
    expected_final: float,
    expected_activated: bool,
    expected_rule: str,
) -> None:
    """Verify 1.25x cloud enhancement allowance and H5 hardware ceiling precedence over H4."""
    res = apply_guardrails(raw_kw, clear_kw, False, inverter_kw, capacity_kwp, cloud_cover=50.0)
    assert res == GuardrailResult(
        final_kw=pytest.approx(expected_final),
        guardrail_activated=expected_activated,
        rule_hit=expected_rule,
        fallback_used=False,
    )


@pytest.mark.parametrize(
    ("raw_kw", "clear_kw", "cloud_cover", "expected_rule"),
    [
        (0.28, 1.89, 19.9, RULE_S1_LOW_CLEAR_DAY_WARN),  # 1.89/5.4 == 0.35 pu, cloud < 20, 0.28 < 0.15*1.89=0.2835
        (0.00, 3.00, 0.0, RULE_S1_LOW_CLEAR_DAY_WARN),   # 0.00 daytime is not < 0 (no H3), so S1 triggers
        (0.00, 3.00, 50.0, RULE_NONE),                   # 0.00 daytime under clouds stays NONE
        (0.20, 3.00, 0.0, RULE_S1_LOW_CLEAR_DAY_WARN),
        (0.20, 1.88, 5.0, RULE_NONE),                    # clear_sky_pu < 0.35
        (0.20, 3.00, 20.0, RULE_NONE),                   # cloud_cover not < 20.0
        (0.45, 3.00, 5.0, RULE_NONE),                    # 0.45 == 0.15 * 3.00 (not <)
        (0.20, 3.00, None, RULE_NONE),                   # cloud_cover omitted
    ],
    ids=[
        "pu_exact_0_35_triggers",
        "zero_daytime_clear_sky_triggers_s1",
        "zero_daytime_cloudy_stays_none",
        "clear_day_low_pred_triggers",
        "below_0_35_pu_skips",
        "cloud_20_boundary_skips",
        "ratio_0_15_boundary_skips",
        "no_cloud_skips",
    ],
)
def test_s1_soft_suspicion_tags_without_mutating_prediction(
    raw_kw: float,
    clear_kw: float,
    cloud_cover: float | None,
    expected_rule: str,
) -> None:
    """S1 emits soft tag without changing final_kw or setting guardrail_activated=True."""
    res = apply_guardrails(raw_kw, clear_kw, False, INV_KW, CAP_KWP, cloud_cover=cloud_cover)
    assert res.final_kw == pytest.approx(raw_kw)
    assert res.guardrail_activated is False
    assert res.rule_hit == expected_rule
    assert res.fallback_used is False


# ---------------------------------------------------------------------------
# Scale invariance (MR6 / multi-plant readiness)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw_kw", "clear_kw", "is_night", "cloud_cover", "fallback_kw", "expected_rule"),
    [
        (2.5, 3.0, False, 30.0, 0.0, RULE_NONE),
        (float("nan"), 3.0, False, 10.0, 2.0, RULE_H1_NAN_OR_INF),
        (0.5, 0.0, True, 0.0, 0.0, RULE_H2_NIGHT_ZERO),
        (-0.5, 3.0, False, 10.0, 0.0, RULE_H3_NEGATIVE_CLIP),
        (2.8, 2.0, False, 40.0, 0.0, RULE_H4_CLEAR_SKY_CAP),
        (5.9, 4.5, False, 10.0, 0.0, RULE_H5_CAPACITY_CAP),
        (0.2, 3.0, False, 5.0, 0.0, RULE_S1_LOW_CLEAR_DAY_WARN),
    ],
    ids=["nominal", "h1", "h2", "h3", "h4", "h5", "s1"],
)
def test_guardrails_scale_invariance_under_doubled_plant_ratings(
    raw_kw: float,
    clear_kw: float,
    is_night: bool,
    cloud_cover: float,
    fallback_kw: float,
    expected_rule: str,
) -> None:
    """Doubling all plant and power quantities preserves rule_hit/flags and doubles final_kw."""
    base = apply_guardrails(
        raw_kw, clear_kw, is_night, INV_KW, CAP_KWP, cloud_cover=cloud_cover, fallback_kw=fallback_kw
    )
    doubled = apply_guardrails(
        2.0 * raw_kw,
        2.0 * clear_kw,
        is_night,
        2.0 * INV_KW,
        2.0 * CAP_KWP,
        cloud_cover=cloud_cover,
        fallback_kw=2.0 * fallback_kw,
    )
    assert base.rule_hit == expected_rule
    assert doubled.rule_hit == base.rule_hit
    assert doubled.guardrail_activated == base.guardrail_activated
    assert doubled.fallback_used == base.fallback_used
    assert doubled.final_kw == pytest.approx(2.0 * base.final_kw, rel=1e-12, abs=1e-12)


# ---------------------------------------------------------------------------
# Batch validation and drift health summary
# ---------------------------------------------------------------------------


def test_validate_forecast_series_matches_scalar_apply_guardrails_row_for_row() -> None:
    """Batch vectorized validation preserves index and matches scalar apply_guardrails."""
    cfg = PlantConfig()
    idx = pd.date_range("2025-06-01 00:00", periods=9, freq="1h", tz="UTC", name="ts_utc")
    raw = pd.Series([2.5, np.nan, np.inf, 0.005, 0.05, -0.2, 2.7, 5.8, 0.2], index=idx)
    clear = pd.Series([3.0, 3.0, 0.0, 0.0, 0.0, 3.0, 2.0, 4.5, 3.0], index=idx)
    night = pd.Series([False, False, True, True, True, False, False, False, False], index=idx)
    cloud = pd.Series([30.0, 10.0, 0.0, 0.0, 0.0, 10.0, 40.0, 10.0, 5.0], index=idx)
    fallback = pd.Series([1.0, 2.2, 2.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], index=idx)

    batch = validate_forecast_series(
        raw, clear, night, cfg, cloud_cover=cloud, fallback_kw=fallback
    )

    assert batch.index.equals(idx)
    assert list(batch.columns) == ["final_kw", "guardrail_activated", "rule_hit", "fallback_used"]
    assert batch["final_kw"].dtype == np.float64
    assert batch["guardrail_activated"].dtype == bool
    assert batch["fallback_used"].dtype == bool

    for i in range(len(idx)):
        expected = apply_guardrails(
            float(raw.iloc[i]),
            float(clear.iloc[i]),
            bool(night.iloc[i]),
            cfg.inverter_ac_cap_kw,
            cfg.capacity_kwp,
            cloud_cover=float(cloud.iloc[i]),
            fallback_kw=float(fallback.iloc[i]),
        )
        row = batch.iloc[i]
        assert float(row["final_kw"]) == pytest.approx(expected.final_kw)
        assert bool(row["guardrail_activated"]) is expected.guardrail_activated
        assert str(row["rule_hit"]) == expected.rule_hit
        assert bool(row["fallback_used"]) is expected.fallback_used

    assert batch["rule_hit"].tolist() == [
        RULE_NONE,
        RULE_H1_NAN_OR_INF,
        RULE_H1_NAN_OR_INF,
        RULE_NONE,
        RULE_H2_NIGHT_ZERO,
        RULE_H3_NEGATIVE_CLIP,
        RULE_H4_CLEAR_SKY_CAP,
        RULE_H5_CAPACITY_CAP,
        RULE_S1_LOW_CLEAR_DAY_WARN,
    ]


def test_validate_forecast_series_scalar_fallback_cross_tz_and_scale_invariance() -> None:
    """Support scalar fallback, cloud_cover=None, Darwin/UTC alignment, and 2x capacity scaling."""
    base_cfg = PlantConfig()
    doubled_cfg = PlantConfig(capacity_kwp=10.8, inverter_ac_cap_kw=10.0)
    idx_utc = pd.date_range("2025-06-01 01:00", periods=5, freq="1h", tz="UTC", name="ts_utc")
    idx_darwin = idx_utc.tz_convert("Australia/Darwin")

    raw = pd.Series([np.nan, -0.5, 2.8, 5.8, 0.2], index=idx_darwin)
    clear = pd.Series([3.0, 3.0, 2.0, 4.5, 3.0], index=idx_utc)
    night = pd.Series([False, False, False, False, False], index=idx_utc)

    base = validate_forecast_series(raw, clear, night, base_cfg, cloud_cover=None, fallback_kw=1.5)
    doubled = validate_forecast_series(
        2.0 * raw, 2.0 * clear, night, doubled_cfg, cloud_cover=None, fallback_kw=3.0
    )

    assert base.index.equals(idx_darwin)
    assert base["rule_hit"].tolist() == [
        RULE_H1_NAN_OR_INF,
        RULE_H3_NEGATIVE_CLIP,
        RULE_H4_CLEAR_SKY_CAP,
        RULE_H5_CAPACITY_CAP,
        RULE_NONE,  # S1 disabled when cloud_cover=None
    ]
    assert doubled["rule_hit"].tolist() == base["rule_hit"].tolist()
    assert doubled["guardrail_activated"].tolist() == base["guardrail_activated"].tolist()
    assert doubled["fallback_used"].tolist() == base["fallback_used"].tolist()
    np.testing.assert_allclose(doubled["final_kw"].to_numpy(), 2.0 * base["final_kw"].to_numpy(), rtol=1e-12)


@pytest.mark.parametrize(
    ("day_hours", "activated_day_hours", "expected_rate", "expected_status"),
    [
        (0, 0, 0.0, "OK"),
        (100, 5, 0.05, "OK"),          # exact 5.0% -> OK
        (1000, 51, 0.051, "WARNING"),  # 5.1% -> WARNING
        (100, 15, 0.15, "WARNING"),    # exact 15.0% -> WARNING
        (1000, 151, 0.151, "CRITICAL"),  # 15.1% -> CRITICAL
    ],
    ids=["zero_daytime", "exact_5pct_ok", "above_5pct_warning", "exact_15pct_warning", "above_15pct_critical"],
)
def test_summarize_guardrail_health_drift_thresholds_and_daytime_filtering(
    day_hours: int,
    activated_day_hours: int,
    expected_rate: float,
    expected_status: str,
) -> None:
    """Verify drift thresholds (0, 5.0%, 5.1%, 15.0%, 15.1%) and per-rule counts."""
    night_hours = 10
    total = day_hours + night_hours
    idx = pd.date_range("2025-06-01 00:00", periods=total, freq="1h", tz="UTC")
    is_night_series = pd.Series([True] * night_hours + [False] * day_hours, index=idx)

    activated = [True] * night_hours + [True] * activated_day_hours + [False] * (day_hours - activated_day_hours)
    rules = [RULE_H2_NIGHT_ZERO] * night_hours
    cycle_rules = (
        RULE_H1_NAN_OR_INF,
        RULE_H3_NEGATIVE_CLIP,
        RULE_H4_CLEAR_SKY_CAP,
        RULE_H5_CAPACITY_CAP,
    )
    expected_counts = {
        RULE_H1_NAN_OR_INF: 0,
        RULE_H2_NIGHT_ZERO: 0,  # night H2 excluded from daytime summary
        RULE_H3_NEGATIVE_CLIP: 0,
        RULE_H4_CLEAR_SKY_CAP: 0,
        RULE_H5_CAPACITY_CAP: 0,
        RULE_S1_LOW_CLEAR_DAY_WARN: 0,
    }
    for i in range(day_hours):
        if i < activated_day_hours:
            chosen = cycle_rules[i % len(cycle_rules)]
            rules.append(chosen)
            expected_counts[chosen] += 1
        elif i == activated_day_hours and day_hours > activated_day_hours:
            rules.append(RULE_S1_LOW_CLEAR_DAY_WARN)  # soft S1 does not count as activated
            expected_counts[RULE_S1_LOW_CLEAR_DAY_WARN] += 1
        else:
            rules.append(RULE_NONE)

    val_df = pd.DataFrame(
        {
            "final_kw": np.zeros(total, dtype="float64"),
            "guardrail_activated": pd.Series(activated, index=idx, dtype=bool),
            "rule_hit": pd.Series(rules, index=idx, dtype=object),
            "fallback_used": pd.Series(False, index=idx, dtype=bool),
        },
        index=idx,
    )
    summary = summarize_guardrail_health(val_df, is_night_series)

    assert summary["daytime_hours"] == day_hours
    assert summary["activated_hours"] == activated_day_hours
    assert summary["activation_rate"] == pytest.approx(expected_rate)
    assert summary["drift_status"] == expected_status
    assert summary["per_rule_counts"] == expected_counts


def test_summarize_guardrail_health_empty_frame_returns_zero_daytime_ok() -> None:
    """Empty validation DataFrame with matching empty is_night returns OK summary."""
    empty_idx = pd.DatetimeIndex([], tz="UTC")
    empty_df = pd.DataFrame(
        {
            "final_kw": pd.Series(dtype="float64", index=empty_idx),
            "guardrail_activated": pd.Series(dtype=bool, index=empty_idx),
            "rule_hit": pd.Series(dtype=object, index=empty_idx),
            "fallback_used": pd.Series(dtype=bool, index=empty_idx),
        },
        index=empty_idx,
    )
    summary = summarize_guardrail_health(empty_df, pd.Series(dtype=bool, index=empty_idx))
    assert summary["daytime_hours"] == 0
    assert summary["activated_hours"] == 0
    assert summary["activation_rate"] == 0.0
    assert summary["drift_status"] == "OK"


# ---------------------------------------------------------------------------
# Invalid input rejections and AST purity
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kwargs",
    [
        {"raw_model_kw": True},
        {"raw_model_kw": "1.0"},
        {"clear_sky_kw": True},
        {"clear_sky_kw": -0.1},
        {"clear_sky_kw": float("nan")},
        {"clear_sky_kw": float("inf")},
        {"is_night": 1},
        {"is_night": "False"},
        {"inverter_max_kw": True},
        {"inverter_max_kw": 0.0},
        {"inverter_max_kw": float("nan")},
        {"capacity_kwp": False},
        {"capacity_kwp": -5.4},
        {"cloud_cover": True},
        {"cloud_cover": -0.1},
        {"cloud_cover": 100.1},
        {"cloud_cover": float("inf")},
        {"fallback_kw": True},
        {"fallback_kw": -0.1},
        {"fallback_kw": float("nan")},
    ],
)
def test_apply_guardrails_rejects_invalid_types_and_bounds(kwargs: dict[str, Any]) -> None:
    """Reject booleans-as-floats, non-bool is_night, non-finite config, and out-of-range inputs."""
    params: dict[str, Any] = {
        "raw_model_kw": 2.0,
        "clear_sky_kw": 3.0,
        "is_night": False,
        "inverter_max_kw": INV_KW,
        "capacity_kwp": CAP_KWP,
        "cloud_cover": 10.0,
        "fallback_kw": 0.0,
    }
    params.update(kwargs)
    with pytest.raises(ValueError):
        apply_guardrails(**params)


@pytest.mark.parametrize(
    ("field", "bad_value", "exc_type"),
    [
        ("config", {"capacity_kwp": 5.4}, TypeError),
        ("clear", lambda idx: pd.Series([2.0, 3.0], index=idx.shift(1, freq="1h")), ValueError),
        ("clear", lambda idx: pd.Series([2.0, np.nan], index=idx), ValueError),
        ("night", lambda idx: pd.Series([0, 1], index=idx), ValueError),
        ("night", lambda idx: pd.Series([True, None], index=idx, dtype=object), ValueError),
        ("raw", lambda idx: pd.Series([True, False], index=idx), ValueError),
        ("raw", lambda idx: pd.Series([True, 1.0], index=idx, dtype=object), ValueError),
        ("raw", lambda idx: pd.Series(["1.0", "2.0"], index=idx), ValueError),
        ("empty", None, ValueError),
        ("cloud_cover", lambda idx: pd.Series([-1.0, 10.0], index=idx), ValueError),
        ("cloud_cover", lambda idx: pd.Series([10.0, 105.0], index=idx), ValueError),
        ("fallback_kw", lambda idx: pd.Series([-1.0, 1.0], index=idx), ValueError),
        ("fallback_kw", lambda idx: pd.Series([1.0, np.inf], index=idx), ValueError),
    ],
    ids=[
        "non_plant_config",
        "clear_index_mismatch",
        "clear_nan",
        "night_int_dtype",
        "night_object_null",
        "raw_bool_dtype",
        "raw_object_bool",
        "raw_string_dtype",
        "empty_series",
        "cloud_below_0",
        "cloud_above_100",
        "fallback_negative_series",
        "fallback_inf_series",
    ],
)
def test_validate_forecast_series_rejects_invalid_inputs(
    field: str,
    bad_value: Any,
    exc_type: type[Exception],
) -> None:
    """Reject misaligned indices, invalid dtypes, out-of-bounds series, and non-PlantConfig."""
    cfg = PlantConfig()
    idx = pd.date_range("2025-06-01 00:00", periods=2, freq="1h", tz="UTC")
    args: dict[str, Any] = {
        "raw_model_kw": pd.Series([1.0, 2.0], index=idx),
        "clear_sky_kw": pd.Series([2.0, 3.0], index=idx),
        "is_night": pd.Series([False, False], index=idx),
        "config": cfg,
    }
    if field == "empty":
        args["raw_model_kw"] = args["raw_model_kw"].iloc[0:0]
        args["clear_sky_kw"] = args["clear_sky_kw"].iloc[0:0]
        args["is_night"] = args["is_night"].iloc[0:0]
    elif field == "raw":
        args["raw_model_kw"] = bad_value(idx)
    elif field == "clear":
        args["clear_sky_kw"] = bad_value(idx)
    elif field == "night":
        args["is_night"] = bad_value(idx)
    elif field == "config":
        args["config"] = bad_value
    else:
        args[field] = bad_value(idx)

    with pytest.raises(exc_type):
        validate_forecast_series(**args)


def test_summarize_guardrail_health_rejects_invalid_inputs() -> None:
    """Reject non-DataFrames, missing columns, misaligned indices, and null rule hits."""
    idx = pd.date_range("2025-06-01 00:00", periods=2, freq="1h", tz="UTC")
    valid_df = pd.DataFrame(
        {"guardrail_activated": [False, False], "rule_hit": [RULE_NONE, RULE_NONE]},
        index=idx,
    )
    night = pd.Series([False, False], index=idx)

    with pytest.raises(TypeError):
        summarize_guardrail_health([{"guardrail_activated": False}], night)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="missing required columns"):
        summarize_guardrail_health(valid_df.drop(columns=["rule_hit"]), night)
    with pytest.raises(ValueError, match="index"):
        summarize_guardrail_health(valid_df, night.set_axis(idx.shift(1, freq="1h")))
    with pytest.raises(ValueError, match="missing values"):
        summarize_guardrail_health(valid_df.assign(rule_hit=[RULE_NONE, None]), night)


def test_validator_module_static_purity_ast(repo_root: Path) -> None:
    """Audit packages/solar_core/validator.py AST for zero DB, network, I/O, or clock calls."""
    validator_path = repo_root / "packages" / "solar_core" / "validator.py"
    tree = ast.parse(validator_path.read_text(encoding="utf-8"), filename=str(validator_path))

    forbidden_modules = {
        "requests",
        "httpx",
        "aiohttp",
        "urllib",
        "http",
        "socket",
        "sqlite3",
        "psycopg",
        "psycopg2",
        "sqlalchemy",
        "asyncpg",
        "pickle",
        "datetime",
        "time",
        "pathlib",
        "os",
        "io",
        "fastapi",
    }
    forbidden_calls = {"open", "now", "utcnow"}

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_pkg = alias.name.split(".")[0]
                assert root_pkg not in forbidden_modules, f"Forbidden import: {alias.name}"
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                root_pkg = node.module.split(".")[0]
                assert root_pkg not in forbidden_modules, f"Forbidden import from: {node.module}"
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                assert node.func.id not in forbidden_calls, f"Forbidden call: {node.func.id}"
            elif isinstance(node.func, ast.Attribute):
                assert node.func.attr not in forbidden_calls, f"Forbidden attr call: {node.func.attr}"
