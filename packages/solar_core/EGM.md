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

### `config.py` (Current Status: IMPLEMENTED - 40 Passing Tests)
- **`PlantConfig`**: Frozen immutable dataclass (`frozen=True`, `slots=True`) locking DKASC Site 14 (`dka_01`) constants:
  - `plant_id`: `"dka_01"`
  - `lat`: `-23.7618`, `lon`: `133.8748`, `elevation_m`: `545.0`, `tz`: `"Australia/Darwin"`
  - `capacity_kwp`: `5.4` kWp DC, `inverter_ac_cap_kw`: `5.0` kW AC
  - `tilt_deg`: `20.0°`, `azimuth_deg`: `0.0°` (True North)
  - `gamma_per_c`: `-0.004 / °C`, `ref_temp_c`: `25.0 °C`
  - `calibration_factor`: `0.92`, `night_threshold_kw`: `0.1 kW`
- **`load_plant_config(path)`**: Pure AST-isolated parser requiring all 13 mandatory keys explicitly, rejecting `bool`/non-numeric/`NaN`/`Inf` values, rejecting blank `plant_id`/`tz`, validating `tz` via `zoneinfo.ZoneInfo`, and enforcing physical bounds:
  - `capacity_kwp > inverter_ac_cap_kw > 0.0`
  - `0.0 <= tilt_deg <= 90.0`, `0.0 <= azimuth_deg < 360.0`
  - `gamma_per_c < 0.0`, `0.0 < calibration_factor <= 1.5`, `night_threshold_kw > 0.0`
  - Raises `FileNotFoundError` or descriptive `ValueError`.

### `__init__.py` (Current Status: IMPLEMENTED)
- **`__all__`**: Exports `CORE_VERSION` (`"1.1.0"`), `__version__`, `PlantConfig`, `load_plant_config`, `calculate_solar_position`, `calculate_clear_sky_poa`, `calculate_faiman_cell_temperature`, `calculate_clear_sky_power`, `is_night`, `FEATURE_COLUMNS`, `MONOTONE_CONSTRAINTS`, `build_features`, `make_target`, and `extract_features`.

### `physics.py` (Current Status: IMPLEMENTED - 64 Passing Tests)
- **`calculate_solar_position(times, config) -> pd.DataFrame`**: Pure UTC-normalized solar position (`apparent_zenith`, `zenith`, `apparent_elevation`, `elevation`, `azimuth`) via `pvlib.solarposition.get_solarposition`. Rejects non-`DatetimeIndex`, empty, `NaT`, or timezone-naive `times` with `ValueError`.
- **`calculate_clear_sky_poa(times, config) -> pd.Series`**: Clear-sky Ineichen irradiance (`pvlib.location.Location.get_clearsky`) transposed via `pvlib.irradiance.get_total_irradiance` (`tilt_deg=20.0`, `azimuth_deg=0.0` North), clamping `apparent_zenith >= 90.0` and negative values strictly to `0.0` (`name="poa_clear_sky"`).
- **`calculate_faiman_cell_temperature(poa_wm2, temp_air_c, wind_speed_ms=None, u0=25.0, u1=6.84) -> pd.Series`**: Computes cell temperature (`name="temp_cell_c"`) via `pvlib.temperature.faiman`. Defaults `wind_speed_ms=None` deterministically to `0.0 m/s` aligned to `poa_wm2.index`; rejects `NaN`/`Inf`, booleans, negative `poa_wm2`/`wind_speed_ms`, non-positive `u0`/`u1`, and index mismatches with `ValueError`.
- **`calculate_clear_sky_power(times, config, cell_temp_c=None) -> pd.Series`**: Calibrated clear-sky AC power (`name="clear_sky_power_kw"`):
  $$P_{\text{clear\_sky}} = \min\left(\text{inverter\_ac\_cap\_kw}, \max\left(0.0, \frac{G_{\text{poa}}}{1000.0} \times \text{capacity\_kwp} \times \text{calibration\_factor} \times \left[1 + \gamma (T_{\text{cell}} - T_{\text{ref}})\right]\right)\right)$$
  Enforces Engineering Decision #1 and MR4 by clamping sub-horizon (`poa <= 0.0`) AND sub-threshold twilight (`power < config.night_threshold_kw`, i.e., `< 0.1 kW`) strictly to `0.0 kW`.
- **`is_night(clear_sky_power_kw, threshold_kw=0.1, apparent_zenith_deg=None) -> pd.Series`**: Boolean mask (`name="is_night"`) evaluating `(clear_sky_power_kw < threshold_kw) | (apparent_zenith_deg >= 90.0)` when `apparent_zenith_deg` is provided, or `(clear_sky_power_kw < threshold_kw)` otherwise.
- **Backward-Compatibility Wrappers**: Retains thin wrappers `compute_solar_position(timestamps_utc, lat, lon, elevation_m)` and `compute_clear_sky_power(solar_position, capacity_kwp, tilt_deg, azimuth_deg, gamma_per_c, calibration_factor)` enforcing physical bounds and delegating to `calculate_*`.

