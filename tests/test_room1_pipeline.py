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


def test_quality_flag_policies_for_training_soiling_and_fault_evidence():
    assert C.TRAINABLE_FLAGS == ("ok", "interpolated")
    assert C.SOILING_FLAGS == ("ok",)
    assert C.FAULT_EVIDENCE_FLAGS == ("fault_suspect",)
    assert set(C.SOILING_FLAGS) <= set(C.QUALITY_FLAGS)
    assert set(C.FAULT_EVIDENCE_FLAGS) <= set(C.QUALITY_FLAGS)
    assert not (set(C.FAULT_EVIDENCE_FLAGS) & set(C.TRAINABLE_FLAGS))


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
    assert flagged == ["fault_suspect"] * 4          # the WHOLE 4 h run, not just part of it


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
    with pytest.raises(ValueError):
        cl.validate_hourly(pd.concat([merged.iloc[:3], merged.iloc[:1]]))
    with pytest.raises(ValueError):
        cl.validate_hourly(merged.drop(merged.index[5]))
    bad = hourly.copy()
    bad.loc[U(synth.LONG_GAP_HOURS[0]), "power_kw"] = 0.0
    with pytest.raises(ValueError):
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
    target = make_target(model["power_kw"], feats["clear_sky_pu"] * PlantConfig().capacity_kwp)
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


# ======================================================= PR #9 review fixes ===
def _frame(power, ghi=800.0, poa=None, **over):
    """Small daytime hourly frame (UTC 00:00 = local 09:30, so every row is daytime)."""
    n = len(power)
    idx = pd.date_range("2023-01-02 00:00", periods=n, freq="1h", tz="UTC", name="ts_utc")
    df = pd.DataFrame({"power_kw": power, "ghi_wm2": ghi, "dni_wm2": 700.0, "dhi_wm2": 100.0,
                       "temp_ambient_c": 30.0, "wind_speed_ms": 2.0, "cloud_cover_pct": 10.0}, index=idx)
    df["poa_wm2"] = df["ghi_wm2"] if poa is None else poa
    for key, value in over.items():
        df[key] = value
    return df


def _flags(df):
    return cl.tag_quality(df)["quality_flag"].astype(str).tolist()


def test_p0_1_weather_only_outage_over_2h_does_not_crash_and_nulls_power():
    ghi = [800.0] * 10
    ghi[3:7] = [np.nan] * 4
    out = cl.clean(_frame([3.0] * 10, ghi=ghi, poa=800.0))     # must not raise
    assert out["quality_flag"].astype(str).tolist()[3:7] == ["missing"] * 4
    assert out["power_kw"].iloc[3:7].isna().all()             # missing => NaN power
    assert out["power_kw"].iloc[[0, 1, 2, 7, 8, 9]].notna().all()


def test_p0_2_interpolation_never_uses_or_hides_an_out_of_range_neighbour():
    df = _frame([3.0, 3.0, np.nan, 10.0, 3.0, 3.0])
    out = cl.clean(df)
    assert out["quality_flag"].astype(str).tolist() == [
        "ok", "ok", "interpolated", "out_of_range", "ok", "ok"]
    assert out["power_kw"].iloc[2] == pytest.approx(3.0)       # NOT the 6.5 kW of (3 + 10) / 2
    model = cl.build_model_table(out)
    assert (model["power_kw"] <= 1.2 * C.plant().capacity_kwp).all()
    assert out.index[3] not in model.index


def test_p0_2_gap_next_to_a_trailing_spike_stays_missing():
    out = cl.clean(_frame([3.0, np.nan, 10.0]))
    assert out["quality_flag"].astype(str).tolist() == ["ok", "missing", "out_of_range"]
    assert len(cl.build_model_table(out)) == 1


def test_p0_2_gap_next_to_a_fault_run_is_not_interpolated_from_it():
    power = [3.0, np.nan, 0.0, 0.0, 3.0, 3.0]                   # 2 h sun-but-dead run after a gap
    out = cl.clean(_frame(power))
    flags = out["quality_flag"].astype(str).tolist()
    assert flags[2:4] == ["fault_suspect", "fault_suspect"]
    assert out["power_kw"].iloc[1] != pytest.approx(1.5)        # never (3 + 0) / 2


def test_p0_3_flatline_pre_run_hour_does_not_cause_false_positive():
    # constant irradiance inside the run; only the hour BEFORE it differs
    flags = _flags(_frame([4.0, 3.0, 3.0, 3.0, 4.2], ghi=[100.0, 700.0, 700.0, 700.0, 100.0]))
    assert "fault_suspect" not in flags


def test_p0_3_flatline_run_with_late_irradiance_change_is_flagged_completely():
    flags = _flags(_frame([4.0, 3.0, 3.0, 3.0, 3.0, 4.1], ghi=[800.0, 800.0, 800.0, 800.0, 300.0, 800.0]))
    assert flags == ["ok"] + ["fault_suspect"] * 4 + ["ok"]


