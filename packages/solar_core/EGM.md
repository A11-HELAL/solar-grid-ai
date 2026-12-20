# Room 2: Pure Solar Core (`packages/solar_core/`) - Architectural Manual

---

## 1. Room Scope & Purpose

`solar_core` is the mathematical domain engine of Solar-Grid AI. It encapsulates all solar geometries, physical clear-sky models, thermal deratings, feature transformations, physical guardrails, and soiling estimation logic.

### Pure Functional Invariants (Constitution Principle II)
- **100% Pure Deterministic Math**: Strictly zero database drivers, zero network/HTTP requests, zero web framework imports (`fastapi`, etc.).
- **Zero System Clock Queries**: `datetime.now()`, `datetime.utcnow()`, and `time.time()` are strictly forbidden. All timestamps and time indices must be passed explicitly as `pd.DatetimeIndex` or `datetime` arguments.
- **Zero Pickle Serialization**: No `.pkl` dumping or loading.
- **Linear Internal Dependency Chain**:
  $$\text{config.py} \longrightarrow \text{physics.py} \longrightarrow \begin{cases} \text{features.py} \\ \text{validator.py} \end{cases} \longrightarrow \text{soiling.py} \longrightarrow \text{sim.py}$$

---

## 2. Module Roster & Architectural Contracts

### `config.py` (Current Status: IMPLEMENTED - 108 Passing Tests)
- **`PlantConfig`**: Frozen immutable self-validating dataclass (`frozen=True`, `slots=True`) with `__post_init__` enforcing DKASC Site 14 (`dka_01`) constants and physical/type bounds on direct construction:
  - `plant_id`: `"dka_01"`
  - `lat`: `-23.7618`, `lon`: `133.8748`, `elevation_m`: `545.0`, `tz`: `"Australia/Darwin"`
  - `capacity_kwp`: `5.4` kWp DC, `inverter_ac_cap_kw`: `5.0` kW AC
  - `tilt_deg`: `20.0°`, `azimuth_deg`: `0.0°` (True North)
  - `gamma_per_c`: `-0.004 / °C`, `ref_temp_c`: `25.0 °C`
  - `calibration_factor`: `0.92`, `night_threshold_kw`: `0.1 kW`
- **`load_plant_config(path)`**: Pure AST-isolated parser requiring all 13 mandatory keys explicitly, delegating bound/type checks via `PlantConfig.__post_init__` (rejecting `bool`/non-numeric/`NaN`/`Inf` values on every numeric field, blank/non-str `plant_id`/`tz`, invalid `tz` via `zoneinfo.ZoneInfo`), and enforcing physical bounds:
  - `capacity_kwp > inverter_ac_cap_kw > 0.0`
  - `0.0 <= tilt_deg <= 90.0`, `0.0 <= azimuth_deg < 360.0`
  - `gamma_per_c < 0.0`, `0.0 < calibration_factor <= 1.5`, `night_threshold_kw > 0.0`
  - Raises `FileNotFoundError` or descriptive `ValueError`.

### `__init__.py` (Current Status: IMPLEMENTED)
- **`__all__`**: Exports `CORE_VERSION` (`"1.1.0"`), `__version__`, `PlantConfig`, `load_plant_config`, `calculate_solar_position`, `calculate_clear_sky_poa`, `calculate_faiman_cell_temperature`, `calculate_clear_sky_power`, `is_night`, `FEATURE_COLUMNS`, `MONOTONE_CONSTRAINTS`, `HOURLY_LABEL_TO_CENTER`, `build_features`, `make_target`, `extract_features`, `RULE_NONE`, `RULE_H1_NAN_OR_INF`, `RULE_H2_NIGHT_ZERO`, `RULE_H3_NEGATIVE_CLIP`, `RULE_H4_CLEAR_SKY_CAP`, `RULE_H5_CAPACITY_CAP`, `RULE_S1_LOW_CLEAR_DAY_WARN`, `NIGHT_NOISE_THRESHOLD_KW`, `CLEAR_SKY_ENHANCEMENT_FACTOR`, `S1_MIN_CLEAR_SKY_PU`, `S1_MAX_CLOUD_COVER_PCT`, `S1_MIN_RATIO_OF_CLEAR_SKY`, `DRIFT_WARNING_RATE`, `DRIFT_CRITICAL_RATE`, `GuardrailResult`, `apply_guardrails`, `validate_forecast_series`, `summarize_guardrail_health`, `STATUS_OK`, `STATUS_WATCH`, `STATUS_CLEAN`, `EVENT_RECOVERY`, `EVENT_FAULT_SUSPECT`, `DEFAULT_CLIP_MARGIN`, `DEFAULT_MIN_POA_WM2`, `MIN_VALID_HOURS_PER_DAY`, `SMOOTH_WINDOW_DAYS`, `BASELINE_WINDOW_DAYS`, `REF_FLOOR_MARGIN`, `WATCH_THRESHOLD_PCT`, `CLEAN_THRESHOLD_PCT`, `RECOVERY_REL_STEP`, `RECOVERY_CONFIRM_RETENTION`, `RECOVERY_LOOKBACK_DAYS`, `FAULT_DROP_REL_THRESHOLD`, `STC_IRRADIANCE_WM2`, `DIAGNOSTIC_BASELINE_RATIO_MIN`, `compute_daily_pr_tc`, `evaluate_soiling_state`, `analyze_plant_soiling`, `SOILING_RATE_CLEAN`, `SOILING_RATE_ALICE_SPRINGS`, `SOILING_RATE_MODERATE`, `SOILING_RATE_HEAVY`, and `generate_synthetic_profile`.

