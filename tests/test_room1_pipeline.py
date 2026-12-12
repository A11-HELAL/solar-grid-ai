"""Room 1 (data_pipeline) acceptance tests for SG-PRD-R1-002, on synthetic data."""

import ast
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from data_pipeline import clean as cl
from data_pipeline import config as C
from data_pipeline import ingest as ig
from data_pipeline import pipeline
from data_pipeline.ingest import DEFAULT_WEATHER_CSV_PATH, WEATHER_COLUMNS, ingest_open_meteo
from tests import room1_synth as synth

U = lambda s: pd.Timestamp(s, tz="UTC")
CANON = ["ts_utc", "power_kw", "ghi_wm2", "dni_wm2", "dhi_wm2", "temp_ambient_c",
         "wind_speed_ms", "cloud_cover_pct", "quality_flag"]


@pytest.fixture(scope="module")
def raw_files(tmp_path_factory):
    d = tmp_path_factory.mktemp("room1_raw")
    site, n_site = synth.make_site(d / "site.csv")
    return site, synth.make_openmeteo(d / "om_raw.csv"), synth.make_openmeteo_canonical(d / "om.csv"), n_site


@pytest.fixture(scope="module")
def merged(raw_files):
    return ig.ingest(raw_files[0], raw_files[1])


@pytest.fixture(scope="module")
def hourly(merged):
    return cl.clean(merged)


@pytest.fixture(scope="module")
def model(hourly):
    return cl.build_model_table(hourly)


# ------------------------------------------------------------------ REQ-01 --
def test_existing_ingest_open_meteo_interface_is_preserved():
    assert tuple(WEATHER_COLUMNS) == ("ts_utc", "ghi_wm2", "dni_wm2", "dhi_wm2",
                                      "temp_ambient_c", "wind_speed_ms", "cloud_cover_pct")
    assert DEFAULT_WEATHER_CSV_PATH == Path("data/raw/open_meteo_dka_2023_2025.csv")


def test_canonical_weather_file_goes_through_ingest_open_meteo(raw_files):
    canon = ingest_open_meteo(raw_files[2])
    via_loader = ig.load_weather_hourly(raw_files[2])
    assert via_loader.index.equals(pd.DatetimeIndex(canon["ts_utc"], name="ts_utc"))


def test_raw_open_meteo_is_normalized_to_canonical_columns_and_ms(raw_files):
    w = ig.load_weather_hourly(raw_files[1])
    assert list(w.columns) == list(WEATHER_COLUMNS[1:])
    assert str(w.index.tz) == "UTC"
    assert w["wind_speed_ms"].iloc[0] == pytest.approx(10 / 3.6)       # km/h -> m/s


def test_raw_and_canonical_weather_agree(raw_files):
    a, b = ig.load_weather_hourly(raw_files[1]), ig.load_weather_hourly(raw_files[2])
    pd.testing.assert_frame_equal(a, b, check_freq=False)


# ------------------------------------------------------------------ REQ-02 --
def test_plant_constants_come_from_solar_core_not_duplicated():
    from solar_core.config import PlantConfig
    assert C.plant() == PlantConfig()
    src = Path(C.__file__).read_text()
    for literal in ("5.4", "-23.76", "133.87", "0.92", "6.48"):
        assert literal not in src, f"plant constant {literal} duplicated in config.py"


# ------------------------------------------------------------------ REQ-04 --
def test_glued_line_is_repaired(raw_files):
    df = ig.read_site_raw(raw_files[0])
    assert df.attrs["n_repaired_lines"] == 1
    assert len(df) == raw_files[3]
    assert df.index.is_unique and df.index.is_monotonic_increasing


def test_ingest_raw_dka_alias_and_dropped_sensors(raw_files, merged):
    assert len(ig.ingest_raw_dka(raw_files[0])) == raw_files[3]
    assert not any(k in c for c in merged.columns for k in ("Wind_Speed", "Performance_Ratio", "Wind_Direction"))


def test_shift_before_resample_aligns_to_whole_utc_hours(merged):
    assert ((merged.index.minute == 0) & (merged.index.second == 0)).all()
    both = merged[["ghi_wm2", "Global_Horizontal_Radiation_site"]].dropna()
    assert both.corr().iloc[0, 1] > 0.99


def test_wrong_offset_would_be_caught(monkeypatch, raw_files):
    monkeypatch.setattr(C, "SITE_UTC_OFFSET_HOURS", 0.0)
    wrong = ig.ingest(raw_files[0], raw_files[1])
    both = wrong[["ghi_wm2", "Global_Horizontal_Radiation_site"]].dropna()
    assert both.corr().iloc[0, 1] < 0.9


