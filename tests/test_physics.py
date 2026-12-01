"""Unit, property (MR4), golden solstice, and purity tests for Room 2 physics engine."""

import ast
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pvlib
import pytest

import packages.solar_core as solar_core_pkg
from solar_core.config import PlantConfig
from solar_core.physics import (
    calculate_clear_sky_poa,
    calculate_clear_sky_power,
    calculate_faiman_cell_temperature,
    calculate_solar_position,
    compute_clear_sky_power,
    compute_solar_position,
    is_night,
)


@pytest.fixture
def site14_config() -> PlantConfig:
    """Return canonical DKASC Site 14 PlantConfig."""
    return PlantConfig()


@pytest.fixture
def winter_day_utc() -> pd.DatetimeIndex:
    """Return 24 hourly UTC timestamps for June 21 solstice."""
    return pd.date_range("2026-06-21 00:00", "2026-06-21 23:00", freq="1h", tz="UTC")


@pytest.fixture
def summer_day_utc() -> pd.DatetimeIndex:
    """Return 24 hourly UTC timestamps for December 21 solstice."""
    return pd.date_range("2026-12-21 00:00", "2026-12-21 23:00", freq="1h", tz="UTC")


# ---------------------------------------------------------------------------
# Timezone validation, solar position, and clear-sky POA (T004)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_times",
    [
        pd.date_range("2026-06-21 00:00", periods=4, freq="1h"),
        pd.DatetimeIndex([], tz="UTC"),
        pd.DatetimeIndex([pd.Timestamp("2026-06-21 00:00", tz="UTC"), pd.NaT]),
        pd.Index(["2026-06-21T00:00:00Z"]),
        ["2026-06-21T00:00:00Z"],
    ],
    ids=["naive_datetime_index", "empty_utc_index", "contains_nat", "string_index", "python_list"],
)
def test_invalid_times_raises_value_error(site14_config: PlantConfig, bad_times: Any) -> None:
    """Reject naive, empty, NaT, or non-DatetimeIndex inputs across physics functions."""
    with pytest.raises(ValueError):
        calculate_solar_position(bad_times, site14_config)
    with pytest.raises(ValueError):
        calculate_clear_sky_poa(bad_times, site14_config)
    with pytest.raises(ValueError):
        calculate_clear_sky_power(bad_times, site14_config)


def test_solar_position_columns_and_utc_normalization(
    site14_config: PlantConfig,
    winter_day_utc: pd.DatetimeIndex,
) -> None:
    """Return expected columns and identical angles for UTC and Australia/Darwin instants (MR5)."""
    darwin_times = winter_day_utc.tz_convert("Australia/Darwin")

    solpos_utc = calculate_solar_position(winter_day_utc, site14_config)
    solpos_darwin = calculate_solar_position(darwin_times, site14_config)

    expected_cols = ["apparent_zenith", "zenith", "apparent_elevation", "elevation", "azimuth"]
    assert list(solpos_utc.columns) == expected_cols
    assert str(solpos_utc.index.tz) == "UTC"
    assert str(solpos_darwin.index.tz) == "UTC"
    pd.testing.assert_frame_equal(solpos_utc, solpos_darwin)


def test_clear_sky_poa_clamps_subhorizon_and_peaks_at_noon(
    site14_config: PlantConfig,
    winter_day_utc: pd.DatetimeIndex,
) -> None:
    """Clamp sub-horizon POA to 0.0 and follow a single diurnal peak around 03:00 UTC."""
    solpos = calculate_solar_position(winter_day_utc, site14_config)
    poa = calculate_clear_sky_poa(winter_day_utc, site14_config)

    assert poa.name == "poa_clear_sky"
    assert poa.dtype == np.float64
    assert poa.index.equals(winter_day_utc)
    assert (poa >= 0.0).all()

    night_points = solpos["apparent_zenith"] >= 90.0
    assert night_points.any()
    assert (poa[night_points] == 0.0).all()
    assert poa.idxmax().hour in (3, 4)


# ---------------------------------------------------------------------------
# Faiman cell temperature (T007)
# ---------------------------------------------------------------------------


