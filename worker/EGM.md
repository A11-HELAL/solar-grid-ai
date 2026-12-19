# Room 5: Background Batch Worker (`worker/`) - Architectural Manual

---

## 1. Room Scope & Purpose

`worker` encapsulates scheduled batch processing, historical replay pipelines, daily soiling tracking routines, and operational forecast generation jobs.

### Locked Architectural Invariants
- **Out-of-Band Execution**: Worker jobs run decoupled from the FastAPI request/response lifecycle, interacting with the database via idempotent batch inserts and upserts.
- **Explicit Reference Dates**: All worker routines accept explicit `target_date: date` or `as_of_date: date` parameters. Zero usage of local machine time (`datetime.now()`).
- **Soiling-Adjusted Forecast (Engineering Decision #6)**: Because M3 trains on clean-normalized ratios via `solar_core.features.make_target(..., soiling_loss_pct=...)`, scaling clean predictions by prevailing soiling derating in `forecast_job` avoids double-counting:
  $$P_{\text{final\_forecast}} = P_{\text{model}} \times \left(1.0 - \frac{\text{soiling\_loss\_pct}}{100.0}\right)$$
- **Physical Guardrail Enforcement**: Every batch prediction produced by `forecast_job` must first apply soiling derating (Decision #6) and then be processed through `solar_core.validator.apply_guardrails` (H1-H5) before being committed to `predictions`.

---

## 2. Job Catalog (`worker/jobs.py`)

### `replay_job(target_date: date, plant_id: str = "dka_01")`
- Simulates real-time plant telemetry streaming by reading a single historical day from processed telemetry and writing records to the `measurements` table.
- Enables demonstration and regression testing without physical hardware connectivity.

### `soiling_job(target_date: date, plant_id: str = "dka_01")`
- Evaluates a **60-day hourly telemetry history window** ending on `target_date` through `solar_core.soiling.analyze_plant_soiling`.
- Computes daily $\text{PR}_{\text{tc}}$, calendar 7-day rolling median ($\text{PR}_{\text{smooth}}$), relative-floored 14-day baseline (`ref_pr`), causal 2-valid-day rain recovery events, and electrical fault drops (`fault_suspect`).
- **Cold Start Skip Rule**: If the plant has fewer than 14 valid baseline days (`is_baseline_ready == False`), skips inserting synthetic/placeholder rows into `plant_health_daily` rather than emitting fake `0.0% / OK` rows.
- When `is_baseline_ready == True`, upserts daily metrics to `plant_health_daily` and raises `fault`/`soiling` alerts in `alerts` when thresholds trigger.

### `forecast_job(as_of_date: date, plant_id: str = "dka_01")`
- Loads active model from `models/ACTIVE/model.json` and `metadata.json`.
- Fetches day-ahead weather forecasts from `weather_forecast`.
- Builds midpoint-aligned features (`HOURLY_LABEL_TO_CENTER = 30 min`) via `solar_core.features.build_features` and evaluates clear-sky reference power.
- Computes clean predicted power, derates once for prevailing `soiling_loss_pct` from `plant_health_daily` (Decision #6; during Cold Start when no ready `plant_health_daily` baseline exists, uses `soiling_loss_pct = 0.0` and records `validation_flags = 'soiling_unavailable'`) BEFORE applying hard guardrails (H1-H5), and populates `predictions`.

---

## 3. Current Implementation Status

- **`jobs.py`**:
  - `replay_job`, `soiling_job`, and `forecast_job` are fully defined with type-annotated function signatures and docstrings.
  - Currently raising `NotImplementedError` as walking-skeleton contract stubs, scheduled for Sprint 2 implementation.
