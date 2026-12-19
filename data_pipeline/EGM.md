# Room 1: Data Pipeline (`data_pipeline/`) - Architectural Manual

---

## 1. Room Scope & Purpose

`data_pipeline` owns offline batch ingestion, cleaning, timezone normalization, hourly resampling, quality flag tagging, and dataset staging for Solar-Grid AI.

### Locked Architectural Invariants
- **Fractional Timezone Resampling & Midpoint Alignment (Engineering Decision #4)**: Raw telemetry from Alice Springs is stamped in `Australia/Darwin` (`UTC+09:30`). The pipeline MUST subtract 9 hours and 30 minutes (`-9.5h`) FIRST to convert to true UTC, and THEN apply `.resample('1h', closed='right', label='right')`. Resampling before timezone shifting produces erroneous solar peak hours. Both DKA hourly means and Open-Meteo hourly irradiance represent the preceding interval `(t - 1h, t]` stamped at `t`, pairing directly with `solar_core.features.HOURLY_LABEL_TO_CENTER` (`30 min` solar midpoint offset).
- **Strict Ban on `fillna(0)` (Constitution Principle IV)**: Imputing missing daytime telemetry with zero is strictly forbidden; it artificially depresses capacity factors and biases ML loss functions.
- **The 5 Canonical Quality Flags**:
  1. `ok`: Clean, physically verified measurement.
  2. `interpolated`: Missing data spanning $\le 2$ consecutive hours, linearly interpolated.
  3. `missing`: Gap $> 2$ hours. Left as NaN with flag `missing`; NEVER interpolated.
  4. `fault_suspect`: Daytime high irradiance ($G_{\text{poa}} \ge 300\text{ W/m}^2$ for $\ge 2\text{h}$) with frozen or near-zero power ($< 0.05\text{ kW}$). Excluded from training sets; preserved for anomaly detection benchmarks.
  5. `out_of_range`: Measurements violating physical bounds (e.g., negative daytime power, $> 1.2 \times \text{capacity\_kwp}$, or out-of-range irradiance/temperature). Normal nighttime zero-power observations retain `'ok'`; `'night'` is never a valid quality flag.
- **Raw DKASC Invariants**:
  - Target CSV SHA-256: `eaa2a6515f77bb226315816639528d75e68a6ba9a4f6fdded1943d99736523e0`.
  - Corrupted Record: Skip corrupted line 1,767,915 (contains 23 fields instead of 14).
  - Sensor Handling: Drop 100% NaN `Wind_Speed` column and corrupted raw `Performance_Ratio`. Impute `wind_speed_ms` from Open-Meteo `wind_speed_10m`.

---

## 2. Module Roster & Current Implementation Status

### `ingest.py` (Current Status: PARTIALLY IMPLEMENTED - 26 Passing Tests)
- **`ingest_open_meteo(csv_path)`** *(IMPLEMENTED)*:
  - Loads hourly weather dataset (`data/raw/open_meteo_dka_2023_2025.csv`).
  - Rejects empty CSVs (0 bytes or 0 data rows) and validates exact column order: `ts_utc`, `ghi_wm2`, `dni_wm2`, `dhi_wm2`, `temp_ambient_c`, `wind_speed_ms`, `cloud_cover_pct`.
  - Rejects timezone-naive or duplicate `ts_utc` timestamps, normalizes distinct aware offsets to UTC, and sorts chronologically.
  - Rejects `bool`, non-numeric, `NaN`, and `Inf`/`-Inf` values, and enforces physical bounds (`ghi_wm2 >= 0`, `dni_wm2 >= 0`, `dhi_wm2 >= 0`, `wind_speed_ms >= 0`, `0 <= cloud_cover_pct <= 100`).
  - Verified by 26 unit tests in `tests/test_weather_ingest.py`.
- **`ingest_raw_dka(csv_path)` / `read_site_raw(csv_path)`** *(IMPLEMENTED - Sprint 1)*:
  - Reads the raw DKASC 5-minute CSV, repairs glued records (line 1,767,915) by splitting on the timestamp.
- **`aggregate_site_hourly(site_df)`** *(IMPLEMENTED)*: subtracts 9.5 h FIRST, then `resample('1h', closed='right', label='right')`; canonical `power_kw`, `poa_wm2`; drops `Wind_Speed`, `Performance_Ratio`. Minimum readings per hour: `MIN_POINTS = 8` of 12 by day, **`MIN_POINTS_NIGHT = 4`** at night (sun < 5 deg) - the strict rule dropped ~8 % of valid night hours.
- **`load_weather_hourly(csv_path)` / `normalize_open_meteo_raw(csv_path)`** *(IMPLEMENTED)*: canonical file -> `ingest_open_meteo`; raw Open-Meteo download -> canonical `WEATHER_COLUMNS` (timestamps naive / `Z` / `+00:00` accepted via `utc=True`; empty file, NaN and bounds checked BEFORE the km/h -> m/s conversion).
- **`merge_hourly(site_hourly, weather)` / `ingest(site_csv, weather_csv)`** *(IMPLEMENTED)*: left join on a complete hourly UTC index (NaN holes kept); raises `ValueError` when the two date ranges do not overlap.

### `config.py` (IMPLEMENTED)
- Single place for gap limit (`MAX_INTERP_GAP_H = 2`), minimum readings (`MIN_POINTS`, `MIN_POINTS_NIGHT`), the 5 locked `QUALITY_FLAGS`, explicit downstream flag policies (`TRAINABLE_FLAGS = ("ok", "interpolated")`, `SOILING_FLAGS = ("ok",)` excluding `interpolated`/`missing`/`out_of_range`/`fault_suspect` per IEC 61724-1, and `FAULT_EVIDENCE_FLAGS = ("fault_suspect",)` retained as fault-event evidence), fault / range thresholds, `NIGHT_ELEVATION_DEG`, `NIGHT_POA_NOISE_WM2`, split fractions. Plant ratings are NOT here: `config.plant()` returns `solar_core.config.PlantConfig`.

### `clean.py` (Current Status: IMPLEMENTED - 52 Passing Tests in `tests/test_room1_pipeline.py`)
- **`clean(merged)`** / **`clean_and_resample_hourly(raw_df, weather_df)`**: night standby clamp (-0.004 kW -> 0.0, stays `ok`), the 5 canonical flags (priority `missing > out_of_range > fault_suspect > interpolated > ok`), Faiman `temp_module_c` (finite, non-`out_of_range` rows only).
- **Gap rule:** gaps <= 2 h are interpolated, > 2 h stay NaN. Hours flagged `out_of_range` / `fault_suspect` (and impossible weather values) are never used as interpolation anchors and never overwritten. `power_kw` is NaN on every `missing` hour (also for weather-only outages).
- **`out_of_range`:** daytime power < 0 or > 1.2 x capacity, POA outside 0..1500 or non-finite, non-finite or impossible weather (`ghi/dni/dhi/wind >= 0`, `cloud_cover 0..100`, air temp -15..60 C).
- **`fault_suspect` (a):** power < 0.05 kW with POA (or GHI) >= 300 W/m2 for >= 2 consecutive daytime hours.
- **`fault_suspect` (b) flatline:** a run of consecutive daytime hours with IDENTICAL non-zero power, lasting >= `FLATLINE_MIN_HOURS` (3) while irradiance varies by >= `FLATLINE_IRR_SPREAD` (50 W/m2) inside that run only; the whole run is flagged.
- **`build_model_table(hourly_clean)`**: only `ok`/`interpolated`, zero NaN, no on-site sensors, chronological 70/15/15 `split`. Errors are `ValueError`, never `assert`.
- **`pipeline.run(site_csv, weather_csv, out_dir)`**: writes `merged_hourly_utc.csv`, `hourly_clean.csv`, `model_table.csv` (`ts_utc` as ISO-8601 `Z`) to `data/processed/` (gitignored).