def test_faiman_cell_temperature_matches_pvlib_reference(winter_day_utc: pd.DatetimeIndex) -> None:
    """Match pvlib.temperature.faiman output exactly and preserve input index."""
    darwin_idx = winter_day_utc.tz_convert("Australia/Darwin")
    poa = pd.Series(np.linspace(0.0, 900.0, len(darwin_idx)), index=darwin_idx)
    temp_air = pd.Series(22.0, index=darwin_idx)
    wind = pd.Series(3.2, index=darwin_idx)

    actual = calculate_faiman_cell_temperature(poa, temp_air, wind_speed_ms=wind, u0=26.0, u1=5.5)
    expected = pvlib.temperature.faiman(
        poa_global=poa, temp_air=temp_air, wind_speed=wind, u0=26.0, u1=5.5
    )

    assert actual.name == "temp_cell_c"
    assert actual.dtype == np.float64
    assert actual.index.equals(darwin_idx)
    np.testing.assert_allclose(actual.to_numpy(), expected.to_numpy(), rtol=1e-12, atol=1e-12)


def test_faiman_missing_wind_defaults_to_zero_ms(winter_day_utc: pd.DatetimeIndex) -> None:
    """Default wind_speed_ms=None deterministically to 0.0 m/s aligned to poa_wm2.index."""
    poa = pd.Series(800.0, index=winter_day_utc)
    temp_air = pd.Series(25.0, index=winter_day_utc)

    without_wind = calculate_faiman_cell_temperature(poa, temp_air, wind_speed_ms=None)
    zero_wind = calculate_faiman_cell_temperature(
        poa, temp_air, wind_speed_ms=pd.Series(0.0, index=winter_day_utc)
    )

    pd.testing.assert_series_equal(without_wind, zero_wind)
    expected_temp = 25.0 + 800.0 / 25.0
    np.testing.assert_allclose(without_wind.to_numpy(), expected_temp)


@pytest.mark.parametrize(
    ("poa_vals", "temp_vals", "wind_vals", "u0", "u1", "mismatch_idx"),
    [
        ([np.nan, 100.0], [20.0, 20.0], [1.0, 1.0], 25.0, 6.84, False),
        ([100.0, np.inf], [20.0, 20.0], [1.0, 1.0], 25.0, 6.84, False),
        ([100.0, 200.0], [20.0, -np.inf], [1.0, 1.0], 25.0, 6.84, False),
        ([100.0, 200.0], [20.0, 20.0], [1.0, np.nan], 25.0, 6.84, False),
        ([-1.0, 100.0], [20.0, 20.0], [1.0, 1.0], 25.0, 6.84, False),
        ([100.0, 200.0], [20.0, 20.0], [-0.5, 1.0], 25.0, 6.84, False),
        ([100.0, 200.0], [20.0, 20.0], [1.0, 1.0], 0.0, 6.84, False),
        ([100.0, 200.0], [20.0, 20.0], [1.0, 1.0], 25.0, -1.0, False),
        ([100.0, 200.0], [20.0, 20.0], [1.0, 1.0], True, 6.84, False),
        ([100.0, 200.0], [20.0, 20.0], [1.0, 1.0], 25.0, False, False),
        ([100.0, 200.0], [20.0, 20.0], [1.0, 1.0], 25.0, 6.84, True),
        ([True, False], [20.0, 20.0], [1.0, 1.0], 25.0, 6.84, False),
    ],
    ids=[
        "nan_poa",
        "inf_poa",
        "neg_inf_temp",
        "nan_wind",
        "negative_poa",
        "negative_wind",
        "zero_u0",
        "negative_u1",
        "bool_u0",
        "bool_u1",
        "index_mismatch",
        "bool_series",
    ],
)
def test_faiman_invalid_inputs_raise_value_error(
    poa_vals: list[Any],
    temp_vals: list[float],
    wind_vals: list[float],
    u0: Any,
    u1: Any,
    mismatch_idx: bool,
) -> None:
    """Reject NaN/Inf, negative bounds, non-positive heat loss coefficients, bools, and mismatched indices."""
    idx = pd.date_range("2026-06-21 02:00", periods=2, freq="1h", tz="UTC")
    temp_idx = idx.shift(1, freq="1h") if mismatch_idx else idx

    poa = pd.Series(poa_vals, index=idx)
    temp_air = pd.Series(temp_vals, index=temp_idx)
    wind = pd.Series(wind_vals, index=idx)

    with pytest.raises(ValueError):
        calculate_faiman_cell_temperature(poa, temp_air, wind, u0=u0, u1=u1)


