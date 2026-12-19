"""Unit, determinism, soiling/rain/fault simulation, scaling, and AST tests for solar_core.sim."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

import solar_core
from solar_core.config import PlantConfig
from solar_core.sim import (
    SOILING_RATE_ALICE_SPRINGS,
    SOILING_RATE_CLEAN,
    SOILING_RATE_HEAVY,
    SOILING_RATE_MODERATE,
    generate_synthetic_profile,
)


def test_sim_exports_and_locked_soiling_rate_constants() -> None:
    """Verify public exports and locked simulation soiling rates."""
    assert SOILING_RATE_CLEAN == 0.0
    assert SOILING_RATE_ALICE_SPRINGS == 0.0007
    assert SOILING_RATE_MODERATE == 0.0015
    assert SOILING_RATE_HEAVY == 0.0030
    for symbol in (
        "SOILING_RATE_CLEAN",
        "SOILING_RATE_ALICE_SPRINGS",
        "SOILING_RATE_MODERATE",
        "SOILING_RATE_HEAVY",
        "generate_synthetic_profile",
    ):
        assert symbol in solar_core.__all__
        assert hasattr(solar_core, symbol)


def test_generate_synthetic_profile_determinism_and_seed_variation() -> None:
    """Verify fixed seed gives bit-identical output and different seeds alter noisy output."""
    idx = pd.date_range("2025-03-21 00:00", periods=72, freq="1h", tz="UTC")
    df_a = generate_synthetic_profile(idx, noise_std=0.02, seed=42)
    df_b = generate_synthetic_profile(idx, noise_std=0.02, seed=42)
    df_c = generate_synthetic_profile(idx, noise_std=0.02, seed=99)

    assert list(df_a.columns) == [
        "power_kw",
        "poa_wm2",
        "temp_ambient_c",
        "temp_module_c",
        "wind_speed_ms",
        "clear_sky_kw",
        "soiling_factor",
        "quality_flag",
    ]
    assert df_a.index.name == "ts_utc"
    assert (df_a["quality_flag"] == "ok").all()
    pd.testing.assert_frame_equal(df_a, df_b)
    assert not np.allclose(df_a["power_kw"].to_numpy(), df_c["power_kw"].to_numpy())


@pytest.mark.parametrize(
    "rate",
    [SOILING_RATE_CLEAN, SOILING_RATE_ALICE_SPRINGS, SOILING_RATE_MODERATE, SOILING_RATE_HEAVY],
    ids=["clean", "alice_springs", "moderate", "heavy"],
)
def test_generate_synthetic_profile_all_locked_rates_and_start_day(rate: float) -> None:
    """Verify exact daily soiling_factor progression across all 4 locked rates and start delay."""
    start_day = 14
    n_days = 25
    idx = pd.date_range("2025-03-01 00:00", periods=n_days * 24, freq="1h", tz="UTC")
    df = generate_synthetic_profile(
        idx,
        soiling_rate_per_day=rate,
        soiling_start_day=start_day,
    )
    daily_factors = df.groupby(df.index.date)["soiling_factor"].first().to_numpy()
    expected = [
        1.0 if d < start_day else max(0.05, 1.0 - rate * (d - start_day + 1))
        for d in range(n_days)
    ]
    np.testing.assert_allclose(daily_factors, expected, rtol=1e-12)


def test_full_and_partial_rain_recovery_and_fault_injection() -> None:
    """Verify full/partial rain resets on soiling_factor and targeted fault_day power drop."""
    idx = pd.date_range("2025-04-01 00:00", periods=10 * 24, freq="1h", tz="UTC")
    rate = 0.01

    full_rain = generate_synthetic_profile(
        idx, soiling_rate_per_day=rate, rain_days=(5,), rain_recovery_fraction=1.0
    )
    full_factors = full_rain.groupby(full_rain.index.date)["soiling_factor"].first().to_numpy()
    assert full_factors[4] == pytest.approx(0.95, rel=1e-12)
    assert full_factors[5] == pytest.approx(1.0, rel=1e-12)
    assert full_factors[6] == pytest.approx(0.99, rel=1e-12)

    partial_rain = generate_synthetic_profile(
        idx, soiling_rate_per_day=rate, rain_days=(5,), rain_recovery_fraction=0.5
    )
    partial_factors = partial_rain.groupby(partial_rain.index.date)["soiling_factor"].first().to_numpy()
    assert partial_factors[5] == pytest.approx(0.975, rel=1e-12)  # loss halved 0.05 -> 0.025

    baseline = generate_synthetic_profile(idx, fault_drop_fraction=0.0)
    faulted = generate_synthetic_profile(idx, fault_day=4, fault_drop_fraction=0.30)
    day_mask = faulted.index.date == pd.Timestamp("2025-04-05").date()
    np.testing.assert_allclose(
        faulted.loc[day_mask, "power_kw"].to_numpy(),
        0.70 * baseline.loc[day_mask, "power_kw"].to_numpy(),
        rtol=1e-12,
    )
    np.testing.assert_allclose(
        faulted.loc[~day_mask, "power_kw"].to_numpy(),
        baseline.loc[~day_mask, "power_kw"].to_numpy(),
        rtol=1e-12,
    )


def test_capacity_scaling_and_nighttime_zero_power() -> None:
    """Verify MR6 linear capacity scaling and strict 0.0 kW output during nighttime."""
    idx = pd.date_range("2025-05-10 00:00", periods=48, freq="1h", tz="UTC")
    df_base = generate_synthetic_profile(
        idx, capacity_kwp=5.4, soiling_rate_per_day=SOILING_RATE_HEAVY, noise_std=0.01, seed=7
    )
    df_doubled = generate_synthetic_profile(
        idx, capacity_kwp=10.8, soiling_rate_per_day=SOILING_RATE_HEAVY, noise_std=0.01, seed=7
    )

    night_mask = df_base["clear_sky_kw"] == 0.0
    assert night_mask.any()
    assert (df_base.loc[night_mask, "power_kw"] == 0.0).all()
    assert (df_doubled.loc[night_mask, "power_kw"] == 0.0).all()
    np.testing.assert_allclose(df_doubled["power_kw"].to_numpy(), 2.0 * df_base["power_kw"].to_numpy(), rtol=1e-12)
    np.testing.assert_allclose(df_doubled["clear_sky_kw"].to_numpy(), 2.0 * df_base["clear_sky_kw"].to_numpy(), rtol=1e-12)


@pytest.mark.parametrize(
    ("kwargs", "exc_type"),
    [
        ({"capacity_kwp": True}, ValueError),
        ({"capacity_kwp": 0.0}, ValueError),
        ({"config": {"capacity_kwp": 5.4}}, TypeError),
        ({"soiling_rate_per_day": 1.0}, ValueError),
        ({"soiling_rate_per_day": -0.01}, ValueError),
        ({"soiling_start_day": -1}, ValueError),
        ({"soiling_start_day": True}, ValueError),
        ({"rain_days": "5"}, ValueError),
        ({"rain_days": [True]}, ValueError),
        ({"rain_recovery_fraction": 0.0}, ValueError),
        ({"rain_recovery_fraction": 1.2}, ValueError),
        ({"fault_day": -1}, ValueError),
        ({"fault_drop_fraction": 1.1}, ValueError),
        ({"wind_speed_ms": -0.5}, ValueError),
        ({"noise_std": -0.1}, ValueError),
        ({"seed": -1}, ValueError),
    ],
)
def test_generate_synthetic_profile_rejects_invalid_inputs(
    kwargs: dict[str, Any],
    exc_type: type[Exception],
) -> None:
    """Reject out-of-range, bool, string, or malformed configuration arguments."""
    idx = pd.date_range("2025-05-10 00:00", periods=4, freq="1h", tz="UTC")
    with pytest.raises(exc_type):
        generate_synthetic_profile(idx, **kwargs)
    with pytest.raises(ValueError):
        generate_synthetic_profile(idx.tz_localize(None))


def test_sim_module_static_purity_ast(repo_root: Path) -> None:
    """Audit packages/solar_core/sim.py AST for zero DB, network, I/O, or clock imports."""
    sim_path = repo_root / "packages" / "solar_core" / "sim.py"
    tree = ast.parse(sim_path.read_text(encoding="utf-8"), filename=str(sim_path))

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