### `physics.py` (Current Status: IMPLEMENTED - 64 Passing Tests)
- **`calculate_solar_position(times, config) -> pd.DataFrame`**: Pure UTC-normalized solar position (`apparent_zenith`, `zenith`, `apparent_elevation`, `elevation`, `azimuth`) via `pvlib.solarposition.get_solarposition`. Rejects non-`DatetimeIndex`, empty, `NaT`, or timezone-naive `times` with `ValueError`.
- **`calculate_clear_sky_poa(times, config) -> pd.Series`**: Clear-sky Ineichen irradiance (`pvlib.location.Location.get_clearsky`) transposed via `pvlib.irradiance.get_total_irradiance` (`tilt_deg=20.0`, `azimuth_deg=0.0` North), clamping `apparent_zenith >= 90.0` and negative values strictly to `0.0` (`name="poa_clear_sky"`).
- **`calculate_faiman_cell_temperature(poa_wm2, temp_air_c, wind_speed_ms=None, u0=25.0, u1=6.84) -> pd.Series`**: Computes cell temperature (`name="temp_cell_c"`) via `pvlib.temperature.faiman`. Defaults `wind_speed_ms=None` deterministically to `0.0 m/s` aligned to `poa_wm2.index`; rejects `NaN`/`Inf`, booleans, negative `poa_wm2`/`wind_speed_ms`, non-positive `u0`/`u1`, and index mismatches with `ValueError`.
- **`calculate_clear_sky_power(times, config, cell_temp_c=None) -> pd.Series`**: Calibrated clear-sky AC power (`name="clear_sky_power_kw"`):
  $$P_{\text{clear\_sky}} = \min\left(\text{inverter\_ac\_cap\_kw}, \max\left(0.0, \frac{G_{\text{poa}}}{1000.0} \times \text{capacity\_kwp} \times \text{calibration\_factor} \times \left[1 + \gamma (T_{\text{cell}} - T_{\text{ref}})\right]\right)\right)$$
  Enforces Engineering Decision #1 and MR4 by clamping sub-horizon (`poa <= 0.0`) AND sub-threshold twilight (`power < config.night_threshold_kw`, i.e., `< 0.1 kW`) strictly to `0.0 kW`.
- **`is_night(clear_sky_power_kw, threshold_kw=0.1, apparent_zenith_deg=None) -> pd.Series`**: Boolean mask (`name="is_night"`) evaluating `(clear_sky_power_kw < threshold_kw) | (apparent_zenith_deg >= 90.0)` when `apparent_zenith_deg` is provided, or `(clear_sky_power_kw < threshold_kw)` otherwise.
- **Backward-Compatibility Wrappers**: Retains thin wrappers `compute_solar_position(timestamps_utc, lat, lon, elevation_m)` and `compute_clear_sky_power(solar_position, capacity_kwp, tilt_deg, azimuth_deg, gamma_per_c, calibration_factor)` enforcing physical bounds and delegating to `calculate_*`.

