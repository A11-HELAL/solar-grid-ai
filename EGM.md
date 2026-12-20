# Solar-Grid AI v1.1 - Architectural Context & Guidance Manual

Physics-Guided Solar Energy Forecasting & Grid Intelligence for DKASC Site 14 (`dka_01`).

---

## 1. System Architecture: The 8 Decoupled Rooms

The repository is structured as an **8-Room Decoupled Monolith**. The use of a generic `src/` directory is strictly forbidden (enforced by `tests/test_layout.py`).

| Room | Directory | Architectural Responsibility | Current Status |
| :--- | :--- | :--- | :--- |
| **Room 1** | `data_pipeline/` | Offline ETL: DKA Site 14 & Open-Meteo ingestion, timezone shift (`-9.5h`), hourly resampling, quality flag tagging. | `ingest.py` (`26` tests), `config.py`, `clean.py`, and `pipeline.py` implemented (`52` pipeline tests passing; 3 flag policies: `TRAINABLE_FLAGS`, `SOILING_FLAGS`, `FAULT_EVIDENCE_FLAGS`). |
| **Room 2** | `packages/solar_core/` | 100% pure deterministic physics domain engine (solar geometry, clear-sky power, features, guardrails H1-H5, soiling, simulation). Zero DB/HTTP/clock dependencies. | 100% IMPLEMENTED across all 6 pure modules (`config.py`: 108 tests, `physics.py`: 64 tests, `features.py`: 55 tests, `validator.py`: 99 tests, `soiling.py`: 14 tests, `sim.py`: 25 tests). |
| **Room 3** | `ml_training/` | Offline ML training harness, chronological 70/15/15 split, model zoo (M0 Persistence, M1–M2 Baseline ML, M3 Physics-Guided Ratio XGBoost, M4 Experimental LSTM), native JSON export (`model.json`), MR1-MR8 validation. | Walking-skeleton contract stubs (Sprint 2). |
| **Room 4** | `db/` | PostgreSQL 16 relational schema (`01_schema.sql`), time-series indexing, idempotency fixtures. | Schema, seed, Compose service, and DB tests implemented (3 static + 7 PostgreSQL integration tests). |
| **Room 5** | `worker/` | Scheduled out-of-band operational jobs (`replay_job`, `soiling_job`, `forecast_job`). | Walking-skeleton contract stubs (Sprint 2). |
| **Room 6** | `api/` | Read-only FastAPI service exposing 8 analytical endpoints (`docs/openapi.json`), `MOCK=1` fixture mode. | Implemented (all 8 endpoints active in mock mode across modular routers/schemas/services; 53 API, schema, and contract tests passing). |
| **Room 7** | `ui/` | React 18 + Vite + Recharts analytical dashboard (3 views: Overview, Forecast & Health, Anomaly Deep Dive). | Scaffolded walking skeleton (Sprint 2). |
| **Room 8** | `tests/` | Test suite: monorepo layout, repo hygiene, OpenAPI contract & API routes, immutable config, weather ingest, DB schema, physics & solstice golden tests, feature engineering, metamorphic QA gate (MR1-MR8). | 511 collected tests (504 passing locally, 7 PostgreSQL integration tests run in CI). |

### Operational Directories
- `data/raw/`: Raw telemetry files (DKASC 5-min CSV, Open-Meteo hourly weather CSV).
- `data/processed/`: Cleaned, resampled hourly parquet/CSV datasets with quality flags.
- `models/ACTIVE/`: Currently deployed model artifacts (`model.json` + `metadata.json`).

---

## 2. Authoritative Plant Constants (DKASC Site 14 / `dka_01`)

Codified in `plant_config.yaml` and loaded via `solar_core.config.load_plant_config`:

- **Plant Identifier**: `dka_01` (DKA Solar Centre Site 14, Alice Springs, Northern Territory, Australia)
- **Geographic Coordinates**: Latitude `-23.7618°`, Longitude `133.8748°`, Elevation `545.0 m`
- **Native Timezone**: `Australia/Darwin` (`UTC+09:30` -> converted to UTC via explicit `-9.5h` shift)
- **Array Nameplate Rating**: `5.4 kWp` DC (Poly-Si array)
- **Inverter AC Ceiling**: `5.0 kW` AC (Strict physical clipping cap)
- **Geometry**: Tilt `20.0°` (fixed latitude tilt), Azimuth `0.0°` (True North)
- **Physics Constants**:
  - Cell Temperature Coefficient: `γ = -0.004 / °C` (-0.4%/°C drop above 25°C)
  - Reference Temperature: `T_ref = 25.0 °C`
  - Empirical Calibration Factor: `0.92` (clearest training days empirical correction)
  - Nighttime Threshold: `0.1 kW` (`apparent_zenith >= 90.0°` or `clear_sky_kw < 0.1 kW` clamped to `0.0 kW`)

---

## 3. Current Implementation Status (Sprint 1-2)