# ---------------------------------------------------------------------------
# Clear-sky power, thermal derating, clipping, and night clamping (T008)
# ---------------------------------------------------------------------------


def test_clear_sky_power_unheated_calibration_and_45c_thermal_derating(
    site14_config: PlantConfig,
    winter_day_utc: pd.DatetimeIndex,
) -> None:
    """Apply 0.92 calibration factor unheated and exact 0.92 thermal factor at 45 deg C."""
    poa = calculate_clear_sky_poa(winter_day_utc, site14_config)
    p_unheated = calculate_clear_sky_power(winter_day_utc, site14_config, cell_temp_c=None)
    p_ref = calculate_clear_sky_power(
        winter_day_utc,
        site14_config,
        cell_temp_c=pd.Series(25.0, index=winter_day_utc),
    )
    p_hot = calculate_clear_sky_power(
        winter_day_utc,
        site14_config,
        cell_temp_c=pd.Series(45.0, index=winter_day_utc),
    )

    assert p_unheated.name == "clear_sky_power_kw"
    assert p_unheated.dtype == np.float64
    expected_unheated = (site14_config.capacity_kwp * (poa / 1000.0) * 0.92).clip(
        upper=site14_config.inverter_ac_cap_kw
    )
    expected_unheated = expected_unheated.where(
        (poa > 0.0) & (expected_unheated >= site14_config.night_threshold_kw), 0.0
    )
    np.testing.assert_allclose(p_unheated.to_numpy(), expected_unheated.to_numpy())
    pd.testing.assert_series_equal(p_unheated, p_ref)

    # Ensure twilight power below night_threshold_kw is clamped strictly to 0.0.
    assert (p_unheated[p_unheated < site14_config.night_threshold_kw] == 0.0).all()

    daytime = (p_ref * 0.92) >= site14_config.night_threshold_kw
    assert daytime.any()
    # At 45 C (20 C above T_ref=25 C) with gamma=-0.004/C: eta_thermal = 0.92 (8% drop).
    np.testing.assert_allclose((p_hot[daytime] / p_ref[daytime]).to_numpy(), 0.92, rtol=1e-12)


def test_clear_sky_power_clips_at_inverter_cap_and_clamps_extreme_heat(
    site14_config: PlantConfig,
    summer_day_utc: pd.DatetimeIndex,
) -> None:
    """Clip summer peak at inverter_ac_cap_kw (5.0 kW) and clamp extreme-heat output to >= 0.0."""
    p_summer = calculate_clear_sky_power(summer_day_utc, site14_config)
    assert p_summer.max() == pytest.approx(site14_config.inverter_ac_cap_kw)
    assert (p_summer <= site14_config.inverter_ac_cap_kw).all()

    extreme_hot = pd.Series(300.0, index=summer_day_utc)
    p_extreme = calculate_clear_sky_power(summer_day_utc, site14_config, cell_temp_c=extreme_hot)
    assert (p_extreme >= 0.0).all()
    assert (p_extreme == 0.0).all()


def test_clear_sky_power_extreme_subzero_and_over_100c_cell_temp(
    site14_config: PlantConfig,
) -> None:
    """Verify exact thermal scaling at -40 C (sub-zero) and 120 C (>100 C), bounded by [0, 5.0] kW."""
    midday = pd.date_range("2026-06-21 01:00", "2026-06-21 05:00", freq="1h", tz="UTC")
    p_ref = calculate_clear_sky_power(midday, site14_config, cell_temp_c=pd.Series(25.0, index=midday))
    p_subzero = calculate_clear_sky_power(
        midday, site14_config, cell_temp_c=pd.Series(-40.0, index=midday)
    )
    p_over_100c = calculate_clear_sky_power(
        midday, site14_config, cell_temp_c=pd.Series(120.0, index=midday)
    )

    # At -40 C: eta_thermal = 1.26, capped at inverter_ac_cap_kw (5.0 kW).
    expected_subzero = (p_ref * 1.26).clip(upper=site14_config.inverter_ac_cap_kw)
    np.testing.assert_allclose(p_subzero.to_numpy(), expected_subzero.to_numpy(), rtol=1e-12)
    assert (p_subzero <= site14_config.inverter_ac_cap_kw).all()

    # At 120 C: eta_thermal = 1 + (-0.004) * (120 - 25) = 0.62.
    expected_over_100c = (p_ref * 0.62).where(
        (p_ref * 0.62) >= site14_config.night_threshold_kw, 0.0
    )
    np.testing.assert_allclose(p_over_100c.to_numpy(), expected_over_100c.to_numpy(), rtol=1e-12)


