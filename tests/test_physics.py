import pandas as pd
import pytest

from solar_core.config import PlantConfig
from solar_core.physics import calculate_solar_position


@pytest.fixture
def plant_config():
    return PlantConfig()


def test_solar_position_returns_expected_columns(plant_config):
    times = pd.date_range(
        "2026-06-21 00:00",
        periods=24,
        freq="h",
        tz="UTC",
    )

    result = calculate_solar_position(times, plant_config)

    expected_columns = [
        "apparent_zenith",
        "zenith",
        "apparent_elevation",
        "elevation",
        "azimuth",
    ]

    assert list(result.columns) == expected_columns
    assert len(result) == 24
    assert result.index.equals(times)


def test_solar_position_rejects_timezone_naive_index(plant_config):
    times = pd.date_range(
        "2026-06-21 00:00",
        periods=24,
        freq="h",
    )

    with pytest.raises(ValueError, match="timezone"):
        calculate_solar_position(times, plant_config)


def test_solar_position_normalizes_timezone_to_utc(plant_config):
    times = pd.date_range(
        "2026-06-21 00:00",
        periods=24,
        freq="h",
        tz="Australia/Darwin",
    )

    result = calculate_solar_position(times, plant_config)

    assert str(result.index.tz) == "UTC"