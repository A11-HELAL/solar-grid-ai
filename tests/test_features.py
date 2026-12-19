"""Unit, physics-consistency, anti-leakage, MR5, and AST purity tests for Room 2 features."""

import ast
from datetime import timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pvlib
import pytest

import solar_core
from solar_core.config import PlantConfig
from solar_core.features import (
    FEATURE_COLUMNS,
    HOURLY_LABEL_TO_CENTER,
    MONOTONE_CONSTRAINTS,
    build_features,
    extract_features,
    make_target,
)
from solar_core.physics import (
    calculate_clear_sky_poa,
    calculate_clear_sky_power,
    calculate_faiman_cell_temperature,
    calculate_solar_position,
)


@pytest.fixture
def site14_config() -> PlantConfig:
    """Return canonical DKASC Site 14 PlantConfig."""
    return PlantConfig()


def _sample_weather_df(tz: str = "UTC") -> pd.DataFrame:
    """Build a small daytime + nighttime weather DataFrame for Alice Springs."""
    times = pd.DatetimeIndex(
        [
            "2025-06-01 03:00:00",  # Solar noon in Alice Springs
            "2025-06-01 06:30:00",  # Afternoon (fractional hour)
            "2025-06-01 15:00:00",  # Deep night
        ],
        tz="UTC",
    ).tz_convert(tz)
    return pd.DataFrame(
        {
            "ts_utc": times,
            "ghi_wm2": [700.0, 350.0, 0.0],
            "dni_wm2": [850.0, 500.0, 0.0],
            "dhi_wm2": [80.0, 60.0, 0.0],
            "temp_ambient_c": [24.0, 22.0, 12.0],
            "wind_speed_ms": [2.0, 3.0, 1.5],
            "cloud_cover_pct": [10.0, 30.0, 80.0],
        }
    )


# ---------------------------------------------------------------------------
# Contract, exports, Faiman exactness, and anti-leakage
# ---------------------------------------------------------------------------


def test_locked_feature_columns_monotone_constraints_and_exports() -> None:
    """Enforce locked 16-column tuple, monotone constraints, and public solar_core exports."""
    expected_columns = (
        "ghi_wm2",
        "dni_wm2",
        "dhi_wm2",
        "poa_clear_wm2",
        "clear_sky_pu",
        "kc",
        "cloud_cover",
        "temp_air_c",
        "temp_module_c",
        "wind_ms",
        "solar_elevation",
        "solar_azimuth",
        "hour_sin",
        "hour_cos",
        "doy_sin",
        "doy_cos",
    )
    expected_constraints = (1, 1, 0, 0, 0, 1, -1, -1, -1, 0, 0, 0, 0, 0, 0, 0)

    assert FEATURE_COLUMNS == expected_columns
    assert MONOTONE_CONSTRAINTS == expected_constraints
    assert len(FEATURE_COLUMNS) == len(MONOTONE_CONSTRAINTS) == 16
    assert HOURLY_LABEL_TO_CENTER == pd.Timedelta(minutes=30)

    for symbol in (
        "FEATURE_COLUMNS",
        "MONOTONE_CONSTRAINTS",
        "HOURLY_LABEL_TO_CENTER",
        "build_features",
        "make_target",
        "extract_features",
    ):
        assert symbol in solar_core.__all__
        assert hasattr(solar_core, symbol)