@pytest.mark.parametrize(
    "bad_cell_temp",
    [
        pd.Series([25.0, np.nan], index=pd.date_range("2026-06-21 02:00", periods=2, freq="1h", tz="UTC")),
        pd.Series([True, False], index=pd.date_range("2026-06-21 02:00", periods=2, freq="1h", tz="UTC")),
        pd.Series(
            pd.to_timedelta(["1h", "2h"]),
            index=pd.date_range("2026-06-21 02:00", periods=2, freq="1h", tz="UTC"),
        ),
        pd.Series([25.0, 25.0], index=pd.date_range("2026-06-21 03:00", periods=2, freq="1h", tz="UTC")),
    ],
    ids=["nan_cell_temp", "bool_cell_temp", "timedelta_cell_temp", "mismatched_index"],
)
def test_clear_sky_power_invalid_cell_temp_raises_value_error(
    site14_config: PlantConfig,
    bad_cell_temp: pd.Series,
) -> None:
    """Reject non-finite, boolean, timedelta, or index-mismatched cell_temp_c inputs."""
    times = pd.date_range("2026-06-21 02:00", periods=2, freq="1h", tz="UTC")
    with pytest.raises(ValueError):
        calculate_clear_sky_power(times, site14_config, cell_temp_c=bad_cell_temp)


def test_duplicate_timestamps_preserve_length_and_pointwise_values(
    site14_config: PlantConfig,
) -> None:
    """Handle duplicate timestamps pointwise without index alignment explosion."""
    dup_times = pd.DatetimeIndex(["2026-06-21 03:00Z", "2026-06-21 03:00Z", "2026-06-21 04:00Z"])
    solpos = calculate_solar_position(dup_times, site14_config)
    poa = calculate_clear_sky_poa(dup_times, site14_config)
    temp_air = pd.Series([20.0, 25.0, 22.0], index=dup_times)
    wind = pd.Series([1.0, 3.0, 2.0], index=dup_times)
    cell_temp = calculate_faiman_cell_temperature(poa, temp_air, wind)
    power = calculate_clear_sky_power(dup_times, site14_config, cell_temp_c=cell_temp)

    assert len(solpos) == len(poa) == len(cell_temp) == len(power) == 3
    assert poa.index.equals(dup_times)
    assert poa.iloc[0] == poa.iloc[1]
    assert cell_temp.iloc[0] > cell_temp.iloc[1]
    assert power.iloc[0] != power.iloc[1]


def test_unsorted_timestamps_match_sorted_and_reject_order_mismatch(
    site14_config: PlantConfig,
) -> None:
    """Evaluate unsorted DatetimeIndex pointwise and reject order-mismatched cell_temp_c."""
    sorted_times = pd.date_range("2026-06-21 02:00", periods=3, freq="1h", tz="UTC")
    unsorted_times = pd.DatetimeIndex(
        ["2026-06-21 04:00Z", "2026-06-21 02:00Z", "2026-06-21 03:00Z"]
    )

    power_sorted = calculate_clear_sky_power(sorted_times, site14_config)
    power_unsorted = calculate_clear_sky_power(unsorted_times, site14_config)
    pd.testing.assert_series_equal(power_unsorted, power_sorted.loc[unsorted_times])

    sorted_temp = pd.Series([25.0, 30.0, 35.0], index=sorted_times)
    with pytest.raises(ValueError, match="index does not match"):
        calculate_clear_sky_power(unsorted_times, site14_config, cell_temp_c=sorted_temp)


