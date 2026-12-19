"""Unit, IEC 61724-1 math, MR7/MR8, causal recovery, fault, and AST tests for solar_core.soiling."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

import solar_core
from solar_core.config import PlantConfig
from solar_core.physics import calculate_faiman_cell_temperature
from solar_core.sim import (
    SOILING_RATE_CLEAN,
    SOILING_RATE_HEAVY,
    SOILING_RATE_MODERATE,
    generate_synthetic_profile,
)
from solar_core.soiling import (
    BASELINE_WINDOW_DAYS,
    CLEAN_THRESHOLD_PCT,
    DEFAULT_CLIP_MARGIN,
    DEFAULT_MIN_POA_WM2,
    DIAGNOSTIC_BASELINE_RATIO_MIN,
    EVENT_FAULT_SUSPECT,
    EVENT_RECOVERY,
    FAULT_DROP_REL_THRESHOLD,
    MIN_VALID_HOURS_PER_DAY,
    RECOVERY_CONFIRM_RETENTION,
    RECOVERY_LOOKBACK_DAYS,
    RECOVERY_REL_STEP,
    REF_FLOOR_MARGIN,
    SMOOTH_WINDOW_DAYS,
    STATUS_CLEAN,
    STATUS_OK,
    STATUS_WATCH,
    STC_IRRADIANCE_WM2,
    WATCH_THRESHOLD_PCT,
    analyze_plant_soiling,
    compute_daily_pr_tc,
    evaluate_soiling_state,
)


def _daily_frame(
    prs: list[float],
    *,
    start: str = "2025-05-01",
    valid_hours: int = 6,
    has_fault_flags: list[bool] | None = None,
) -> pd.DataFrame:
    dates = pd.date_range(start, periods=len(prs), freq="1D", tz="UTC").date
    return pd.DataFrame(
        {
            "date_utc": dates,
            "valid_hours": [valid_hours if np.isfinite(p) else 0 for p in prs],
            "pr_tc": prs,
            "has_fault_flag": has_fault_flags if has_fault_flags is not None else [False] * len(prs),
        }
    )


# ---------------------------------------------------------------------------
# Exports & IEC 61724-1 daily PR_tc
# ---------------------------------------------------------------------------


def test_soiling_public_exports_and_locked_constants() -> None:
    """Verify public exports and locked IEC 61724-1 / state-machine constants."""
    assert STATUS_OK == "OK"
    assert STATUS_WATCH == "WATCH"
    assert STATUS_CLEAN == "CLEAN"
    assert EVENT_RECOVERY == "recovery"
    assert EVENT_FAULT_SUSPECT == "fault_suspect"
    assert DEFAULT_CLIP_MARGIN == 0.01
    assert DEFAULT_MIN_POA_WM2 == 500.0
    assert MIN_VALID_HOURS_PER_DAY == 4
    assert SMOOTH_WINDOW_DAYS == 7
    assert BASELINE_WINDOW_DAYS == 14
    assert REF_FLOOR_MARGIN == 0.015
    assert WATCH_THRESHOLD_PCT == 2.0
    assert CLEAN_THRESHOLD_PCT == 4.0
    assert RECOVERY_REL_STEP == 0.02
    assert RECOVERY_CONFIRM_RETENTION == 0.5
    assert RECOVERY_LOOKBACK_DAYS == 3
    assert FAULT_DROP_REL_THRESHOLD == 0.10
    assert STC_IRRADIANCE_WM2 == 1000.0
    assert DIAGNOSTIC_BASELINE_RATIO_MIN == 0.90

    for symbol in (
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
    ):
        assert symbol in solar_core.__all__
        assert hasattr(solar_core, symbol)


def test_compute_daily_pr_tc_hand_calculated_thermal_invariance_and_immutability() -> None:
    """Verify exact PR_tc equation, thermal invariance (45 C vs 15 C), and input immutability."""
    cfg = PlantConfig()
    # Day 1 (Hot 45 C): 4 eligible hours >= 500 W/m2 + 1 low POA + 1 clipped hour >= 4.95 kW.
    # Day 2 (Cool 15 C): 4 eligible hours >= 500 W/m2 with identical POA.
    poa_day_hot = np.array([300.0, 600.0, 800.0, 900.0, 700.0, 1000.0])
    poa_day_cool = np.array([300.0, 600.0, 800.0, 850.0, 700.0, 900.0])
    idx_1 = pd.date_range("2025-01-15 00:00", periods=6, freq="1h", tz="UTC")
    idx_2 = pd.date_range("2025-07-15 00:00", periods=6, freq="1h", tz="UTC")
    times = idx_1.append(idx_2)

    t_mod_1 = np.full(6, 45.0)
    t_mod_2 = np.full(6, 15.0)
    t_mod = np.concatenate([t_mod_1, t_mod_2])
    poa = np.concatenate([poa_day_hot, poa_day_cool])
    thermal = 1.0 + cfg.gamma_per_c * (t_mod - cfg.ref_temp_c)
    true_pr = 0.92
    power = true_pr * cfg.capacity_kwp * (poa / 1000.0) * thermal
    # Inject a clipped hour on Day 1 (hour 5) that must be excluded (< 4.95 kW).
    power[5] = 4.95

    df_idx = pd.DataFrame(
        {"power_kw": power, "poa_wm2": poa, "temp_module_c": t_mod},
        index=times.rename("ts_utc"),
    )
    snapshot = df_idx.copy(deep=True)
    res_idx = compute_daily_pr_tc(df_idx, cfg)
    pd.testing.assert_frame_equal(df_idx, snapshot)

    df_col = df_idx.reset_index()
    res_col = compute_daily_pr_tc(df_col, cfg)
    pd.testing.assert_frame_equal(res_idx, res_col)

    assert list(res_idx.columns) == ["date_utc", "valid_hours", "pr_tc", "is_valid_day", "has_fault_flag"]
    assert res_idx["valid_hours"].tolist() == [4, 5]
    assert res_idx["is_valid_day"].tolist() == [True, True]
    assert res_idx["has_fault_flag"].tolist() == [False, False]
    np.testing.assert_allclose(res_idx["pr_tc"].to_numpy(), [true_pr, true_pr], rtol=1e-12)


def test_compute_daily_pr_tc_relative_clip_margin_and_2x_scale_invariance() -> None:
    """Enforce relative clip ceiling (4.95 vs 9.90 kW) and MR6 2x capacity scale invariance."""
    base_cfg = PlantConfig(capacity_kwp=5.4, inverter_ac_cap_kw=5.0)
    doubled_cfg = PlantConfig(capacity_kwp=10.8, inverter_ac_cap_kw=10.0)
    times = pd.date_range("2025-03-21 01:00", periods=5, freq="1h", tz="UTC")

    # Last row sits at exact ceiling 4.95 kW (excluded); rows 0-3 sit below ceiling.
    power_base = np.array([3.0, 3.5, 4.94, 3.8, 4.95])
    poa = np.full(5, 800.0)
    temp_mod = np.full(5, 25.0)

    df_base = pd.DataFrame({"power_kw": power_base, "poa_wm2": poa, "temp_module_c": temp_mod}, index=times)
    df_doubled = pd.DataFrame(
        {"power_kw": 2.0 * power_base, "poa_wm2": poa, "temp_module_c": temp_mod},
        index=times,
    )

    out_base = compute_daily_pr_tc(df_base, base_cfg)
    out_doubled = compute_daily_pr_tc(df_doubled, doubled_cfg)

    assert out_base["valid_hours"].iloc[0] == 4
    assert out_doubled["valid_hours"].iloc[0] == 4
    assert out_doubled["pr_tc"].iloc[0] == pytest.approx(out_base["pr_tc"].iloc[0], rel=1e-12)


def test_compute_daily_pr_tc_quality_flag_policy_and_faiman_fallback() -> None:
    """Exclude non-ok flags from PR_tc, preserve fault_suspect awareness, and support Faiman fallback."""
    cfg = PlantConfig()
    # Day 1: 4 ok + 1 interpolated + 1 missing (NaN power) + 1 out_of_range (inf POA) + 1 fault_suspect.
    # Day 2: only 3 ok + 2 interpolated -> invalid day (< 4 ok hours).
    d1 = pd.date_range("2025-04-01 00:00", periods=8, freq="1h", tz="UTC")
    d2 = pd.date_range("2025-04-02 00:00", periods=5, freq="1h", tz="UTC")
    times = d1.append(d2)

    flags = [
        "ok", "ok", "ok", "ok", "interpolated", "missing", "out_of_range", "fault_suspect",
        "ok", "ok", "ok", "interpolated", "interpolated",
    ]
    poa = np.array([700.0, 800.0, 850.0, 750.0, 800.0, 700.0, np.inf, 800.0, 700.0, 800.0, 800.0, 800.0, 800.0])
    temp_air = np.array([25.0] * 5 + [np.nan, np.nan] + [25.0] * 6)

    # Derive exact Faiman cell temperature manually for valid day-1 ok rows (wind defaults to 0.0 m/s).
    valid_poa = pd.Series(poa[:4], index=d1[:4])
    valid_air = pd.Series(temp_air[:4], index=d1[:4])
    faiman_mod = calculate_faiman_cell_temperature(valid_poa, valid_air)
    power = np.full(13, 3.0)
    power[5] = np.nan
    power[7] = 0.0  # dead hour flagged fault_suspect
    power[:4] = 0.90 * cfg.capacity_kwp * (poa[:4] / 1000.0) * (1.0 + cfg.gamma_per_c * (faiman_mod.to_numpy() - 25.0))

    df = pd.DataFrame(
        {"power_kw": power, "poa_wm2": poa, "temp_ambient_c": temp_air, "quality_flag": flags},
        index=times,
    )
    out = compute_daily_pr_tc(df, cfg)

    assert out["valid_hours"].tolist() == [4, 3]
    assert out["is_valid_day"].tolist() == [True, False]
    assert out["has_fault_flag"].tolist() == [True, False]
    assert out["pr_tc"].iloc[0] == pytest.approx(0.90, rel=1e-12)
    assert np.isnan(out["pr_tc"].iloc[1])


# ---------------------------------------------------------------------------
# Cold start, calendar 7D window, MR7, MR8, false positive, recovery, faults
# ---------------------------------------------------------------------------


def test_cold_start_and_calendar_7d_window_ignores_pre_gap_history() -> None:
    """Emit NaN/None before 14 valid baseline days and isolate 7D median across a 10-day NaN gap."""
    prs = [0.92] * 14 + [np.nan] * 10 + [0.87]
    state = evaluate_soiling_state(_daily_frame(prs, start="2025-05-01"))

    # Days 0..12: cold start (< 14 valid days) -> NO fake 0.0/OK.
    assert (~state["is_baseline_ready"].iloc[:13]).all()
    assert state["ref_pr"].iloc[:13].isna().all()
    assert state["soiling_loss_pct"].iloc[:13].isna().all()
    assert state["status"].iloc[:13].isna().all()

    # Day 13 (14th valid day): baseline ready.
    assert bool(state["is_baseline_ready"].iloc[13]) is True
    assert state["ref_pr"].iloc[13] == pytest.approx(0.92)
    assert state["soiling_loss_pct"].iloc[13] == pytest.approx(0.0)
    assert state["status"].iloc[13] == STATUS_OK

    # Days 20..23 (calendar days 6..9 into the 10-day gap): 7D calendar window empties out.
    assert (~state["is_baseline_ready"].iloc[20:24]).all()
    assert state["pr_smooth"].iloc[20:24].isna().all()

    # Day 24 (post 10-day gap): calendar 7D median includes ONLY Day 24 (does NOT pull pre-gap 0.92).
    assert state["pr_smooth"].iloc[24] == pytest.approx(0.87, rel=1e-12)
    assert state["status"].iloc[24] == STATUS_CLEAN


@pytest.mark.parametrize("scale_factor", [0.9, 1.1], ids=["0.9x_scale", "1.1x_scale"])
def test_mr7_scale_invariance_across_soiling_ramp_and_rain_recovery(scale_factor: float) -> None:
    """MR7: scaling unclipped power by 0.9x/1.1x keeps loss %, status, and recovery dates identical."""
    # May Alice Springs clear-sky peak sits below ~4.2 kW so 1.1 * power stays below 4.95 kW ceiling.
    idx = pd.date_range("2025-05-01 00:00", periods=42 * 24, freq="1h", tz="UTC")
    cfg = PlantConfig()
    df_base = generate_synthetic_profile(
        idx,
        config=cfg,
        soiling_rate_per_day=0.0025,
        soiling_start_day=14,
        rain_days=(30,),
        rain_recovery_fraction=1.0,
        ambient_temp_base_c=26.0,
        ambient_temp_amp_c=6.0,
    )
    assert float(df_base["power_kw"].max() * 1.1) < 4.95

    df_scaled = df_base.copy()
    df_scaled["power_kw"] = df_base["power_kw"] * scale_factor

    res_base = analyze_plant_soiling(df_base, cfg)
    res_scaled = analyze_plant_soiling(df_scaled, cfg)

    assert res_base["valid_hours"].tolist() == res_scaled["valid_hours"].tolist()
    assert res_base["is_baseline_ready"].tolist() == res_scaled["is_baseline_ready"].tolist()
    assert res_base["status"].tolist() == res_scaled["status"].tolist()
    assert res_base["is_recovery_event"].tolist() == res_scaled["is_recovery_event"].tolist()
    assert bool(res_base["is_recovery_event"].any())

    ready = res_base["is_baseline_ready"].to_numpy(dtype=bool)
    np.testing.assert_allclose(
        res_scaled.loc[ready, "soiling_loss_pct"].to_numpy(),
        res_base.loc[ready, "soiling_loss_pct"].to_numpy(),
        rtol=1e-12,
        atol=1e-12,
    )


def test_mr8_heavy_soiling_alerts_earlier_than_moderate() -> None:
    """MR8: doubling soiling rate (0.30%/day vs 0.15%/day) triggers WATCH and CLEAN no later."""
    idx = pd.date_range("2025-03-01 00:00", periods=50 * 24, freq="1h", tz="UTC")
    cfg = PlantConfig()

    df_mod = generate_synthetic_profile(
        idx, config=cfg, soiling_rate_per_day=SOILING_RATE_MODERATE, soiling_start_day=14
    )
    df_heavy = generate_synthetic_profile(
        idx, config=cfg, soiling_rate_per_day=SOILING_RATE_HEAVY, soiling_start_day=14
    )

    out_mod = analyze_plant_soiling(df_mod, cfg)
    out_heavy = analyze_plant_soiling(df_heavy, cfg)

    watch_mod = out_mod.index[out_mod["status"].isin([STATUS_WATCH, STATUS_CLEAN])][0]
    watch_heavy = out_heavy.index[out_heavy["status"].isin([STATUS_WATCH, STATUS_CLEAN])][0]
    clean_mod = out_mod.index[out_mod["status"] == STATUS_CLEAN][0]
    clean_heavy = out_heavy.index[out_heavy["status"] == STATUS_CLEAN][0]

    assert watch_heavy <= watch_mod
    assert clean_heavy <= clean_mod


def test_clean_45_day_zero_soiling_false_positive_control() -> None:
    """45-day clean plant stays OK (< 2% loss) with zero recovery/fault false positives."""
    idx = pd.date_range("2025-03-01 00:00", periods=45 * 24, freq="1h", tz="UTC")
    cfg = PlantConfig()
    df_clean = generate_synthetic_profile(idx, config=cfg, soiling_rate_per_day=SOILING_RATE_CLEAN)
    out = analyze_plant_soiling(df_clean, cfg)

    ready = out[out["is_baseline_ready"]]
    assert len(ready) == 45 - 13
    assert (ready["status"] == STATUS_OK).all()
    assert (ready["soiling_loss_pct"] < WATCH_THRESHOLD_PCT).all()
    assert (~out["is_recovery_event"]).all()
    assert out["event"].isna().all()


def test_strictly_causal_2day_rain_recovery_and_zero_lookahead_prefix_parity() -> None:
    """Confirm recovery within <= 2 valid days of rain, reset loss, and exact prefix parity."""
    # Days 0..13: clean 0.92; Days 14..29: 0.25%/day ramp; Day 30: rain (0.92); Days 31..33: clean.
    prs = [0.92] * 14 + [0.92 * (1.0 - 0.0025 * (i + 1)) for i in range(16)] + [0.92, 0.9177, 0.9154, 0.9131]
    daily = _daily_frame(prs, start="2025-05-01")
    full = evaluate_soiling_state(daily)

    assert bool(full["is_recovery_event"].iloc[30]) is False
    assert bool(full["is_recovery_event"].iloc[31]) is True
    assert full["event"].iloc[31] == EVENT_RECOVERY
    assert full["soiling_loss_pct"].iloc[31] < 0.5
    assert full["status"].iloc[31] == STATUS_OK

    # Strict causality: feeding prefix 1..k yields identical first k rows to the full run.
    for k in range(1, len(daily) + 1):
        prefix = evaluate_soiling_state(daily.iloc[:k])
        pd.testing.assert_frame_equal(prefix, full.iloc[:k])


def test_single_day_sunny_spike_rejected_and_partial_rain_retains_residual_soiling() -> None:
    """Reject 1-day +3% spike as non-recovery and retain residual loss after 50% partial rain."""
    # Ramp reaching 5.0% loss so 7D median remains CLEAN despite a single-day +3% spike.
    ramp_spike = [0.92] * 14 + [0.92 * (1.0 - 0.0025 * (i + 1)) for i in range(20)]
    spike_prs = ramp_spike + [0.908, 0.872, 0.869]
    spike_state = evaluate_soiling_state(_daily_frame(spike_prs, start="2025-05-01"))
    assert (~spike_state["is_recovery_event"]).all()
    assert spike_state["event"].isna().all()
    assert spike_state["status"].iloc[-1] == STATUS_CLEAN

    # Partial rain washes half of 4.0% soiling away (2.0% remaining -> 0.9016), plus next soiled day.
    ramp_partial = [0.92] * 14 + [0.92 * (1.0 - 0.0025 * (i + 1)) for i in range(16)]
    partial_prs = ramp_partial + [0.92 * 0.98, 0.92 * 0.9775, 0.92 * 0.975]
    partial_state = evaluate_soiling_state(_daily_frame(partial_prs, start="2025-05-01"))
    assert partial_state["ref_pr"].iloc[-1] >= 0.92 * (1.0 - REF_FLOOR_MARGIN) - 1e-12
    assert partial_state["soiling_loss_pct"].iloc[-1] > 0.5


def test_fault_isolation_and_exact_status_thresholds() -> None:
    """Flag -25% 1-day fault drop without corrupting pr_smooth/ref_pr and verify status boundaries."""
    prs = [0.92] * 16 + [0.92 * 0.75] + [0.92] * 3
    state = evaluate_soiling_state(_daily_frame(prs, start="2025-05-01"))
    assert state["event"].iloc[16] == EVENT_FAULT_SUSPECT
    assert state["pr_smooth"].iloc[16] == pytest.approx(0.92, rel=1e-12)
    assert state["pr_smooth"].iloc[17] == pytest.approx(0.92, rel=1e-12)
    assert state["ref_pr"].iloc[17] == pytest.approx(0.92, rel=1e-12)

    # Exact status boundaries against ref_pr = 1.0 using a 1-day smooth window after baseline.
    boundary_prs = [1.0] * 14 + [0.9801, 0.9800, 0.9601, 0.9600]
    bstate = evaluate_soiling_state(_daily_frame(boundary_prs, start="2025-05-01"), smooth_window_days=1)
    assert bstate["status"].iloc[14:].tolist() == [STATUS_OK, STATUS_WATCH, STATUS_WATCH, STATUS_CLEAN]

    # Diagnostic baseline threshold below 0.90 * calibration_factor never mutates loss or status.
    low_ref = 0.70  # 0.70 / 0.92 < DIAGNOSTIC_BASELINE_RATIO_MIN (0.90)
    diag_state = evaluate_soiling_state(
        _daily_frame([low_ref] * 14 + [low_ref * 0.97], start="2025-05-01"),
        smooth_window_days=1,
    )
    assert diag_state["soiling_loss_pct"].iloc[-1] == pytest.approx(3.0, rel=1e-12)
    assert diag_state["status"].iloc[-1] == STATUS_WATCH


# ---------------------------------------------------------------------------
# Defensive validation & AST purity
# ---------------------------------------------------------------------------


def test_soiling_rejects_invalid_inputs() -> None:
    """Reject malformed hourly and daily inputs with TypeError or ValueError."""
    idx = pd.date_range("2025-05-01 01:00", periods=4, freq="1h", tz="UTC")
    valid_hourly = pd.DataFrame(
        {"power_kw": 3.0, "poa_wm2": 800.0, "temp_module_c": 25.0},
        index=idx,
    )

    with pytest.raises(TypeError):
        compute_daily_pr_tc([{"power_kw": 3.0}])  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        compute_daily_pr_tc(valid_hourly.iloc[0:0])
    with pytest.raises(TypeError):
        compute_daily_pr_tc(valid_hourly, config={"capacity_kwp": 5.4})  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        compute_daily_pr_tc(valid_hourly, clip_margin=1.0)
    with pytest.raises(ValueError):
        compute_daily_pr_tc(valid_hourly, min_valid_hours=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        compute_daily_pr_tc(valid_hourly.tz_localize(None))
    with pytest.raises(ValueError, match="chronological"):
        compute_daily_pr_tc(valid_hourly.iloc[::-1])
    with pytest.raises(ValueError, match="duplicate"):
        compute_daily_pr_tc(pd.concat([valid_hourly, valid_hourly.iloc[:1]]))
    with pytest.raises(ValueError, match="quality_flag"):
        compute_daily_pr_tc(valid_hourly.assign(quality_flag="night"))
    with pytest.raises(ValueError, match="boolean"):
        compute_daily_pr_tc(valid_hourly.assign(power_kw=[True, False, True, False]))

    valid_daily = _daily_frame([0.92, 0.91])
    with pytest.raises(TypeError):
        evaluate_soiling_state([{"date_utc": "2025-05-01"}])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="duplicate"):
        evaluate_soiling_state(pd.concat([valid_daily, valid_daily.iloc[:1]]))
    with pytest.raises(ValueError, match="Inf"):
        evaluate_soiling_state(_daily_frame([0.92, np.inf]))
    with pytest.raises(ValueError, match="non-negative"):
        evaluate_soiling_state(_daily_frame([0.92, -0.1]))
    with pytest.raises(ValueError, match="baseline_ref"):
        evaluate_soiling_state(valid_daily, baseline_ref=0.0)


def test_soiling_module_static_purity_ast(repo_root: Path) -> None:
    """Audit packages/solar_core/soiling.py AST for zero DB, network, I/O, or clock imports."""
    soiling_path = repo_root / "packages" / "solar_core" / "soiling.py"
    tree = ast.parse(soiling_path.read_text(encoding="utf-8"), filename=str(soiling_path))

    forbidden_modules = {
        "requests", "httpx", "aiohttp", "urllib", "http", "socket",
        "sqlite3", "psycopg", "psycopg2", "sqlalchemy", "asyncpg",
        "pickle", "datetime", "time", "pathlib", "os", "io", "fastapi",
    }
    forbidden_calls = {"open", "now", "utcnow"}

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".")[0] not in forbidden_modules
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".")[0] not in forbidden_modules
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                assert node.func.id not in forbidden_calls
            elif isinstance(node.func, ast.Attribute):
                assert node.func.attr not in forbidden_calls
