---
name: solar-physics-guard
description: Enforces Solar-Grid AI v1.1 Master Specification, the 7 Engineering Decisions, DKASC Site 14 constants, Faiman module temperature, and MR1-MR8. Trigger on any coding or review task.
---

# Solar-Grid AI v1.1 Master Physics & Architecture Guard

## 1. Plant Constants (dka_01 - DKASC Site 14) & Raw File Hash
- **Raw CSV SHA-256**: `eaa2a6515f77bb226315816639528d75e68a6ba9a4f6fdded1943d99736523e0` (14 columns; skip corrupted line 1,767,915 with 23 fields).
- **Location & Array**: Lat `-23.7618`, Lon `133.8748`, Elev `545.0 m`, Tz `Australia/Darwin` (`UTC+09:30` -> `UTC`). Capacity `5.4 kWp`, Inverter ceiling `5.0 kW`, Tilt `20.0 deg`, Azimuth `0.0 deg` (True North), `gamma = -0.004 /C`, `T_ref = 25.0 C`, Calibration factor `0.92` (computed on clearest training days ONLY), `night_threshold_kw = 0.1 kW`.
- **Faiman Constants**: `U0 = 25.0 W/(m^2*C)`, `U1 = 6.84 W/(m^2*C)/(m/s)`, Ineichen clear-sky with `pvlib.irradiance.get_total_irradiance` (`isotropic` default).

## 2. The 7 Mandatory Engineering Decisions (From Real Data Audit)
1. **Sunrise/Sunset Ratio Stability**: Define `is_night = True` whenever `apparent_zenith >= 90.0` or `clear_sky_kw < 0.1` (`night_threshold_kw`). Clamp nighttime clear-sky POA and power strictly to `0.0`. Pass `sample_weight = clear_sky_kw ** 2` (normalized by training mean in `train.py` for scale-invariant `min_child_weight`) and evaluate midpoint solar geometry via `geometry_offset = HOURLY_LABEL_TO_CENTER` (`30 min`) in `features.py`.
2. **MR2 Thermal Monotonicity**: Enforce `monotone_constraints` in M3 XGBoost (`+1` on `ghi_wm2`, `dni_wm2`, `kc`; `-1` on `cloud_cover`, `temp_air_c`, `temp_module_c`; `0` elsewhere) and include Faiman thermal derating inside `clear_sky_kw`.
3. **Missing Wind & Module Temp**: Drop 100% NaN DKA `Wind_Speed` and corrupted raw `Performance_Ratio`. Impute `wind_ms` from Open-Meteo `wind_speed_10m`, and compute `temp_module_c` via `pvlib.temperature.faiman` (`U0 = 25.0`, `U1 = 6.84`).
4. **Fractional Timezone Resampling**: Subtract 9h 30m from 5-min timestamps FIRST to convert to UTC, THEN apply `resample('1h', closed='right', label='right')`.
5. **Inverter Clipping & Clean Reference in Soiling**: Filter valid hours for `pr_tc` using `quality_flag == 'ok'`, `poa_wm2 >= 500.0`, AND relative ceiling `power_kw < inverter_ac_cap_kw * (1.0 - 0.01)` (`0.99 * inverter_ac_cap_kw`; `4.95 kW` on Site 14) AND `>= 4` valid hours/day; smooth via calendar 7-day rolling median (`pr_smooth`), enforce Cold Start gating (`< 14` valid days -> `is_baseline_ready=False`, `NaN`/`None` skipped by `soiling_job`), anchor relative 14-day clean baseline floor `ref_pr >= established_baseline_ref * (1.0 - 0.015)`, classify daily status in `('OK', 'WATCH', 'CLEAN')` (`< 2.0%` OK, `2.0%-4.0%` WATCH, `>= 4.0%` CLEAN), and run strictly causal 2-valid-day relative recovery + electrical fault isolation (`fault_suspect`).
6. **Soiling-Adjusted Forecast**: In `forecast_job`, multiply predicted power by `(1.0 - soiling_loss_pct / 100.0)` BEFORE passing to `solar_core.validator` hard guardrails (H1-H5).
7. **Demo Reference Clock**: In SQL/API queries, use `MAX(ts_utc)` from `measurements` instead of `NOW()` or `CURRENT_DATE`.