def test_all_night_series_outputs_zero_and_all_true_mask(site14_config: PlantConfig) -> None:
    """Return 0.0 POA, ambient Faiman temp, 0.0 power, and all-True night mask on all-night input."""
    all_night = pd.date_range("2026-06-21 14:00", "2026-06-21 19:00", freq="1h", tz="UTC")
    solpos = calculate_solar_position(all_night, site14_config)
    poa = calculate_clear_sky_poa(all_night, site14_config)
    temp_air = pd.Series(12.5, index=all_night)
    cell_temp = calculate_faiman_cell_temperature(poa, temp_air)
    power = calculate_clear_sky_power(all_night, site14_config, cell_temp_c=cell_temp)
    mask = is_night(power, apparent_zenith_deg=solpos["apparent_zenith"])

    assert (poa == 0.0).all()
    np.testing.assert_allclose(cell_temp.to_numpy(), temp_air.to_numpy())
    assert (power == 0.0).all()
    assert mask.all()


def test_clear_sky_power_accepts_darwin_cell_temp_aligned_to_utc_times(
    site14_config: PlantConfig,
    winter_day_utc: pd.DatetimeIndex,
) -> None:
    """Allow tz-aware cell_temp_c in Australia/Darwin representing identical UTC instants."""
    cell_temp_utc = pd.Series(35.0, index=winter_day_utc)
    cell_temp_darwin = pd.Series(35.0, index=winter_day_utc.tz_convert("Australia/Darwin"))

    p_from_utc = calculate_clear_sky_power(winter_day_utc, site14_config, cell_temp_c=cell_temp_utc)
    p_from_darwin = calculate_clear_sky_power(
        winter_day_utc, site14_config, cell_temp_c=cell_temp_darwin
    )
    pd.testing.assert_series_equal(p_from_utc, p_from_darwin)


# ---------------------------------------------------------------------------
# Night masking is_night (T011)
# ---------------------------------------------------------------------------


def test_is_night_threshold_boundaries_and_custom_override() -> None:
    """Classify < 0.1 kW as night (True) and >= 0.1 kW as day (False), with custom override."""
    idx = pd.date_range("2026-06-21 00:00", periods=4, freq="1h", tz="UTC")
    power = pd.Series([0.0, 0.0999, 0.1000, 2.5], index=idx)

    mask_default = is_night(power)
    assert mask_default.name == "is_night"
    assert mask_default.dtype == bool
    assert mask_default.tolist() == [True, True, False, False]

    mask_custom = is_night(power, threshold_kw=0.05)
    assert mask_custom.tolist() == [True, False, False, False]


def test_is_night_apparent_zenith_override() -> None:
    """Mark timestamps with apparent_zenith_deg >= 90.0 as night even when power >= threshold."""
    idx = pd.date_range("2026-06-21 00:00", periods=3, freq="1h", tz="UTC")
    power = pd.Series([0.5, 0.5, 0.05], index=idx)
    zenith = pd.Series([89.9, 90.0, 45.0], index=idx)

    mask = is_night(power, threshold_kw=0.1, apparent_zenith_deg=zenith)
    assert mask.tolist() == [False, True, True]


@pytest.mark.parametrize(
    ("power_vals", "threshold", "zenith_vals"),
    [
        ([0.0, 0.5], True, None),
        ([0.0, 0.5], -0.1, None),
        ([0.0, 0.5], np.nan, None),
        ([0.0, np.nan], 0.1, None),
        ([0.0, np.inf], 0.1, None),
        ([0.0, 0.5], 0.1, [80.0, np.nan]),
        ([0.0, 0.5], 0.1, "mismatch"),
    ],
    ids=[
        "bool_threshold",
        "negative_threshold",
        "nan_threshold",
        "nan_power",
        "inf_power",
        "nan_zenith",
        "zenith_index_mismatch",
    ],
)
def test_is_night_invalid_inputs_raise_value_error(
    power_vals: list[float],
    threshold: Any,
    zenith_vals: Any,
) -> None:
    """Reject bool/negative/NaN thresholds, non-finite series, and mismatched zenith indices."""
    idx = pd.date_range("2026-06-21 00:00", periods=2, freq="1h", tz="UTC")
    power = pd.Series(power_vals, index=idx)
    zenith = None
    if zenith_vals == "mismatch":
        zenith = pd.Series([80.0, 95.0], index=idx.shift(1, freq="1h"))
    elif zenith_vals is not None:
        zenith = pd.Series(zenith_vals, index=idx)

    with pytest.raises(ValueError):
        is_night(power, threshold_kw=threshold, apparent_zenith_deg=zenith)