### `features.py` (Current Status: IMPLEMENTED - 55 Passing Tests)
- **`FEATURE_COLUMNS`** (locked 16-column order per `docs/SG_Master_Spec.md` Section 5.أ):
  `("ghi_wm2", "dni_wm2", "dhi_wm2", "poa_clear_wm2", "clear_sky_pu", "kc", "cloud_cover", "temp_air_c", "temp_module_c", "wind_ms", "solar_elevation", "solar_azimuth", "hour_sin", "hour_cos", "doy_sin", "doy_cos")`
  (Scale-invariant `clear_sky_pu = clear_sky_kw / capacity_kwp` with `0.0` at night for MR6 multi-plant scaling; zero day-ahead lag or measured sensor leakage; `temp_module_c` is derived via Faiman on transposed forecast irradiance).
- **`MONOTONE_CONSTRAINTS`**: `(1, 1, 0, 0, 0, 1, -1, -1, -1, 0, 0, 0, 0, 0, 0, 0)` aligned 1-to-1 with `FEATURE_COLUMNS`.
- **`HOURLY_LABEL_TO_CENTER`**: `pd.Timedelta(minutes=30)` midpoint shift aligning right-labeled preceding-hour `(t - 1h, t]` aggregations to interval centers `t - 30min`.
- **`build_features(weather_df, config, *, geometry_offset=HOURLY_LABEL_TO_CENTER) -> pd.DataFrame`**: Pure builder supporting `ts_utc` columns (including mixed-offset ISO strings) and tz-aware `DatetimeIndex`, Open-Meteo and short weather aliases (`cloud_cover_pct`/`cloud_cover`, `temp_ambient_c`/`temp_air_c`, `wind_speed_ms`/`wind_ms`/`wind_speed_10m`), strict numeric/bounds validation (rejecting `bool`, `timedelta64`, `datetime64`, `NaN`/`Inf`, non-`pd.Timedelta` / `NaT` `geometry_offset`, and non-positive/non-finite `config.capacity_kwp`), midpoint (`times_utc - geometry_offset`) evaluation for solar geometry, clear-sky POA/power, `is_night`, and `kc` (clipped to `[0.0, 1.2]`) while keeping output timestamps and UTC cyclical encodings anchored to `times_utc` (`geometry_offset=pd.Timedelta(0)` preserves instantaneous parity), and `clear_sky_pu`.
- **`make_target(actual_power_kw, clear_sky_kw, *, night_threshold_kw=0.1, apparent_zenith_deg=None, soiling_loss_pct=None) -> pd.DataFrame`**: Filters daytime hours (`~is_night`), optionally normalizes out historical `soiling_loss_pct` in `[0.0, 100.0)` via `cleanliness = 1.0 - soiling_loss_pct / 100.0` (so `forecast_job` applies soiling once without double-counting), computes `target_ratio = clip(actual_power_kw / (clear_sky_kw * cleanliness), 0.0, 1.25)` and `sample_weight = clear_sky_kw ** 2` (exact power-space MSE equivalence: $\Delta P^2 = \text{clear\_sky\_kw}^2 (r - \hat{r})^2$), and returns an empty `float64` DataFrame on all-night inputs.
- **`extract_features(telemetry_df, config=None, *, geometry_offset=HOURLY_LABEL_TO_CENTER) -> pd.DataFrame`**: Backward-compatible wrapper calling `build_features` (defaulting to `PlantConfig()`).