## 3. Room 1 Quality Flags & Room 2 (solar_core) Contracts
- **5 Quality Flags (NO `'night'`)**: `ok` (valid, including normal nighttime `0.0 kW`), `interpolated` (gap `<= 2h` linear), `missing` (gap `> 2h`, NEVER interpolate, NEVER `fillna(0)`), `fault_suspect` (daytime `poa_wm2 >= 300 W/m^2` for `>= 2h` with `power_kw < 0.05 kW` or flatline; exclude from training, retain for fault tests), `out_of_range` (`< 0` daytime or `> 1.2 * capacity_kwp` or invalid irradiance/temp).
- **Plant Health Status Enum**: `('OK', 'WATCH', 'CLEAN')` (never mix quality flags into health status).
- **Room 2 Build Order**: `(1) config.py -> (2) physics.py -> (3) features.py & validator.py -> (4) soiling.py -> (5) sim.py`. Zero DB, zero network, zero `datetime.now()`/`time.time()`, zero `pickle` (export `model.json` + `metadata.json` only).
- **Locked `FEATURE_COLUMNS` (16)**: `ghi_wm2`, `dni_wm2`, `dhi_wm2`, `poa_clear_wm2`, `clear_sky_pu` (`= clear_sky_kw / capacity_kwp`; dimensionless for MR6), `kc`, `cloud_cover`, `temp_air_c`, `temp_module_c`, `wind_ms`, `solar_elevation`, `solar_azimuth`, `hour_sin`, `hour_cos`, `doy_sin`, `doy_cos`.
- **Hard Guardrails (`validator.py`)**: H1 finite check (`H1_NAN_OR_INF`), H2 night zeroing (`|raw| > 0.01 kW` flagged `H2_NIGHT_ZERO`), H3 non-negativity (`H3_NEGATIVE_CLIP`), H4 clear-sky `1.25 * clear_sky_kw` cloud-enhancement ceiling (`H4_CLEAR_SKY_CAP`), H5 dynamic hardware cap `min(inverter_ac_cap_kw, capacity_kwp)` (`H5_CAPACITY_CAP`), plus relative soft alert S1 (`clear_sky_pu >= 0.35`, `cloud_cover < 20%`, `final_kw < 0.15 * clear_sky_kw` -> `S1_LOW_CLEAR_DAY_WARN`).

## 4. Metamorphic Relations Catalog (MR1 - MR8, CMR1 - CMR2)
- **Split Promotion Gate**: `100%` required for hard invariants (`MR4`, `MR5`, `MR6`, `MR7`, `CMR2`); `>= 95%` required for physical sensitivities (`MR1`, `MR2`, `MR3`, `MR8`, `CMR1`).
- **MR1 (Irradiance Monotonicity)**: `+100 W/m^2` daytime irradiance holding temp, cloud, and geometry constant -> `P_pred(follow_up) >= P_pred(source) - 0.001 kW`.
- **MR2 (Thermal Monotonicity)**: `T_air` 25 C -> 45 C (`+20 C` at `G = 800 W/m^2`) holding irradiance fixed -> `0.89 <= P_pred(45C) / P_pred(25C) <= 0.94` (theoretical physics ~`0.92` for `gamma = -0.004 /C`).
- **MR3 (Cloud Opacity Damping)**: `+30%` cloud cover holding irradiance and geometry fixed -> `P_pred(follow_up) <= P_pred(source) + 0.001 kW`.
- **MR4 (Nighttime Zero Invariance)**: `is_night == True` (`apparent_zenith >= 90.0` or `clear_sky_kw < 0.1`) -> `P_pred(follow_up) == 0.0 kW` regardless of temp/wind perturbations.
- **MR5 (Timezone Invariance)**: Same instant in UTC vs `Australia/Darwin` representation -> `|P_pred(UTC) - P_pred(Local)| < 1e-9 kW`.
- **MR6 (Capacity Scaling)**: Double `capacity_kwp` and `inverter_ac_cap_kw` in config (`5.4 -> 10.8 kWp`, `5.0 -> 10.0 kW`) -> `P_pred(2 * capacity) == 2.0 * P_pred(capacity)`.
- **MR7 (Soiling Scale Invariance)**: Multiply hourly power series by `0.9` -> `soiling_loss_pct(0.9 * P) == soiling_loss_pct(P)` and identical status transitions.
- **MR8 (Dust Accumulation Rate Monotonicity)**: Double injected dust rate (`0.15%/day -> 0.30%/day`) -> `t_alert(high_rate) <= t_alert(low_rate)`.
- **CMR1 (Combined Cloud + Thermal Damping)**: `+30pp` cloud cover AND `+15 C` ambient temp -> `P_pred(follow_up) <= P_pred(source) + 0.001 kW` (both physical drivers act in same downward direction).
- **CMR2 (Combined Capacity Scaling + TZ Invariance)**: Double `capacity_kwp` & `inverter_ac_cap_kw` AND represent timestamps in `Australia/Darwin` -> `P_pred(2 * capacity, Darwin) == 2.0 * P_pred(capacity, UTC)` (within `1e-9 kW`).
