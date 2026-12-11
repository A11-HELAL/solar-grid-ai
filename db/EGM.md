# Room 4: Relational Database (`db/`) - Architectural Manual

---

## 1. Room Scope & Purpose

`db` owns the PostgreSQL 16 schema and its single-plant development seed. The executable contract is `db/init/01_schema.sql`; `db/init/02_seed.sql` inserts or refreshes the configured `dka_01` plant.

### Locked Architectural Invariants
- **Database Engine**: PostgreSQL 16.
- **UTC Timezone Standard**: Instants use `TIMESTAMPTZ`; callers supply timestamps explicitly. SQL defaults never use a system clock. Reader reference time is `MAX(ts_utc)`.
- **Time-Series Idempotency**: Measurements, weather forecasts, predictions, and daily health use plant-first composite primary keys for `ON CONFLICT` upserts.
- **Foreign-Key Integrity**: Every child table references `plants(plant_id)`.
- **Quality Flags**: Exactly `ok`, `interpolated`, `missing`, `fault_suspect`, and `out_of_range`; `night` is invalid. Missing metrics are nullable, not zero-filled.
- **Re-runnable DDL**: Tables and indexes use `IF NOT EXISTS`; scripts contain no destructive DDL.

## 2. Relational Schema Architecture (`db/init/*.sql`)

| Table | Columns | Primary key | Foreign key and checks |
| :--- | :--- | :--- | :--- |
| `plants` | `plant_id VARCHAR(32)`, `name TEXT`, `lat`, `lon`, `elevation_m`, `capacity_kwp`, `inverter_ac_cap_kw`, `tilt_deg`, `azimuth_deg`, `gamma`, `calibration_factor`, `ref_temp_c`, `night_threshold_kw DOUBLE PRECISION`; `tz VARCHAR(64)` (all `NOT NULL`) | `(plant_id)` | `capacity_kwp > 0` and `capacity_kwp > inverter_ac_cap_kw`; inverter `> 0`; tilt `[0,90]`; azimuth `[0,360)` |
| `measurements` | `plant_id VARCHAR(32)`, `ts_utc TIMESTAMPTZ`, nullable `ghi_wm2`, `poa_wm2`, `temp_air_c`, `temp_module_c`, `wind_speed_ms`, `power_kw` (all `DOUBLE PRECISION`), `quality_flag VARCHAR(32)` | `(plant_id, ts_utc)` | FK to plants; five canonical quality flags |
| `weather_forecast` | `plant_id VARCHAR(32)`, `issued_at`, `ts_utc TIMESTAMPTZ`, `ghi_wm2`, `dni_wm2`, `dhi_wm2`, `temp_air_c`, `wind_speed_ms`, `cloud_cover_pct DOUBLE PRECISION`; nullable `poa_wm2` | `(plant_id, issued_at, ts_utc)` | FK to plants; cloud cover `[0,100]` |
| `predictions` | `plant_id VARCHAR(32)`, `ts_utc`, `issued_at TIMESTAMPTZ`, `clear_sky_kw`, `raw_pred_kw`, `validated_pred_kw DOUBLE PRECISION`, nullable `validation_flags TEXT`, `model_version VARCHAR(32)`, `core_version TEXT`, `guardrail_activated BOOLEAN NOT NULL DEFAULT FALSE`, nullable `rule_hit TEXT`, `fallback_used BOOLEAN NOT NULL DEFAULT FALSE` | `(plant_id, ts_utc, issued_at, model_version)` | FK to plants; clear-sky and validated power `>= 0`; raw model output may be negative |
| `plant_health_daily` | `plant_id VARCHAR(32)`, `date_utc DATE`, nullable `pr_tc`, `pr_smooth`, `ref_pr DOUBLE PRECISION`, `soiling_loss_pct DOUBLE PRECISION`, `status VARCHAR(32)`, `is_recovery_event BOOLEAN NOT NULL DEFAULT FALSE`, nullable `event TEXT` | `(plant_id, date_utc)` | FK to plants; loss `[0,100]`; status is `OK`, `WATCH`, or `CLEAN` |
| `alerts` | `id SERIAL`, `plant_id VARCHAR(32)`, `ts_utc TIMESTAMPTZ`, `rule_type TEXT`, `severity VARCHAR(32)`, `message TEXT`, `acknowledged BOOLEAN NOT NULL DEFAULT FALSE` | `(id)` | FK to plants; flexible rule type; severity is `INFO`, `WARNING`, or `CRITICAL` |

All columns not marked nullable are `NOT NULL`. Time columns are timezone-aware and explicitly supplied, except `date_utc`, which is a date. Secondary indexes cover measurement, forecast, prediction, and daily-health timestamps, alert plant/time, and unacknowledged alerts (`idx_alerts_unacknowledged`). The plant seed stores `gamma=-0.004` (mapping to `PlantConfig.gamma_per_c`), `calibration_factor=0.92`, `ref_temp_c=25.0`, and `night_threshold_kw=0.1` from `PlantConfig`. Note: `predictions.raw_pred_kw` is `NOT NULL` in SQL (Sprint 2 `worker/jobs.py` fallback policy for `H1_NAN_OR_INF` / missing weather to be confirmed with the backend track before DB wiring).

## 3. Initialization, Seed, and Tests

- `02_seed.sql` is deliberately ordered after `01_schema.sql` and idempotently seeds the one `dka_01` row from `plant_config.yaml`; it creates no fake measurements.
- `docker-compose.yml` runs only the `db` service using PostgreSQL 16, UTC server time, a persistent volume, and the read-only init-script mount. `.env.example` documents `DATABASE_URL` and development-only defaults; never commit a real `.env` or production secret.
- Docker runs init scripts only when the data directory is empty. After changing the schema, reset local development data with `docker compose down -v && docker compose up -d db`.
- With a configured PostgreSQL test database, run `python -m pytest tests/test_db_schema_static.py tests/test_db_schema_postgres.py -q` with `DATABASE_URL` set. Without a database, integration tests skip locally. CI sets `REQUIRE_DB_TESTS=1`, so missing DB configuration fails instead of skipping.
- **Implementation status**: Schema, seed, Compose service, static checks, and PostgreSQL integration tests are implemented.
