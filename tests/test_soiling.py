"""Tests for the pure solar-core soiling analysis."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from solar_core.config import PlantConfig
from solar_core.soiling import compute_daily_pr_tc


def _frame(
    daily_pr: list[float],
    *,
    hours_per_day: int = 4,
    start: str = "2024-01-01",
    quality: str | None = None,
) -> pd.DataFrame:
    dates = pd.date_range(start, periods=len(daily_pr), freq="D", tz="UTC")
    timestamps = [date + pd.Timedelta(hours=hour) for date in dates for hour in range(hours_per_day)]
    powers = [pr * 0.8 * PlantConfig().capacity_kwp for pr in daily_pr for _ in range(hours_per_day)]
    frame = pd.DataFrame(
        {
            "power_kw": powers,
            "poa_wm2": 800.0,
            "temp_module_c": 25.0,
        },
        index=pd.DatetimeIndex(timestamps, name="ts_utc"),
    )
    if quality is not None:
        frame["quality_flag"] = quality
    return frame


def test_daily_pr_uses_temperature_corrected_weighted_ratio_and_four_hour_minimum():
    frame = _frame([0.92])
    result = compute_daily_pr_tc(frame)
    assert result.iloc[0].pr_tc == pytest.approx(0.92)
    assert result.index.name == "date_utc"
    assert result.iloc[0].status == "OK"
    assert frame.index.tz is not None

    sparse = _frame([0.92], hours_per_day=3)
    assert pd.isna(compute_daily_pr_tc(sparse).iloc[0].pr_tc)


def test_valid_hour_boundaries_and_quality_flags_are_enforced():
    frame = _frame([0.92])
    frame.loc[frame.index[0], "poa_wm2"] = 499.999
    frame.loc[frame.index[1], "poa_wm2"] = 500.0
    frame.loc[frame.index[2], "power_kw"] = 4.95
    frame.loc[frame.index[3], "power_kw"] = 4.94
    frame["quality_flag"] = ["interpolated", "ok", "ok", "fault_suspect"]
    result = compute_daily_pr_tc(frame)
    assert pd.isna(result.iloc[0].pr_tc)

    frame.loc[frame.index[0], "poa_wm2"] = 800.0
    frame.loc[frame.index[2], "power_kw"] = 3.0
    frame["quality_flag"] = "ok"
    assert compute_daily_pr_tc(frame).iloc[0].pr_tc > 0.0


@pytest.mark.parametrize(
    "mutator",
    [
        lambda frame: frame.rename(columns={"power_kw": "power"}),
        lambda frame: frame.set_axis(pd.DatetimeIndex(frame.index.tz_localize(None)), axis=0),
        lambda frame: frame.iloc[::-1],
        lambda frame: frame.assign(quality_flag="unsupported"),
        lambda frame: frame.assign(power_kw=True),
    ],
)
def test_invalid_inputs_are_rejected(mutator):
    frame = _frame([0.92])
    with pytest.raises(ValueError):
        compute_daily_pr_tc(mutator(frame))


def test_duplicate_and_non_hour_timestamps_are_rejected():
    frame = _frame([0.92])
    duplicate = pd.concat([frame, frame.iloc[[0]]])
    with pytest.raises(ValueError, match="duplicate"):
        compute_daily_pr_tc(duplicate)
    irregular = frame.copy()
    irregular.index = irregular.index[:-1].append(
        pd.DatetimeIndex([irregular.index[-1] + pd.Timedelta(minutes=30)])
    )
    with pytest.raises(ValueError, match="whole-hour"):
        compute_daily_pr_tc(irregular)


def test_parameter_validation_and_input_immutability():
    frame = _frame([0.92])
    original = frame.copy(deep=True)
    with pytest.raises(ValueError):
        compute_daily_pr_tc(frame, inverter_ceiling_kw=True)
    with pytest.raises(ValueError):
        compute_daily_pr_tc(frame, min_poa_wm2=np.inf)
    compute_daily_pr_tc(frame)
    pd.testing.assert_frame_equal(frame, original)


def test_calendar_rolling_window_does_not_become_seven_rows():
    frame = _frame([0.92] * 6)
    late = _frame([0.80], start="2024-01-15")
    frame = pd.concat([frame, late])
    result = compute_daily_pr_tc(frame)
    assert result.loc[pd.Timestamp("2024-01-15", tz="UTC"), "pr_smooth"] == pytest.approx(0.80)
    assert result.loc[pd.Timestamp("2024-01-01", tz="UTC"), "pr_smooth"] == pytest.approx(0.92)


def test_mr7_power_scale_preserves_loss_and_status():
    frame = _frame([0.92] * 14 + [0.80] * 7)
    scaled = frame.copy()
    scaled["power_kw"] *= 0.9
    first = compute_daily_pr_tc(frame)
    second = compute_daily_pr_tc(scaled)
    pd.testing.assert_series_equal(
        first["soiling_loss_pct"], second["soiling_loss_pct"], check_names=False, check_exact=False
    )
    assert first["status"].tolist() == second["status"].tolist()


@pytest.mark.parametrize("loss, expected", [(1.999, "OK"), (2.0, "WATCH"), (3.999, "WATCH"), (4.0, "CLEAN")])
def test_status_boundaries(loss: float, expected: str):
    baseline = [0.92] * 14
    degraded = 0.92 * (1.0 - loss / 100.0)
    result = compute_daily_pr_tc(_frame(baseline + [degraded] * 7))
    assert result.iloc[-1].status == expected


def test_fault_quality_flag_is_event_metadata_not_a_status():
    frame = _frame([0.92] * 4 + [0.55])
    frame["quality_flag"] = "ok"
    frame.loc[frame.index[-4:], "quality_flag"] = "fault_suspect"
    result = compute_daily_pr_tc(frame)
    assert result.iloc[-1].event == "fault"
    assert result.iloc[-1].status in {"OK", "WATCH", "CLEAN"}


def test_timezone_offsets_are_normalized_to_utc():
    frame = _frame([0.92])
    local = frame.copy()
    local.index = frame.index.tz_convert("Australia/Darwin")
    utc_result = compute_daily_pr_tc(frame)
    local_result = compute_daily_pr_tc(local)
    pd.testing.assert_frame_equal(utc_result, local_result)