def test_night_hours_survive_the_8_of_12_rule(merged):
    rep = cl.night_coverage(merged)
    assert rep["night_hours"] > 300
    assert rep["night_hours_without_power"] == 0


def test_sparse_night_hour_kept_but_sparse_day_hour_dropped():
    """6 of 12 readings: kept at night (sun < 5 deg), dropped by day (needs 8)."""
    idx = pd.date_range("2023-01-09 00:00", "2023-01-10 23:55", freq="5min")   # local time
    site = pd.DataFrame({"Active_Power": 0.0, "Radiation_Global_Tilted": 0.0}, index=idx)
    keep = pd.Series(True, index=idx)
    for start in ("2023-01-10 03:00", "2023-01-10 13:00"):      # local 02:30-03:30 / 12:30-13:30 windows
        t0 = pd.Timestamp(start) - pd.Timedelta(minutes=30)
        win = site.index[(site.index > t0) & (site.index <= t0 + pd.Timedelta(hours=1))]
        keep[win[6:]] = False
    agg = ig.aggregate_site_hourly(site[keep])
    assert U("2023-01-09 18:00") in agg.index and agg.loc[U("2023-01-09 18:00"), "power_kw"] == 0.0
    assert U("2023-01-10 04:00") not in agg.index


def test_night_standby_noise_is_clamped_to_zero_and_stays_ok(hourly):
    for h in synth.NIGHT_NOISE_HOURS:
        assert hourly.loc[U(h), "power_kw"] == 0.0
        assert hourly.loc[U(h), "quality_flag"] == "ok"
        assert hourly.loc[U(h), "poa_wm2"] == 0.0           # night poa noise -> 0


def test_short_gap_interpolated(hourly):
    h = U(synth.SHORT_GAP_HOUR)
    assert hourly.loc[h, "quality_flag"] == "interpolated"
    lo, hi = hourly.loc[h - pd.Timedelta("1h"), "power_kw"], hourly.loc[h + pd.Timedelta("1h"), "power_kw"]
    assert hourly.loc[h, "power_kw"] == pytest.approx((lo + hi) / 2)


def test_long_gap_missing_and_power_stays_nan(hourly):
    for h in synth.LONG_GAP_HOURS:
        assert hourly.loc[U(h), "quality_flag"] == "missing"
        assert np.isnan(hourly.loc[U(h), "power_kw"])


def test_gap_of_2_filled_gap_of_3_not_and_edges_untouched():
    idx = pd.date_range("2023-01-01", periods=9, freq="1h", tz="UTC")
    out, mask = cl.fill_short_gaps(pd.Series([np.nan, 1, np.nan, np.nan, 4, np.nan, np.nan, np.nan, 8.0], index=idx))
    assert np.isnan(out.iloc[0])
    assert out.iloc[2:4].tolist() == pytest.approx([2, 3])
    assert out.iloc[5:8].isna().all() and not mask.iloc[5:8].any()