# ---------------------------------------------------------------------------
# MR4 property test and Alice Springs solstice golden tests (T013, T014, T015)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("cell_temp", [-20.0, 0.0, 25.0, 50.0, 80.0])
def test_mr4_nighttime_zero_invariance(site14_config: PlantConfig, cell_temp: float) -> None:
    """MR4: Nighttime clear-sky power remains identically 0.0 kW across arbitrary cell temps."""
    night_times = pd.date_range("2026-06-21 14:00", "2026-06-21 21:00", freq="1h", tz="UTC")
    solpos = calculate_solar_position(night_times, site14_config)
    assert (solpos["apparent_zenith"] >= 90.0).all()

    temp_series = pd.Series(cell_temp, index=night_times)
    night_power = calculate_clear_sky_power(night_times, site14_config, cell_temp_c=temp_series)
    assert (night_power == 0.0).all()
    assert is_night(
        night_power,
        threshold_kw=site14_config.night_threshold_kw,
        apparent_zenith_deg=solpos["apparent_zenith"],
    ).all()


def test_alice_springs_june_solstice(site14_config: PlantConfig) -> None:
    """Verify June 21 winter solstice astronomical geometry, day length, and unclipped peak."""
    times = pd.date_range("2026-06-21 00:00", "2026-06-21 23:59", freq="1min", tz="UTC")
    solpos = calculate_solar_position(times, site14_config)
    power = calculate_clear_sky_power(times, site14_config)

    day_length_hours = float((solpos["apparent_zenith"] < 90.0).sum()) / 60.0
    noon_zenith = float(solpos["apparent_zenith"].min())
    noon_elevation = float(solpos["apparent_elevation"].max())
    peak_power_kw = float(power.max())

    assert day_length_hours == pytest.approx(10.3, abs=0.5)
    assert noon_zenith == pytest.approx(47.3, abs=1.0)
    assert noon_elevation == pytest.approx(42.7, abs=1.0)
    # 20 deg North-facing array boosts winter solstice POA to ~871 W/m^2 (~4.33 kW unheated,
    # ~4.06 kW Faiman-derated), whereas horizontal GHI alone (~680 W/m^2) gave the ~3.4 kW estimate.
    assert 4.1 <= peak_power_kw <= 4.5
    assert peak_power_kw < site14_config.inverter_ac_cap_kw


def test_alice_springs_december_solstice(site14_config: PlantConfig) -> None:
    """Verify December 21 summer solstice astronomical geometry, day length, and 5.0 kW clipping."""
    times = pd.date_range("2026-12-21 00:00", "2026-12-21 23:59", freq="1min", tz="UTC")
    solpos = calculate_solar_position(times, site14_config)
    power = calculate_clear_sky_power(times, site14_config)

    day_length_hours = float((solpos["apparent_zenith"] < 90.0).sum()) / 60.0
    noon_zenith = float(solpos["apparent_zenith"].min())
    noon_elevation = float(solpos["apparent_elevation"].max())
    peak_power_kw = float(power.max())

    assert day_length_hours == pytest.approx(13.7, abs=0.5)
    assert noon_zenith < 1.0
    assert noon_elevation == pytest.approx(89.6, abs=1.0)
    assert peak_power_kw == pytest.approx(site14_config.inverter_ac_cap_kw)


# ---------------------------------------------------------------------------
# Package exports, backward compatibility aliases, and static purity (T016-T018)
# ---------------------------------------------------------------------------


def test_package_exports_and_backward_compatibility_aliases(
    site14_config: PlantConfig,
    winter_day_utc: pd.DatetimeIndex,
) -> None:
    """Verify Room 2 public exports and thin backward-compatibility wrappers."""
    for symbol in (
        "calculate_solar_position",
        "calculate_clear_sky_poa",
        "calculate_faiman_cell_temperature",
        "calculate_clear_sky_power",
        "is_night",
    ):
        assert symbol in solar_core_pkg.__all__
        assert hasattr(solar_core_pkg, symbol)

    solpos_alias = compute_solar_position(
        winter_day_utc,
        lat=site14_config.lat,
        lon=site14_config.lon,
        elevation_m=site14_config.elevation_m,
    )
    solpos_direct = calculate_solar_position(winter_day_utc, site14_config)
    pd.testing.assert_frame_equal(solpos_alias, solpos_direct)

    power_alias = compute_clear_sky_power(
        solpos_alias,
        capacity_kwp=site14_config.capacity_kwp,
        tilt_deg=site14_config.tilt_deg,
        azimuth_deg=site14_config.azimuth_deg,
        gamma_per_c=site14_config.gamma_per_c,
        calibration_factor=site14_config.calibration_factor,
    )
    power_direct = calculate_clear_sky_power(winter_day_utc, site14_config)
    pd.testing.assert_series_equal(power_alias, power_direct)