### `validator.py` (Current Status: IMPLEMENTED - 99 Passing Tests)
- **Exported Constants**: `RULE_NONE = "NONE"`, `RULE_H1_NAN_OR_INF = "H1_NAN_OR_INF"`, `RULE_H2_NIGHT_ZERO = "H2_NIGHT_ZERO"`, `RULE_H3_NEGATIVE_CLIP = "H3_NEGATIVE_CLIP"`, `RULE_H4_CLEAR_SKY_CAP = "H4_CLEAR_SKY_CAP"`, `RULE_H5_CAPACITY_CAP = "H5_CAPACITY_CAP"`, `RULE_S1_LOW_CLEAR_DAY_WARN = "S1_LOW_CLEAR_DAY_WARN"`, `NIGHT_NOISE_THRESHOLD_KW = 0.01`, `CLEAR_SKY_ENHANCEMENT_FACTOR = 1.25`, `S1_MIN_CLEAR_SKY_PU = 0.35`, `S1_MAX_CLOUD_COVER_PCT = 20.0`, `S1_MIN_RATIO_OF_CLEAR_SKY = 0.15`, `DRIFT_WARNING_RATE = 0.05`, `DRIFT_CRITICAL_RATE = 0.15`.
- **`GuardrailResult(NamedTuple)`**: `(final_kw: float, guardrail_activated: bool, rule_hit: str, fallback_used: bool)`.
- **`apply_guardrails(raw_model_kw, clear_sky_kw, is_night, inverter_max_kw, capacity_kwp, *, cloud_cover=None, fallback_kw=0.0) -> GuardrailResult`**: Enforces hard physical filters in strict priority order:
  - **H1 (`H1_NAN_OR_INF`)**: Non-finite `raw_model_kw` (`NaN`/`+Inf`/`-Inf`) $\to$ `fallback_used=True`, `guardrail_activated=True`, `final_kw = 0.0` at night or `min(fallback_kw, inverter_max_kw, capacity_kwp, 1.25 * clear_sky_kw)` (clamped `>= 0.0`) in daytime; returns immediately.
  - **H2 (`H2_NIGHT_ZERO`)**: `is_night == True` $\to$ `final_kw = 0.0`; sets `guardrail_activated=True` and `rule_hit="H2_NIGHT_ZERO"` if `|raw_model_kw| > 0.01 kW`, else `guardrail_activated=False`, `rule_hit="NONE"`.
  - **H3 (`H3_NEGATIVE_CLIP`)**: Daytime `raw_model_kw < 0.0` $\to$ `final_kw = 0.0`, `guardrail_activated=True`, `rule_hit="H3_NEGATIVE_CLIP"`.
  - **H4 (`H4_CLEAR_SKY_CAP`) & H5 (`H5_CAPACITY_CAP`)**: Applies `1.25 * clear_sky_kw` ceiling (`H4`) then `min(inverter_max_kw, capacity_kwp)` hardware ceiling (`H5`, governing on overlap).
  - **Soft Suspicion Alert S1 (`S1_LOW_CLEAR_DAY_WARN`)**: Only when `not guardrail_activated` and `cloud_cover is not None`: if `clear_sky_kw / capacity_kwp >= 0.35`, `cloud_cover < 20.0`, and `final_kw < 0.15 * clear_sky_kw` $\to$ tags `rule_hit="S1_LOW_CLEAR_DAY_WARN"` without mutating `final_kw` or `guardrail_activated`.
  - Rejects booleans-as-floats, non-bool `is_night`, negative/non-finite `clear_sky_kw` or `fallback_kw`, non-positive/non-finite ceilings, and `cloud_cover` outside `[0.0, 100.0]` with `ValueError`.
- **`validate_forecast_series(raw_model_kw, clear_sky_kw, is_night, config, *, cloud_cover=None, fallback_kw=0.0) -> pd.DataFrame`**: Vectorized batch validation preserving `raw_model_kw.index` and returning `["final_kw", "guardrail_activated", "rule_hit", "fallback_used"]`. Raises `TypeError` for non-`PlantConfig` or `ValueError` for invalid/misaligned series.
- **`summarize_guardrail_health(validation_df, is_night) -> dict[str, Any]`**: Evaluates daytime rows (`~is_night`) returning `daytime_hours`, `activated_hours`, `activation_rate` (`0.0` when `daytime_hours == 0`), `per_rule_counts` (`H1`–`H5` and `S1`), and `drift_status` (`"CRITICAL"` if `> 0.15`, `"WARNING"` if `> 0.05`, else `"OK"`).

