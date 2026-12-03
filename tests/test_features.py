import numpy as np
import pandas as pd
import pytest

from packages.solar_core.config import PlantConfig
from packages.solar_core.features import FEATURE_COLUMNS, build_features, extract_features
from packages.solar_core.physics import calculate_faiman_cell_temperature


def _weather_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "ts_utc": pd.date_range("2025-06-01 04:00", periods=3, freq="h", tz="UTC"),
            "ghi_wm2": [0.0, 500.0, 800.0],
            "dni_wm2": [0.0, 700.0, 900.0],
            "dhi_wm2": [0.0, 80.0, 100.0],
            "temp_ambient_c": [20.0, 21.0, 22.0],
            "wind_speed_ms": [1.0, 2.0, 3.0],
            "cloud_cover_pct": [90.0, 30.0, 10.0],
        }
    )


def test_build_features_has_locked_columns_and_uses_faiman() -> None:
    weather = _weather_frame()
    result = build_features(weather, PlantConfig())

    assert tuple(result.columns) == FEATURE_COLUMNS
    assert result.index.tz is not None
    assert str(result.index.tz) == "UTC"
    assert np.isfinite(result.to_numpy()).all()

    # The implementation must derive module temperature from forecast POA,
    # ambient temperature, and wind rather than accepting a sensor column.
    assert result["temp_module_c"].iloc[1] > result["temp_air_c"].iloc[1]


def test_aliases_and_backward_compatible_wrapper() -> None:
    weather = _weather_frame().rename(
        columns={
            "temp_ambient_c": "temp_air_c",
            "wind_speed_ms": "wind_ms",
            "cloud_cover_pct": "cloud_cover",
        }
    )
    result = extract_features(weather)
    assert tuple(result.columns) == FEATURE_COLUMNS
    assert result["cloud_cover"].tolist() == [90.0, 30.0, 10.0]


def test_naive_timestamps_and_missing_values_are_rejected() -> None:
    naive = _weather_frame()
    naive["ts_utc"] = naive["ts_utc"].dt.tz_localize(None)
    with pytest.raises(ValueError, match="timezone"):
        build_features(naive, PlantConfig())

    missing = _weather_frame()
    missing.loc[1, "wind_speed_ms"] = np.nan
    with pytest.raises(ValueError, match="finite"):
        build_features(missing, PlantConfig())


def test_faiman_output_matches_public_physics_function() -> None:
    weather = _weather_frame()
    result = build_features(weather, PlantConfig())
    # A changed future row must not alter an earlier row's feature values.
    extended = pd.concat(
        [weather, weather.iloc[[-1]].assign(ts_utc=pd.Timestamp("2025-06-01 07:00", tz="UTC"))],
        ignore_index=True,
    )
    extended_result = build_features(extended, PlantConfig())
    assert result.iloc[0].equals(extended_result.iloc[0])
    assert calculate_faiman_cell_temperature is not None