@pytest.mark.parametrize(
    ("lat", "lon", "elevation_m"),
    [
        (95.0, 133.8748, 545.0),
        (-23.7618, 185.0, 545.0),
        (-23.7618, 133.8748, -600.0),
        (np.nan, 133.8748, 545.0),
        (True, 133.8748, 545.0),
    ],
    ids=["lat_out_of_range", "lon_out_of_range", "elevation_below_min", "nan_lat", "bool_lat"],
)
def test_compute_solar_position_invalid_coordinates_raise_value_error(
    winter_day_utc: pd.DatetimeIndex,
    lat: Any,
    lon: float,
    elevation_m: float,
) -> None:
    """Reject out-of-bounds, NaN, or boolean coordinates in compute_solar_position wrapper."""
    with pytest.raises(ValueError):
        compute_solar_position(winter_day_utc, lat=lat, lon=lon, elevation_m=elevation_m)


@pytest.mark.parametrize(
    ("solar_pos_arg", "capacity_kwp", "tilt_deg", "azimuth_deg", "gamma_per_c", "calibration_factor"),
    [
        ("not_a_dataframe", 5.4, 20.0, 0.0, -0.004, 0.92),
        ("empty_df", 5.4, 20.0, 0.0, -0.004, 0.92),
        ("naive_df", 5.4, 20.0, 0.0, -0.004, 0.92),
        ("valid_df", 0.0, 20.0, 0.0, -0.004, 0.92),
        ("valid_df", 5.4, 95.0, 0.0, -0.004, 0.92),
        ("valid_df", 5.4, 20.0, 360.0, -0.004, 0.92),
        ("valid_df", 5.4, 20.0, 0.0, 0.004, 0.92),
        ("valid_df", 5.4, 20.0, 0.0, -0.004, 0.0),
        ("valid_df", 5.4, 20.0, 0.0, -0.004, 1.8),
    ],
    ids=[
        "non_dataframe",
        "empty_dataframe",
        "naive_index_dataframe",
        "zero_capacity",
        "tilt_over_90",
        "azimuth_360",
        "positive_gamma",
        "zero_calibration",
        "calibration_over_1_5",
    ],
)
def test_compute_clear_sky_power_invalid_inputs_raise_value_error(
    winter_day_utc: pd.DatetimeIndex,
    solar_pos_arg: str,
    capacity_kwp: float,
    tilt_deg: float,
    azimuth_deg: float,
    gamma_per_c: float,
    calibration_factor: float,
) -> None:
    """Reject invalid DataFrames and out-of-bounds physical parameters in compute_clear_sky_power."""
    if solar_pos_arg == "not_a_dataframe":
        solar_pos: Any = pd.Series([1.0], index=winter_day_utc[:1])
    elif solar_pos_arg == "empty_df":
        solar_pos = pd.DataFrame(index=pd.DatetimeIndex([], tz="UTC"))
    elif solar_pos_arg == "naive_df":
        solar_pos = pd.DataFrame(index=pd.date_range("2026-06-21 00:00", periods=2, freq="1h"))
    else:
        solar_pos = pd.DataFrame(index=winter_day_utc[:2])

    with pytest.raises(ValueError):
        compute_clear_sky_power(
            solar_pos,
            capacity_kwp=capacity_kwp,
            tilt_deg=tilt_deg,
            azimuth_deg=azimuth_deg,
            gamma_per_c=gamma_per_c,
            calibration_factor=calibration_factor,
        )


def test_physics_module_static_purity_ast(repo_root: Path) -> None:
    """Audit packages/solar_core/physics.py AST for forbidden I/O, network, DB, or clock access."""
    physics_path = repo_root / "packages" / "solar_core" / "physics.py"
    tree = ast.parse(physics_path.read_text(encoding="utf-8"), filename=str(physics_path))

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
