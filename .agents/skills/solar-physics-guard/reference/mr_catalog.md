# Metamorphic Relations Catalog (MR1 - MR8) - Room 8 QA Gate
Pass threshold required for model promotion to `models/ACTIVE/`: >= 95% per relation.
MR1 through MR6 are evaluated on the naked model (`raw_model_kw = predict_ratio(model, X) * clear_sky_kw`, without `validator.py`).

- **MR1 (Irradiance Monotonicity)**: Adding `+100 W/m^2` daytime irradiance (`ghi_wm2` / POA) while holding ambient temperature, cloud cover, and solar geometry constant must satisfy `P_pred(follow_up) >= P_pred(source) - 0.001 kW` (`dP/dG >= 0`).
- **MR2 (Thermal Monotonicity)**: Increasing ambient temperature `temp_air_c` from `25 C` to `45 C` (`+20 C` on a sunny midday `G = 800 W/m^2`) while holding irradiance fixed must satisfy `0.85 <= P_pred(45C) / P_pred(25C) <= 0.97` (theoretical physics ~`0.92` for `gamma = -0.004 /C`).
- **MR3 (Cloud Opacity Damping)**: Increasing cloud cover percentage (`+30%`) while holding clear-sky geometry and irradiance fixed must satisfy `P_pred(follow_up) <= P_pred(source) + 0.001 kW` (`dP/dC <= 0`).
- **MR4 (Nighttime Zero Invariance)**: For any instant where `is_night == True` (`apparent_zenith >= 90.0` deg or `clear_sky_kw < 0.1` kW), perturbing ambient temperature or wind speed must still yield `P_pred(follow_up) == 0.0 kW`.
- **MR5 (Timezone Invariance)**: Evaluating the identical physical instant represented in UTC (`2024-06-21T03:00:00Z`) vs local `Australia/Darwin` time (`2024-06-21T12:30:00+09:30`) must yield identical predictions (`|P_pred(UTC) - P_pred(Local)| < 1e-9 kW`).
- **MR6 (Capacity Scaling)**: Doubling array capacity (`5.4 -> 10.8 kWp`) and inverter ceiling (`5.0 -> 10.0 kW`) in `PlantConfig` under identical weather must double predicted output before inverter clipping (`P_pred(2 * capacity) == 2.0 * P_pred(capacity)`).
- **MR7 (Soiling Scale Invariance)**: Multiplying the entire hourly actual power series by `0.9` (`0.9x`) uniformly must yield identical `soiling_loss_pct` and identical status transitions (`soiling_loss_pct(0.9 * P) == soiling_loss_pct(P)`).
- **MR8 (Dust Accumulation Rate Monotonicity)**: Increasing the synthetic dust accumulation rate (`0.15%/day -> 0.30%/day`) on the same baseline series must trigger `WATCH` and `CLEAN` alerts on or before the baseline alert day (`t_alert(high_rate) <= t_alert(low_rate)`).