### `features.py` (Current Status: IMPLEMENTED - 39 Passing Tests)
- **`FEATURE_COLUMNS`** (locked 16-column order per `docs/SG_Master_Spec.md` Section 5.أ):
  `("ghi_wm2", "dni_wm2", "dhi_wm2", "poa_clear_wm2", "clear_sky_kw", "kc", "cloud_cover", "temp_air_c", "temp_module_c", "wind_ms", "solar_elevation", "solar_azimuth", "hour_sin", "hour_cos", "doy_sin", "doy_cos")`
  (Zero day-ahead lag or measured sensor leakage; `temp_module_c` is derived via Faiman on transposed forecast irradiance).
- **`MONOTONE_CONSTRAINTS`**: `(1, 1, 0, 0, 0, 1, -1, -1, -1, 0, 0, 0, 0, 0, 0, 0)` aligned 1-to-1 with `FEATURE_COLUMNS`.
- **`build_features(weather_df, config) -> pd.DataFrame`**: Pure builder supporting `ts_utc` columns (including mixed-offset ISO strings) and tz-aware `DatetimeIndex`, Open-Meteo and short weather aliases (`cloud_cover_pct`/`cloud_cover`, `temp_ambient_c`/`temp_air_c`, `wind_speed_ms`/`wind_ms`/`wind_speed_10m`), strict numeric/bounds validation (rejecting `bool`, `timedelta64`, `datetime64`, `NaN`/`Inf`), night/low-GHI guarded `kc` clipped to `[0.0, 1.2]`, and UTC fractional-hour / `day_of_year` cyclical encodings.
- **`make_target(actual_power_kw, clear_sky_kw, *, night_threshold_kw=0.1, apparent_zenith_deg=None) -> pd.DataFrame`**: Filters daytime hours (`~is_night`), computes `target_ratio = clip(actual_power_kw / clear_sky_kw, 0.0, 1.1)` and `sample_weight = clear_sky_kw`, and returns an empty `float64` DataFrame on all-night inputs.
- **`extract_features(telemetry_df, config=None) -> pd.DataFrame`**: Backward-compatible wrapper calling `build_features` (defaulting to `PlantConfig()`).

### `validator.py` (Current Status: SKELETON CONTRACT - Sprint 2)
- **`apply_guardrails(...) -> GuardrailResult`**: Hard physical filters protecting grid consumers:
  - **H1 (Finite Check)**: NaN/Inf $\to$ trigger fallback (`rule_hit = 'H1_NAN_OR_INF'`).
  - **H2 (Night Zeroing)**: If `is_night == True` and prediction $> 0.0 \to$ clamp to $0.0$ (`rule_hit = 'H2_NIGHT_ZERO'`).
  - **H3 (Non-Negativity)**: If prediction $< 0.0 \to$ clamp to $0.0$ (`rule_hit = 'H3_NEGATIVE_CLIP'`).
  - **H4 (Clear-Sky Ceiling)**: If prediction $> 1.1 \times P_{\text{clear\_sky}} \to$ clamp to $1.1 \times P_{\text{clear\_sky}}$ (`rule_hit = 'H4_CLEAR_SKY_CAP'`).
  - **H5 (Capacity Ceiling)**: If prediction $> 5.0\text{ kW} \to$ clamp to $5.0\text{ kW}$ (`rule_hit = 'H5_CAPACITY_CAP'`).
  - **Soft Suspicion Alert S1**: Daytime $P_{\text{clear\_sky}} \ge 2.0\text{ kW}$, cloud cover $< 20\%$, and $P_{\text{pred}} < 0.15 \times P_{\text{clear\_sky}} \to$ flag `'S1_LOW_CLEAR_DAY_WARN'`.

### `soiling.py` (Current Status: SKELETON CONTRACT - Sprint 2)
- **`compute_daily_pr_tc(hourly_df, inverter_ceiling_kw=4.95, min_poa_wm2=500.0)`**:
  - Filters unclipped, stable high-irradiance hours ($G_{\text{poa}} \ge 500\text{ W/m}^2$ and $P < 4.95\text{ kW}$, requiring $\ge 4$ valid hours/day).
  - Computes temperature-corrected Performance Ratio ($\text{PR}_{\text{tc}}$), 7-day rolling median ($\text{PR}_{\text{smooth}}$), and 14-day clean baseline (`ref_pr >= calibration_factor * (1.0 - 0.015)`).
  - Calculates daily soiling loss percentage and classifies status strictly in `('OK', 'WATCH', 'CLEAN')` (`< 2.0%` OK, `2.0% <= loss < 4.0%` WATCH, `>= 4.0%` CLEAN).

### `sim.py` (Current Status: SKELETON CONTRACT - Sprint 2)
- **`generate_synthetic_profile(timestamps_utc, capacity_kwp)`**: Generates deterministic synthetic telemetry for testing, including soiling ramps, inverter tripping faults, and sensor drifts.