### `soiling.py` (Current Status: IMPLEMENTED - 14 Passing Tests)
- **Exported Constants**: `STATUS_OK = "OK"`, `STATUS_WATCH = "WATCH"`, `STATUS_CLEAN = "CLEAN"`, `EVENT_RECOVERY = "recovery"`, `EVENT_FAULT_SUSPECT = "fault_suspect"`, `DEFAULT_CLIP_MARGIN = 0.01`, `DEFAULT_MIN_POA_WM2 = 500.0`, `MIN_VALID_HOURS_PER_DAY = 4`, `SMOOTH_WINDOW_DAYS = 7`, `BASELINE_WINDOW_DAYS = 14`, `REF_FLOOR_MARGIN = 0.015`, `WATCH_THRESHOLD_PCT = 2.0`, `CLEAN_THRESHOLD_PCT = 4.0`, `RECOVERY_REL_STEP = 0.02`, `RECOVERY_CONFIRM_RETENTION = 0.5`, `RECOVERY_LOOKBACK_DAYS = 3`, `FAULT_DROP_REL_THRESHOLD = 0.10`, `STC_IRRADIANCE_WM2 = 1000.0`, `DIAGNOSTIC_BASELINE_RATIO_MIN = 0.90` (informational only; never alters `soiling_loss_pct` or `status`).
- **`compute_daily_pr_tc(hourly_df, config=None, *, clip_margin=0.01, min_poa_wm2=500.0, min_valid_hours=4) -> pd.DataFrame`**:
  - Filters eligible hours: `quality_flag == "ok"` (when `quality_flag` is present; preserves per-day `has_fault_flag` for `"fault_suspect"`), finite `power_kw >= 0.0`, `power_kw < config.inverter_ac_cap_kw * (1.0 - clip_margin)`, `poa_wm2 >= min_poa_wm2`, finite `temp_module_c` (or Faiman-derived fallback from `temp_ambient_c`/`temp_air_c` + optional `wind_speed_ms`/`wind_ms`), and `thermal > 0.0`.
  - Computes daily IEC 61724-1 $\text{PR}_{\text{tc}} = \sum P / \sum [C_{\text{kwp}} (G_{\text{poa}}/1000) (1 + \gamma (T_{\text{mod}} - T_{\text{ref}}))]$ for days with `valid_hours >= min_valid_hours`, returning `["date_utc", "valid_hours", "pr_tc", "is_valid_day", "has_fault_flag"]`.
- **`evaluate_soiling_state(daily_pr_df, config=None, *, baseline_ref=None, smooth_window_days=7, baseline_window_days=14) -> pd.DataFrame`**:
  - Strictly causal day-by-day tracker (zero lookahead): enforces fault isolation first (`has_fault_flag` or $> 10.0\%$ drop vs prior 3 valid non-fault days), 2-valid-day relative rain recovery confirmation (`>= +2.0%` of `ref_pr` with `>= 50%` retention on next valid day, rejecting 1-day spikes), calendar 7-day rolling median `pr_smooth`, Cold Start gating (`is_baseline_ready=False`, `NaN`/`None` before 14 valid baseline days), relative floor `ref_pr >= established_baseline_ref * (1.0 - 0.015)`, and `OK`/`WATCH`/`CLEAN` status (`< 2.0%`, `2.0%-4.0%`, `>= 4.0%`).
  - Returns `["date_utc", "valid_hours", "pr_tc", "pr_smooth", "ref_pr", "soiling_loss_pct", "status", "is_recovery_event", "event", "is_baseline_ready"]`.
- **`analyze_plant_soiling(hourly_df, config=None, *, clip_margin=0.01, min_poa_wm2=500.0, min_valid_hours=4, baseline_ref=None) -> pd.DataFrame`**: End-to-end wrapper composing `compute_daily_pr_tc` and `evaluate_soiling_state`.

### `sim.py` (Current Status: IMPLEMENTED - 25 Passing Tests)
- **Exported Constants**: `SOILING_RATE_CLEAN = 0.0`, `SOILING_RATE_ALICE_SPRINGS = 0.0007`, `SOILING_RATE_MODERATE = 0.0015`, `SOILING_RATE_HEAVY = 0.0030`.
- **`generate_synthetic_profile(timestamps_utc, capacity_kwp=5.4, *, config=None, soiling_rate_per_day=0.0, soiling_start_day=0, rain_days=None, rain_recovery_fraction=1.0, fault_day=None, fault_drop_fraction=0.0, ambient_temp_base_c=25.0, ambient_temp_amp_c=8.0, wind_speed_ms=2.0, noise_std=0.0, seed=42) -> pd.DataFrame`**:
  - Deterministic simulator (`np.random.default_rng(seed)`) combining clear-sky POA, diurnal ambient temperature, Faiman cell temperature, clear-sky AC power, delayed/capped daily soiling ramps, full/partial rain resets, fault drops, and strict nighttime zeroing; returns UTC-indexed `["power_kw", "poa_wm2", "temp_ambient_c", "temp_module_c", "wind_speed_ms", "clear_sky_kw", "soiling_factor", "quality_flag"]`.