def test_p0_4_infinite_poa_does_not_crash_and_is_out_of_range():
    out = cl.clean(_frame([3.0] * 4, poa=[800.0, np.inf, 800.0, -np.inf]))
    assert out["quality_flag"].astype(str).tolist() == ["ok", "out_of_range", "ok", "out_of_range"]
    assert out["temp_module_c"].iloc[[1, 3]].isna().all()


@pytest.mark.parametrize("col, bad", [("ghi_wm2", -5.0), ("dni_wm2", np.inf), ("dhi_wm2", -1.0),
                                      ("wind_speed_ms", -1.0), ("cloud_cover_pct", 120.0),
                                      ("temp_ambient_c", 90.0)])
def test_p0_4_impossible_weather_is_out_of_range_and_never_reaches_model_table(col, bad):
    from solar_core import PlantConfig, build_features
    df = _frame([3.0] * 8)
    df.iloc[3, df.columns.get_loc(col)] = bad
    out = cl.clean(df)
    assert out["quality_flag"].astype(str).iloc[3] == "out_of_range"
    model = cl.build_model_table(out)
    assert out.index[3] not in model.index
    assert np.isfinite(build_features(model, PlantConfig()).to_numpy()).all()


def test_p0_5_unquoted_glued_line_ending_in_a_digit_is_split(tmp_path):
    head = ",".join(synth.SITE_COLS)
    rec = lambda ts, v: f"{ts}," + ",".join([str(v)] * 13)
    truncated = "2023-01-01 09:40:00," + ",".join(["1"] * 9)            # 10 of 14 fields, ends in a digit
    glued = truncated + rec("2023-01-01 09:45:00", 7)                    # ...,1" + "2023-01-01 ..."
    path = tmp_path / "plain.csv"
    path.write_text("\n".join([head, rec("2023-01-01 09:35:00", 5), glued, rec("2023-01-01 09:50:00", 8)]) + "\n")
    df = ig.read_site_raw(path)
    assert df.attrs["n_repaired_lines"] == 1
    assert len(df) == 4                                                   # no record lost
    assert df.loc["2023-01-01 09:45:00", "Active_Power"] == 7             # columns not shifted
    assert np.isnan(df.loc["2023-01-01 09:40:00", "Radiation_Global_Tilted"])


def _raw_weather(path, time_values, wind="10.0"):
    header = ("time,shortwave_radiation (W/m²),direct_normal_irradiance (W/m²),diffuse_radiation (W/m²),"
              "cloud_cover (%),temperature_2m (°C),wind_speed_10m (km/h)")
    rows = [f"{t},500,400,100,20,25,{wind}" for t in time_values]
    path.write_text("\n".join([header, *rows]) + "\n")
    return path


@pytest.mark.parametrize("stamp", ["2023-01-01T00:00", "2023-01-01T00:00Z", "2023-01-01T00:00:00+00:00"])
def test_p1_6_raw_weather_accepts_naive_z_and_offset_timestamps(tmp_path, stamp):
    out = ig.normalize_open_meteo_raw(_raw_weather(tmp_path / "w.csv", [stamp]))
    assert out["ts_utc"].iloc[0] == U("2023-01-01 00:00")
    assert out["wind_speed_ms"].iloc[0] == pytest.approx(10 / 3.6)


def test_p1_6_raw_weather_rejects_empty_file_and_negative_wind(tmp_path):
    with pytest.raises(ValueError, match="no data rows"):
        ig.normalize_open_meteo_raw(_raw_weather(tmp_path / "e.csv", []))
    with pytest.raises(ValueError, match="wind_speed_ms"):
        ig.normalize_open_meteo_raw(_raw_weather(tmp_path / "n.csv", ["2023-01-01T00:00"], wind="-3.0"))


def test_p1_6_merge_of_non_overlapping_ranges_raises():
    site = pd.DataFrame({"power_kw": [1.0]}, index=pd.DatetimeIndex([U("2023-01-01 05:00")], name="ts_utc"))
    weather = pd.DataFrame({c: [1.0] for c in C.WEATHER_FEATURES},
                           index=pd.DatetimeIndex([U("2024-01-01 05:00")], name="ts_utc"))
    with pytest.raises(ValueError, match="do not overlap"):
        ig.merge_hourly(site, weather)


def test_p1_7_no_assert_statements_and_no_duplicate_run_helper_in_package():
    for path in Path(C.__file__).parent.glob("*.py"):
        tree = ast.parse(path.read_text())
        assert not [n for n in ast.walk(tree) if isinstance(n, ast.Assert)], f"assert in {path.name}"
    assert not hasattr(cl, "_consecutive_runs")
    assert C.NIGHT_POA_NOISE_WM2 == 5.0
    assert "NIGHT_POA_NOISE_WM2" in (Path(C.__file__).parent / "clean.py").read_text()   # own constant


def test_p1_7_split_and_model_table_raise_value_error_not_assert():
    with pytest.raises(ValueError):
        cl.chronological_split(pd.DatetimeIndex([U("2023-01-01")]), (0.5, 0.2, 0.2))