The monorepo currently collects **511 tests** in `pytest` (**504 passing locally** + **7 PostgreSQL integration tests** skipped when `DATABASE_URL` is unset and enforced in CI):
1. `packages/solar_core/config.py`: Hardened immutable self-validating `PlantConfig` dataclass (`frozen=True`, `__post_init__`) enforcing strict physical, finiteness, non-bool, non-blank string, and IANA timezone invariants on both direct instantiation and `load_plant_config` (108 tests passing).
2. `packages/solar_core/physics.py` & `packages/solar_core/__init__.py`: Pure solar position, transposed clear-sky POA, Faiman cell temperature (`U0 = 25.0`, `U1 = 6.84`), calibrated/derated clear-sky power (with `< night_threshold_kw` twilight clamping), `is_night`, and backward-compatibility wrappers (64 unit, MR4, solstice golden, and AST purity tests passing).
3. `packages/solar_core/features.py` & `packages/solar_core/__init__.py`: Locked 16-column `FEATURE_COLUMNS`, `MONOTONE_CONSTRAINTS`, `HOURLY_LABEL_TO_CENTER` (`30 min` midpoint solar geometry for preceding-hour aggregations), pure `build_features` (midpoint `temp_module_c`, night-zeroed `kc`, UTC cyclical encodings on `ts_utc`, mixed-offset ISO & alias support), `make_target` (`r` with optional clean normalization via `soiling_loss_pct` & `sample_weight = clear_sky_kw ** 2`), and `extract_features` wrapper (55 tests passing).
4. `data_pipeline/ingest.py`, `data_pipeline/config.py`, `data_pipeline/clean.py`, `data_pipeline/pipeline.py`: Hardened `ingest_open_meteo` (26 tests in `test_weather_ingest.py`), hourly `-9.5h` shifting and cleaning, 5-flag quality tagging, and 3 explicit policies (`TRAINABLE_FLAGS`, `SOILING_FLAGS`, `FAULT_EVIDENCE_FLAGS`) (52 tests in `test_room1_pipeline.py`).
5. `db/init/*.sql`: PostgreSQL 16 schema (`01_schema.sql`), `dka_01` seed (`02_seed.sql`), and Docker Compose service (`test_db_schema_static.py`: 3 tests passing; `test_db_schema_postgres.py`: 7 CI-enforced integration tests).
6. `api/`: Modular FastAPI service (`main.py`, `schemas.py`, `services.py`, `mock_data.py`, `routes/*`) exposing all 8 documented OpenAPI 3.0.3 endpoints in mock mode (`test_api_routes.py`: 35, `test_schemas.py`: 8, `test_api_mock.py`: 7, `test_contract.py`: 3 — 53 tests passing).
7. `tests/test_layout.py` & `tests/test_repo_hygiene.py`: Monorepo 8-room layout check (3 tests passing) and repo hygiene checks enforcing zero UTF-8 BOMs, zero illegal control bytes, and complete `solar_core` dependencies (2 tests passing).
8. `packages/solar_core/validator.py`, `packages/solar_core/soiling.py`, `packages/solar_core/sim.py`: All remaining Room 2 core modules are now implemented (`validator.py`: 99 tests, H1-H5/S1/drift summary; `soiling.py`: 14 tests, IEC 61724-1 `PR_tc` & causal relative-floor tracker with MR7/MR8; `sim.py`: 25 tests, deterministic synthetic telemetry/soiling/rain/fault simulator). Remaining Sprint 2 stubs sit in Rooms 3 & 5 (`ml_training/*.py`, `worker/jobs.py`).

---

## 4. Locked Cross-Room Architectural Contracts & Invariants

1. **100% Pure Core (`packages/solar_core/`)**: Zero database drivers, zero HTTP clients, zero system clock queries (`datetime.now()` forbidden), and zero pickle. Deterministic mathematical functions only.
2. **Timezone & Midpoint Semantics**: Telemetry from Alice Springs (`UTC+09:30`) must be shifted by `-9.5h` to UTC prior to `resample('1h', closed='right', label='right')`. Both DKA hourly means and Open-Meteo irradiance represent preceding-hour `(t - 1h, t]` averages stamped at `t`, so `solar_core.features.build_features` evaluates solar angles and clear-sky physics at `t - 30min` (`HOURLY_LABEL_TO_CENTER`).
3. **Strict Ban on `fillna(0)` & Quality Flag Policies**: Zero-filling missing telemetry is strictly prohibited. The 5 canonical quality flags (`ok`, `interpolated`, `missing`, `fault_suspect`, `out_of_range`) govern 3 explicit policies in `data_pipeline.config`: `TRAINABLE_FLAGS = ("ok", "interpolated")`, `SOILING_FLAGS = ("ok",)` (IEC 61724-1), and `FAULT_EVIDENCE_FLAGS = ("fault_suspect",)`.
4. **Clean Ratio Modeling with Monotone Constraints**: ML models predict clean clear-sky ratio $r = \text{clip}(P_{\text{actual}} / (P_{\text{clear\_sky}} \times (1 - \text{soiling\_loss\_pct}/100)), 0.0, 1.25)$ via `make_target(..., soiling_loss_pct=...)` (preventing double-counting with `forecast_job`) with `sample_weight = clear_sky_kw ** 2` ($P_{\text{clear\_sky}}^2$) and monotone gradient constraints (`+1` on `ghi_wm2`, `dni_wm2`, `kc`; `-1` on `cloud_cover`, `temp_air_c`, `temp_module_c`).
5. **No Pickle Serialization**: All models must be exported exclusively as portable `model.json` (weights/trees) and `metadata.json` (hyperparameters, git hash, metrics).
6. **Hard Guardrails (H1-H5)**: Every inference output must pass finite check (H1), night zeroing (H2), negative clipping (H3), clear-sky 1.25 ceiling cap (H4), and inverter 5.0 kW capacity cap (H5).
7. **Metamorphic QA Gate (MR1-MR8)**: All models must achieve ≥ 95% pass rate across the 8 metamorphic relations before promotion to `models/ACTIVE/`.
8. **Demo Reference Clock**: All database and API queries must reference `MAX(ts_utc)` from the `measurements` table instead of host `NOW()`.