def test_no_fillna_zero_anywhere_in_package():
    for path in Path(C.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "fillna":
                assert 0 not in [a.value for a in node.args if isinstance(a, ast.Constant)], path.name


# ------------------------------------------------------------------ REQ-05 --
def test_exactly_the_five_locked_flags_exist(hourly):
    assert C.QUALITY_FLAGS == ("ok", "interpolated", "missing", "fault_suspect", "out_of_range")
    assert set(hourly["quality_flag"].astype(str)) == set(C.QUALITY_FLAGS)


def test_fault_suspect_sun_but_no_power_for_2h(hourly):
    for h in synth.FAULT_HOURS:
        assert hourly.loc[U(h), "quality_flag"] == "fault_suspect"


def test_fault_suspect_needs_two_consecutive_hours():
    idx = pd.date_range("2023-01-02 02:00", periods=6, freq="1h", tz="UTC")   # local midday
    df = pd.DataFrame({"power_kw": [4.0, 0.0, 4.0, 4.0, 0.0, 0.0], "ghi_wm2": 800.0, "dni_wm2": 700.0,
                       "dhi_wm2": 100.0, "temp_ambient_c": 30.0, "wind_speed_ms": 2.0,
                       "cloud_cover_pct": 0.0, "poa_wm2": 850.0}, index=idx.rename("ts_utc"))
    flags = cl.tag_quality(df)["quality_flag"].astype(str).tolist()
    assert flags == ["ok", "ok", "ok", "ok", "fault_suspect", "fault_suspect"]   # lone zero hour stays ok


def test_fault_suspect_flatline_with_changing_sun(hourly):
    flagged = [hourly.loc[U(h), "quality_flag"] for h in synth.FLAT_HOURS]
    assert flagged.count("fault_suspect") >= 3


def test_out_of_range_power_above_120_percent_capacity(hourly):
    assert hourly.loc[U(synth.RANGE_HOUR), "quality_flag"] == "out_of_range"
    assert hourly.loc[U(synth.RANGE_HOUR), "power_kw"] > 1.2 * C.plant().capacity_kwp


def test_out_of_range_daytime_negative_power_and_bad_poa():
    idx = pd.date_range("2023-01-02 02:00", periods=3, freq="1h", tz="UTC")
    df = pd.DataFrame({"power_kw": [-0.5, 3.0, 3.0], "ghi_wm2": 800.0, "dni_wm2": 700.0, "dhi_wm2": 100.0,
                       "temp_ambient_c": 30.0, "wind_speed_ms": 2.0, "cloud_cover_pct": 0.0,
                       "poa_wm2": [850.0, 850.0, 1600.0]}, index=idx.rename("ts_utc"))
    assert cl.tag_quality(df)["quality_flag"].astype(str).tolist() == ["out_of_range"] * 1 + ["ok", "out_of_range"]


# ------------------------------------------------- REQ-03 / D3 / D4 schema ---
def test_hourly_clean_is_regular_utc_with_day_and_night(hourly):
    cl.validate_hourly(hourly)
    assert hourly["ghi_wm2"].eq(0).any() and hourly["ghi_wm2"].gt(0).any()


def test_hourly_clean_schema(hourly):
    assert set(CANON[1:]) <= set(hourly.columns)
    assert {"poa_wm2", "temp_module_c"} <= set(hourly.columns)       # kept for soiling.py
    assert hourly["power_kw"].dtype == "float64"


def test_validate_rejects_duplicates_irregular_and_nonzero_missing(merged, hourly):
    with pytest.raises(AssertionError):
        cl.validate_hourly(pd.concat([merged.iloc[:3], merged.iloc[:1]]))
    with pytest.raises(AssertionError):
        cl.validate_hourly(merged.drop(merged.index[5]))
    bad = hourly.copy()
    bad.loc[U(synth.LONG_GAP_HOURS[0]), "power_kw"] = 0.0
    with pytest.raises(AssertionError):
        cl.validate_hourly(bad)


# ----------------------------------------------------------------- REQ-06 ---
FORBIDDEN = ["poa_wm2", "Global_Horizontal_Radiation_site", "Weather_Temperature_Celsius_site",
             "Performance_Ratio_site", "energy_kwh_site", "temp_diff", "temp_module_c"]


def test_model_table_only_ok_and_interpolated_no_nan_no_site_columns(model):
    assert set(model["quality_flag"]) <= {"ok", "interpolated"}
    assert not model.isna().any().any()
    assert not set(FORBIDDEN) & set(model.columns)
    assert set(model.columns) == {"power_kw", *C.WEATHER_FEATURES, "quality_flag", "split"}


def test_model_table_excludes_missing_fault_and_out_of_range_hours(model):
    for h in [*synth.LONG_GAP_HOURS, *synth.FAULT_HOURS, synth.RANGE_HOUR]:
        assert U(h) not in model.index


def test_split_strictly_chronological_70_15_15(model):
    s = model["split"]
    t = {k: model.index[s == k] for k in ("train", "val", "test")}
    assert t["train"].max() < t["val"].min() and t["val"].max() < t["test"].min()
    share = s.value_counts(normalize=True)
    for k, want in (("train", 0.70), ("val", 0.15), ("test", 0.15)):
        assert share[k] == pytest.approx(want, abs=0.04)


# -------------------------------------------------------- D7 Room 2 check ---
def test_model_table_feeds_solar_core_build_features_and_make_target(model):
    from solar_core import PlantConfig, build_features, make_target
    feats = build_features(model, PlantConfig())
    assert np.isfinite(feats.to_numpy()).all()
    target = make_target(model["power_kw"], feats["clear_sky_kw"])
    assert np.isfinite(target.to_numpy()).all() and len(target) > 0


# ----------------------------------------------------- outputs / end-to-end --
def test_pipeline_writes_csv_with_iso_z_timestamps(raw_files, tmp_path):
    res = pipeline.run(raw_files[0], raw_files[1], tmp_path)
    assert not list(tmp_path.glob("*.xls*"))
    for p in res["paths"].values():
        assert p.suffix == ".csv"
        first = p.read_text().splitlines()[1].split(",")[0]
        assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:00:00Z", first), first
    back = ig.read_hourly_csv(res["paths"]["hourly_clean"])
    cl.validate_hourly(back)
    assert list(pd.read_csv(res["paths"]["hourly_clean"]).columns)[:1] == ["ts_utc"]
    m = pd.read_csv(res["paths"]["model_table"])
    assert not m.isna().any().any() and set(m["quality_flag"]) <= {"ok", "interpolated"}