def _expected_physics_columns(
    weather: pd.DataFrame,
    times_geom: pd.DatetimeIndex,
    config: PlantConfig,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute reference Faiman module temp, clear-sky POA/PU, and solar angles at times_geom."""
    solpos = calculate_solar_position(times_geom, config)
    dni_series = pd.Series(weather["dni_wm2"].to_numpy(), index=times_geom)
    ghi_series = pd.Series(weather["ghi_wm2"].to_numpy(), index=times_geom)
    dhi_series = pd.Series(weather["dhi_wm2"].to_numpy(), index=times_geom)
    temp_series = pd.Series(weather["temp_ambient_c"].to_numpy(), index=times_geom)
    wind_series = pd.Series(weather["wind_speed_ms"].to_numpy(), index=times_geom)

    transposed = pvlib.irradiance.get_total_irradiance(
        surface_tilt=config.tilt_deg,
        surface_azimuth=config.azimuth_deg,
        solar_zenith=solpos["apparent_zenith"],
        solar_azimuth=solpos["azimuth"],
        dni=dni_series,
        ghi=ghi_series,
        dhi=dhi_series,
    )
    poa_expected = transposed["poa_global"].where(solpos["apparent_zenith"] < 90.0, 0.0).clip(lower=0.0)
    faiman_expected = calculate_faiman_cell_temperature(poa_expected, temp_series, wind_series)
    clear_poa = calculate_clear_sky_poa(times_geom, config)
    clear_temp = calculate_faiman_cell_temperature(clear_poa, temp_series, wind_series)
    clear_pu = calculate_clear_sky_power(times_geom, config, cell_temp_c=clear_temp) / config.capacity_kwp
    return (
        faiman_expected.to_numpy(),
        clear_poa.to_numpy(),
        clear_pu.to_numpy(),
        solpos["apparent_elevation"].to_numpy(),
        solpos["azimuth"].to_numpy(),
    )


def test_build_features_matches_physics_faiman_and_does_not_mutate_input(
    site14_config: PlantConfig,
) -> None:
    """Verify midpoint geometry default, zero-offset legacy parity, and input immutability."""
    weather = _sample_weather_df()
    snapshot = weather.copy(deep=True)

    features = build_features(weather, site14_config)
    pd.testing.assert_frame_equal(weather, snapshot)

    assert tuple(features.columns) == FEATURE_COLUMNS
    assert all(dtype == np.float64 for dtype in features.dtypes)
    assert str(features.index.tz) == "UTC"
    assert features.index.equals(pd.DatetimeIndex(weather["ts_utc"]).tz_convert("UTC"))
    assert np.isfinite(features.to_numpy()).all()

    midpoint_times = features.index - HOURLY_LABEL_TO_CENTER
    exp_temp, exp_poa, exp_pu, exp_elev, exp_azim = _expected_physics_columns(
        weather, midpoint_times, site14_config
    )
    np.testing.assert_allclose(features["temp_module_c"].to_numpy(), exp_temp, rtol=1e-12)
    np.testing.assert_allclose(features["poa_clear_wm2"].to_numpy(), exp_poa, rtol=1e-12)
    np.testing.assert_allclose(features["clear_sky_pu"].to_numpy(), exp_pu, rtol=1e-12)
    np.testing.assert_allclose(features["solar_elevation"].to_numpy(), exp_elev, rtol=1e-12)
    np.testing.assert_allclose(features["solar_azimuth"].to_numpy(), exp_azim, rtol=1e-12)
    assert features["clear_sky_pu"].iloc[2] == 0.0

    # Explicit geometry_offset=0 reproduces exact instantaneous physics.py output.
    inst_features = build_features(weather, site14_config, geometry_offset=pd.Timedelta(0))
    inst_temp, inst_poa, inst_pu, inst_elev, inst_azim = _expected_physics_columns(
        weather, features.index, site14_config
    )
    np.testing.assert_allclose(inst_features["temp_module_c"].to_numpy(), inst_temp, rtol=1e-12)
    np.testing.assert_allclose(inst_features["poa_clear_wm2"].to_numpy(), inst_poa, rtol=1e-12)
    np.testing.assert_allclose(inst_features["clear_sky_pu"].to_numpy(), inst_pu, rtol=1e-12)
    np.testing.assert_allclose(inst_features["solar_elevation"].to_numpy(), inst_elev, rtol=1e-12)
    np.testing.assert_allclose(inst_features["solar_azimuth"].to_numpy(), inst_azim, rtol=1e-12)
    for cycl_col in ("hour_sin", "hour_cos", "doy_sin", "doy_cos"):
        np.testing.assert_allclose(features[cycl_col].to_numpy(), inst_features[cycl_col].to_numpy())

    # Appending a future row must not alter earlier rows (no lookahead/lag leakage).
    future_row = weather.iloc[[-1]].assign(ts_utc=pd.Timestamp("2025-06-01 16:00:00", tz="UTC"))
    extended = build_features(pd.concat([weather, future_row], ignore_index=True), site14_config)
    pd.testing.assert_frame_equal(features, extended.iloc[: len(features)])


def test_midpoint_offset_matches_1min_hourly_average_better_than_instantaneous(
    site14_config: PlantConfig,
) -> None:
    """Midpoint (t - 30min) solar geometry cuts right-labeled hourly bias vs instantaneous t."""
    idx_1min = pd.date_range("2025-03-21 00:01:00", periods=24 * 60, freq="1min", tz="UTC")
    loc = pvlib.location.Location(
        site14_config.lat, site14_config.lon, tz="UTC", altitude=site14_config.elevation_m
    )
    solpos_1min = calculate_solar_position(idx_1min, site14_config)
    cs_1min = loc.get_clearsky(idx_1min, model="ineichen", solar_position=solpos_1min)
    poa_clear_1min = calculate_clear_sky_poa(idx_1min, site14_config)
    temp_air_1min = pd.Series(25.0, index=idx_1min)
    wind_1min = pd.Series(2.0, index=idx_1min)
    cell_temp_1min = calculate_faiman_cell_temperature(poa_clear_1min, temp_air_1min, wind_1min)
    power_1min = calculate_clear_sky_power(idx_1min, site14_config, cell_temp_c=cell_temp_1min)

    hourly_weather = pd.DataFrame(
        {
            "ghi_wm2": cs_1min["ghi"],
            "dni_wm2": cs_1min["dni"],
            "dhi_wm2": cs_1min["dhi"],
            "temp_ambient_c": temp_air_1min,
            "wind_speed_ms": wind_1min,
            "cloud_cover_pct": pd.Series(0.0, index=idx_1min),
        }
    ).resample("1h", closed="right", label="right").mean()
    true_avg_kw = power_1min.resample("1h", closed="right", label="right").mean()

    feats_mid = build_features(hourly_weather, site14_config, geometry_offset=HOURLY_LABEL_TO_CENTER)
    feats_inst = build_features(hourly_weather, site14_config, geometry_offset=pd.Timedelta(0))

    day_mask = true_avg_kw > 1.0
    assert day_mask.sum() >= 6
    pred_mid_kw = feats_mid["clear_sky_pu"] * site14_config.capacity_kwp
    pred_inst_kw = feats_inst["clear_sky_pu"] * site14_config.capacity_kwp

    rel_err_mid = np.abs(pred_mid_kw[day_mask] - true_avg_kw[day_mask]) / true_avg_kw[day_mask]
    rel_err_inst = np.abs(pred_inst_kw[day_mask] - true_avg_kw[day_mask]) / true_avg_kw[day_mask]

    assert float(rel_err_mid.max()) < 0.03
    assert float(rel_err_mid.mean()) < float(rel_err_inst.mean())


# ---------------------------------------------------------------------------
# Aliases, timestamp handling, MR5, kc, and cyclical encodings
# ---------------------------------------------------------------------------


def test_aliases_int_float_compatibility_and_conflict_rejection(
    site14_config: PlantConfig,
) -> None:
    """Support short aliases, wind_speed_10m, numeric-equal int/float duplicates, and reject conflicts."""
    short_df = _sample_weather_df().rename(
        columns={
            "temp_ambient_c": "temp_air_c",
            "wind_speed_ms": "wind_speed_10m",
            "cloud_cover_pct": "cloud_cover",
        }
    )
    base_features = build_features(_sample_weather_df(), site14_config)
    short_features = build_features(short_df, site14_config)
    pd.testing.assert_frame_equal(base_features, short_features)

    # Matching int and float columns for the same semantic field should be accepted.
    dual_df = _sample_weather_df()
    dual_df["temp_air_c"] = [24, 22, 12]
    dual_features = build_features(dual_df, site14_config)
    pd.testing.assert_frame_equal(base_features, dual_features)

    # Conflicting alias values must raise ValueError.
    dual_df.loc[0, "temp_air_c"] = 99
    with pytest.raises(ValueError, match="conflicting values"):
        build_features(dual_df, site14_config)


def test_datetime_index_mixed_offsets_and_mr5_timezone_invariance(
    site14_config: PlantConfig,
) -> None:
    """Support DatetimeIndex input, mixed-offset ISO strings, and MR5 Darwin==UTC invariance."""
    utc_df = _sample_weather_df(tz="UTC")
    darwin_df = _sample_weather_df(tz="Australia/Darwin")
    indexed_df = utc_df.drop(columns=["ts_utc"]).set_index(pd.DatetimeIndex(utc_df["ts_utc"]))

    features_utc = build_features(utc_df, site14_config)
    features_darwin = build_features(darwin_df, site14_config)
    features_indexed = build_features(indexed_df, site14_config)

    pd.testing.assert_frame_equal(features_utc, features_darwin)
    pd.testing.assert_frame_equal(features_utc, features_indexed)

    mixed_df = utc_df.iloc[:2].copy()
    mixed_df["ts_utc"] = [
        "2025-06-01T03:00:00+00:00",
        "2025-06-01T16:00:00+09:30",  # Identical instant to 2025-06-01T06:30:00Z
    ]
    features_mixed = build_features(mixed_df, site14_config)
    pd.testing.assert_frame_equal(features_mixed, features_utc.iloc[:2])


def test_kc_night_zeroing_low_ghi_guard_and_cloud_enhancement_clip(
    site14_config: PlantConfig,
) -> None:
    """Zero kc at night/low clear-sky GHI and clip daytime cloud enhancement strictly at 1.2."""
    times = pd.DatetimeIndex(
        [
            "2025-06-01 03:00:00+00:00",  # High noon: extreme GHI tests 1.2 clip
            "2025-06-01 21:45:00+00:00",  # Near-horizon twilight: clear-sky power < 0.1 kW -> kc == 0.0
            "2025-06-01 15:00:00+00:00",  # Deep night -> kc == 0.0
        ]
    )
    weather = pd.DataFrame(
        {
            "ts_utc": times,
            "ghi_wm2": [2500.0, 200.0, 50.0],
            "dni_wm2": [900.0, 100.0, 0.0],
            "dhi_wm2": [200.0, 50.0, 50.0],
            "temp_air_c": [25.0, 18.0, 15.0],
            "wind_ms": [2.0, 1.0, 1.0],
            "cloud_cover": [20.0, 10.0, 0.0],
        }
    )
    features = build_features(weather, site14_config)

    assert features["kc"].iloc[0] == pytest.approx(1.2)
    assert features["kc"].iloc[1] == 0.0
    assert features["kc"].iloc[2] == 0.0


def test_cyclical_encodings_unit_circle_and_quarter_day_values(
    site14_config: PlantConfig,
) -> None:
    """Encode UTC fractional hours (/24.0) and day_of_year (/365.25) on the unit circle."""
    times = pd.DatetimeIndex(
        [
            "2025-01-01 00:00:00+00:00",
            "2025-01-01 06:00:00+00:00",
            "2025-01-01 12:00:00+00:00",
            "2025-01-01 18:00:00+00:00",
            "2025-01-01 06:30:00+00:00",
        ]
    )
    weather = pd.DataFrame(
        {
            "ts_utc": times,
            "ghi_wm2": [0.0] * 5,
            "dni_wm2": [0.0] * 5,
            "dhi_wm2": [0.0] * 5,
            "temp_air_c": [25.0] * 5,
            "wind_ms": [2.0] * 5,
            "cloud_cover": [0.0] * 5,
        }
    )
    features = build_features(weather, site14_config)

    np.testing.assert_allclose(
        features["hour_sin"] ** 2 + features["hour_cos"] ** 2,
        1.0,
        atol=1e-12,
    )
    np.testing.assert_allclose(
        features["doy_sin"] ** 2 + features["doy_cos"] ** 2,
        1.0,
        atol=1e-12,
    )
    np.testing.assert_allclose(features["hour_sin"].iloc[:4], [0.0, 1.0, 0.0, -1.0], atol=1e-12)
    np.testing.assert_allclose(features["hour_cos"].iloc[:4], [1.0, 0.0, -1.0, 0.0], atol=1e-12)

    expected_half_hour = 2.0 * np.pi * (6.5 / 24.0)
    assert features["hour_sin"].iloc[4] == pytest.approx(np.sin(expected_half_hour), abs=1e-12)
    assert features["hour_cos"].iloc[4] == pytest.approx(np.cos(expected_half_hour), abs=1e-12)


# ---------------------------------------------------------------------------
# make_target
# ---------------------------------------------------------------------------


def test_make_target_filters_night_clips_ratio_and_weights_by_clear_sky_squared() -> None:
    """Filter night rows, clip ratio r to [0.0, 1.25], and set sample_weight == clear_sky_kw ** 2."""
    idx = pd.date_range("2025-06-01 01:00", periods=6, freq="1h", tz="UTC")
    clear_sky = pd.Series([0.0, 0.05, 2.0, 4.0, 3.0, 3.0], index=idx)
    actual = pd.Series([0.2, 0.01, -0.3, 3.6, 3.45, 4.5], index=idx)
    zenith = pd.Series([110.0, 88.0, 90.0, 50.0, 55.0, 60.0], index=idx)

    # Row 0: clear=0 (<0.1), Row 1: clear=0.05 (<0.1), Row 2: zenith=90.0 -> excluded.
    # Row 4: 3.45 / 3.0 = 1.15 passes unclipped; Row 5: 4.5 / 3.0 = 1.5 clips to 1.25.
    target_df = make_target(actual, clear_sky, apparent_zenith_deg=zenith)

    assert list(target_df.columns) == ["target_ratio", "sample_weight"]
    assert all(dtype == np.float64 for dtype in target_df.dtypes)
    assert target_df.index.equals(idx[3:])
    np.testing.assert_allclose(target_df["target_ratio"].to_numpy(), [0.9, 1.15, 1.25], rtol=1e-12)
    np.testing.assert_allclose(target_df["sample_weight"].to_numpy(), [16.0, 9.0, 9.0], rtol=1e-12)

    # Without zenith override, negative actual power at row 2 clips to 0.0.
    target_no_zenith = make_target(actual, clear_sky)
    assert target_no_zenith["target_ratio"].iloc[0] == 0.0


def test_make_target_all_night_returns_empty_float64_dataframe() -> None:
    """Return empty float64 DataFrame with expected columns when all rows are night."""
    idx = pd.date_range("2025-06-01 14:00", periods=3, freq="1h", tz="UTC")
    clear_sky = pd.Series([0.0, 0.05, 0.09], index=idx)
    actual = pd.Series([0.0, 0.01, 0.02], index=idx)

    target_df = make_target(actual, clear_sky)
    assert target_df.empty
    assert list(target_df.columns) == ["target_ratio", "sample_weight"]
    assert target_df["target_ratio"].dtype == np.float64
    assert target_df["sample_weight"].dtype == np.float64


@pytest.mark.parametrize(
    ("actual", "clear_sky", "threshold"),
    [
        (pd.Series([1.0, np.nan]), pd.Series([2.0, 2.0]), 0.1),
        (pd.Series([1.0, 1.0]), pd.Series([2.0, np.inf]), 0.1),
        (pd.Series([True, False]), pd.Series([2.0, 2.0]), 0.1),
        (pd.Series([1.0, 1.0]), pd.Series([2.0, -0.5]), 0.1),
        (pd.Series([1.0, 1.0]), pd.Series([2.0, 2.0]), True),
        (pd.Series([1.0, 1.0]), pd.Series([2.0, 2.0]), -0.1),
    ],
    ids=["nan_actual", "inf_clear", "bool_actual", "negative_clear", "bool_threshold", "neg_threshold"],
)
def test_make_target_invalid_inputs_raise_value_error(
    actual: pd.Series,
    clear_sky: pd.Series,
    threshold: Any,
) -> None:
    """Reject non-finite, boolean, and invalid-bound inputs in make_target."""
    idx = pd.date_range("2025-06-01 03:00", periods=2, freq="1h", tz="UTC")
    actual = actual.set_axis(idx)
    clear_sky = clear_sky.set_axis(idx)

    with pytest.raises(ValueError):
        make_target(actual, clear_sky, night_threshold_kw=threshold)


def test_make_target_soiling_loss_normalization_and_round_trip() -> None:
    """Recover identical clean target ratio under 5% soiling and verify single-counting round-trip."""
    idx = pd.date_range("2025-06-01 01:00", periods=4, freq="1h", tz="UTC")
    clear_sky = pd.Series([0.0, 2.0, 4.0, 3.0], index=idx)
    actual_clean = pd.Series([0.0, 1.8, 3.6, 2.4], index=idx)
    soiling_loss = pd.Series([5.0, 5.0, 5.0, 5.0], index=idx)
    actual_soiled = 0.95 * actual_clean

    clean_target = make_target(actual_clean, clear_sky)
    zero_soiling_target = make_target(actual_clean, clear_sky, soiling_loss_pct=pd.Series(0.0, index=idx))
    normalized_target = make_target(actual_soiled, clear_sky, soiling_loss_pct=soiling_loss)
    darwin_target = make_target(
        actual_soiled,
        clear_sky,
        soiling_loss_pct=soiling_loss.tz_convert("Australia/Darwin"),
    )

    pd.testing.assert_frame_equal(clean_target, zero_soiling_target)
    pd.testing.assert_frame_equal(normalized_target, clean_target, rtol=1e-12, atol=1e-12)
    pd.testing.assert_frame_equal(darwin_target, normalized_target)

    # Round-trip reconstruction matches soiled measured power once without double-counting.
    reconstructed = (
        normalized_target["target_ratio"]
        * clear_sky.loc[normalized_target.index]
        * (1.0 - soiling_loss.loc[normalized_target.index] / 100.0)
    )
    np.testing.assert_allclose(reconstructed.to_numpy(), actual_soiled.loc[normalized_target.index].to_numpy(), rtol=1e-12)


@pytest.mark.parametrize(
    "bad_soiling",
    [
        pd.Series([5.0, np.nan]),
        pd.Series([5.0, np.inf]),
        pd.Series([5.0, -0.1]),
        pd.Series([5.0, 100.0]),
        pd.Series([5.0, 105.0]),
        pd.Series([True, False]),
        [5.0, 5.0],
    ],
    ids=["nan", "inf", "negative", "exact_100", "above_100", "bool_series", "non_series"],
)
def test_make_target_rejects_invalid_soiling_loss_pct(bad_soiling: Any) -> None:
    """Reject NaN/Inf, negative, >= 100%, boolean, non-Series, and misaligned soiling_loss_pct."""
    idx = pd.date_range("2025-06-01 03:00", periods=2, freq="1h", tz="UTC")
    clear_sky = pd.Series([3.0, 3.0], index=idx)
    actual = pd.Series([2.5, 2.5], index=idx)

    if isinstance(bad_soiling, pd.Series):
        bad_soiling = bad_soiling.set_axis(idx)
    with pytest.raises(ValueError):
        make_target(actual, clear_sky, soiling_loss_pct=bad_soiling)


def test_make_target_rejects_misaligned_and_all_night_invalid_soiling() -> None:
    """Reject index-misaligned soiling_loss_pct and validate even when all rows are night."""
    idx = pd.date_range("2025-06-01 03:00", periods=2, freq="1h", tz="UTC")
    clear_day = pd.Series([3.0, 3.0], index=idx)
    actual = pd.Series([2.5, 2.5], index=idx)
    with pytest.raises(ValueError, match="index"):
        make_target(actual, clear_day, soiling_loss_pct=pd.Series([5.0, 5.0], index=idx.shift(1, freq="1h")))

    clear_night = pd.Series([0.0, 0.05], index=idx)
    with pytest.raises(ValueError, match="soiling_loss_pct"):
        make_target(actual, clear_night, soiling_loss_pct=pd.Series([0.0, 100.0], index=idx))


def test_make_target_index_mismatch_raises_value_error() -> None:
    """Reject mismatched indices between actual_power_kw and clear_sky_kw."""
    idx = pd.date_range("2025-06-01 03:00", periods=2, freq="1h", tz="UTC")
    actual = pd.Series([1.0, 2.0], index=idx)
    clear_sky = pd.Series([2.0, 3.0], index=idx.shift(1, freq="1h"))
    with pytest.raises(ValueError, match="index"):
        make_target(actual, clear_sky)


# ---------------------------------------------------------------------------
# Defensive edge-case rejections, backward compatibility, and AST purity
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mutator", "exc_type"),
    [
        (lambda df: df.assign(ts_utc=df["ts_utc"].dt.tz_localize(None)), ValueError),
        (
            lambda df: df.assign(
                ts_utc=["2025-06-01T03:00:00Z", "2025-06-01 06:30:00", "2025-06-01T15:00:00Z"]
            ),
            ValueError,
        ),
        (lambda df: df.assign(ts_utc=[df["ts_utc"].iloc[0], pd.NaT, df["ts_utc"].iloc[2]]), ValueError),
        (lambda df: df.assign(ts_utc=["2025-06-01T03:00:00Z", "bad-ts", "2025-06-01T15:00:00Z"]), ValueError),
        (lambda df: df.assign(ts_utc=[0, 1, 2]), ValueError),
        (lambda df: df.assign(ts_utc=pd.to_timedelta(["1h", "2h", "3h"])), ValueError),
        (lambda df: df.set_index(df["ts_utc"].dt.tz_localize(None)).drop(columns=["ts_utc"]), ValueError),
        (lambda df: df.iloc[0:0], ValueError),
        (lambda df: df.drop(columns=["ghi_wm2"]), ValueError),
        (lambda df: df.drop(columns=["cloud_cover_pct"]), ValueError),
        (lambda df: df.assign(wind_speed_ms=[1.0, np.nan, 1.5]), ValueError),
        (lambda df: df.assign(temp_ambient_c=[24.0, np.inf, 12.0]), ValueError),
        (lambda df: df.assign(ghi_wm2=[True, False, True]), ValueError),
        (lambda df: df.assign(temp_ambient_c=pd.Series([True, 22.0, 12.0], dtype=object)), ValueError),
        (lambda df: df.assign(wind_speed_ms=pd.to_timedelta(["1h", "2h", "3h"])), ValueError),
        (lambda df: df.assign(temp_ambient_c=df["ts_utc"]), ValueError),
        (lambda df: df.assign(ghi_wm2=pd.Series(["700.0", "350.0", "0.0"])), ValueError),
        (lambda df: df.assign(dni_wm2=[-1.0, 500.0, 0.0]), ValueError),
        (lambda df: df.assign(wind_speed_ms=[1.0, -0.1, 1.5]), ValueError),
        (lambda df: df.assign(cloud_cover_pct=[-5.0, 30.0, 80.0]), ValueError),
        (lambda df: df.assign(cloud_cover_pct=[10.0, 105.0, 80.0]), ValueError),
    ],
    ids=[
        "naive_ts_utc",
        "mixed_aware_and_naive_strings",
        "nat_ts_utc",
        "invalid_string_ts_utc",
        "numeric_ts_utc",
        "timedelta_ts_utc",
        "naive_index",
        "empty_df",
        "missing_ghi",
        "missing_cloud_cover",
        "nan_wind",
        "inf_temp",
        "bool_ghi",
        "object_bool_temp",
        "timedelta_wind",
        "datetime_temp",
        "string_ghi",
        "negative_dni",
        "negative_wind",
        "cloud_below_0",
        "cloud_above_100",
    ],
)
def test_build_features_rejects_invalid_inputs(
    site14_config: PlantConfig,
    mutator: Any,
    exc_type: type[Exception],
) -> None:
    """Reject malformed timestamps, empty frames, missing columns, bad dtypes, and out-of-range values."""
    bad_df = mutator(_sample_weather_df())
    with pytest.raises(exc_type):
        build_features(bad_df, site14_config)


def test_build_features_rejects_invalid_container_and_config_types(
    site14_config: PlantConfig,
) -> None:
    """Raise TypeError when non-DataFrame or non-PlantConfig arguments are passed."""
    with pytest.raises(TypeError):
        build_features({"ghi_wm2": [100.0]}, site14_config)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        build_features(_sample_weather_df(), {"capacity_kwp": 5.4})  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "bad_offset",
    [pd.NaT, True, timedelta(minutes=30), "30min", 30, None],
    ids=["nat", "bool", "stdlib_timedelta", "str", "int", "none"],
)
def test_build_features_rejects_invalid_geometry_offset(
    site14_config: PlantConfig,
    bad_offset: Any,
) -> None:
    """Reject NaT, booleans, strings, ints, and None for geometry_offset."""
    with pytest.raises(ValueError, match="geometry_offset"):
        build_features(_sample_weather_df(), site14_config, geometry_offset=bad_offset)


def test_extract_features_backward_compatibility_and_custom_config(
    site14_config: PlantConfig,
) -> None:
    """Verify extract_features defaults to Site 14 config, forwards geometry_offset, and honors custom PlantConfig."""
    weather = _sample_weather_df()
    pd.testing.assert_frame_equal(extract_features(weather), build_features(weather, site14_config))
    pd.testing.assert_frame_equal(
        extract_features(weather, geometry_offset=pd.Timedelta(0)),
        build_features(weather, site14_config, geometry_offset=pd.Timedelta(0)),
    )

    doubled_cfg = PlantConfig(capacity_kwp=10.8, inverter_ac_cap_kw=10.0)
    default_features = extract_features(weather)
    doubled_features = extract_features(weather, config=doubled_cfg)
    np.testing.assert_allclose(
        doubled_features["clear_sky_pu"].to_numpy(),
        default_features["clear_sky_pu"].to_numpy(),
        rtol=1e-12,
    )

    # Verify MR6 scale invariance holds at inverter-clipped summer solstice peak too.
    solstice_weather = pd.DataFrame(
        {
            "ts_utc": pd.DatetimeIndex(["2026-12-21 03:00:00+00:00"]),
            "ghi_wm2": [1050.0],
            "dni_wm2": [920.0],
            "dhi_wm2": [130.0],
            "temp_ambient_c": [0.0],
            "wind_speed_ms": [10.0],
            "cloud_cover_pct": [5.0],
        }
    )
    solstice_default = extract_features(solstice_weather)
    solstice_doubled = extract_features(solstice_weather, config=doubled_cfg)
    assert solstice_default["clear_sky_pu"].iloc[0] == pytest.approx(5.0 / 5.4, rel=1e-12)
    np.testing.assert_allclose(
        solstice_doubled["clear_sky_pu"].to_numpy(),
        solstice_default["clear_sky_pu"].to_numpy(),
        rtol=1e-12,
    )


def test_features_module_static_purity_ast(repo_root: Path) -> None:
    """Audit packages/solar_core/features.py AST for zero DB, network, file I/O, or clock imports."""
    features_path = repo_root / "packages" / "solar_core" / "features.py"
    tree = ast.parse(features_path.read_text(encoding="utf-8"), filename=str(features_path))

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
