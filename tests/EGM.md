# Room 8: Testing Suite & Metamorphic Gate (`tests/`) - Architectural Manual

---

## 1. Room Scope & Purpose

`tests` houses the automated test harness, physical property tests, contract validation, repository hygiene assertions, database schema checks, and the Metamorphic QA Gate (MR1-MR8) for Solar-Grid AI.

### Locked Architectural Invariants
- **No Generic `src/` Directory**: Validated by `test_layout.py`. Any attempt to introduce `src/` fails CI immediately.
- **Repo Hygiene Gate**: `test_repo_hygiene.py` asserts zero UTF-8 BOMs, zero illegal control bytes across tracked files, and synchronized `solar_core` packaging metadata.
- **Authoritative Contract Gate**: `test_contract.py` and `test_api_routes.py` enforce OpenAPI 3.0.3 specification compliance across all 8 analytical endpoints.
- **Strict Physical Parameter Boundary Testing**: `test_config.py` validates that missing keys, non-finite floats, booleans, bad IANA timezones, and non-physical plant configurations are rejected with `ValueError`.
- **Zero-NaN & Bounded Weather Ingestion**: `test_weather_ingest.py` ensures empty CSVs, naive/duplicate timestamps, non-numeric/bool/Inf entries, and out-of-range weather fields fail fast.
- **Metamorphic QA Gate (MR1-MR8)**: All production models must pass the 8 metamorphic sanity relations with $\ge 95\%$ compliance before deployment.

---

## 2. Metamorphic Relations Catalog (MR1 - MR8)

| Relation | Domain Property | Mathematical / Physical Invariant |
| :--- | :--- | :--- |
| **MR1** | Irradiance Monotonicity | $+100\text{ W/m}^2$ daytime POA irradiance held constant elsewhere $\implies P_{\text{pred}}(\text{follow\_up}) \ge P_{\text{pred}}(\text{source}) - 0.001\text{ kW}$. |
| **MR2** | Thermal Monotonicity | $T_{\text{ambient}}$ increases from $25^\circ\text{C}$ to $45^\circ\text{C}$ $\implies P_{\text{hot}} / P_{\text{base}} \in [0.85, 0.97]$ (theoretical $\approx 0.92$). |
| **MR3** | Cloud Opacity Damping | Increasing cloud cover percentage ($+30\%$) held constant elsewhere $\implies P_{\text{pred}}(\text{follow\_up}) \le P_{\text{pred}}(\text{source}) + 0.001\text{ kW}$. |
| **MR4** | Nighttime Zero Invariance | `apparent_zenith >= 90.0` deg or `clear_sky_kw < 0.1` kW $\implies P_{\text{pred}} \equiv 0.0\text{ kW}$ regardless of weather perturbations. |
| **MR5** | Timezone Invariance | Telemetry evaluated under `Australia/Darwin` local time vs UTC representation $\implies$ identical predictions (`< 1e-9 kW`). |
| **MR6** | Capacity Scaling | Doubling array and inverter capacity in config ($5.4 \to 10.8\text{ kWp}$, $5.0 \to 10.0\text{ kW}$) $\implies$ doubles predicted output. |
| **MR7** | Soiling Scale Invariance | Multiplying hourly power measurements by $0.9$ uniformly $\implies$ identical `soiling_loss_pct` and status transitions. |
| **MR8** | Dust Accumulation Rate Monotonicity | Increasing synthetic dust accumulation rate ($0.15\% \to 0.30\%$/day) $\implies$ triggers cleaning alerts on or before the baseline date. |

---

## 3. Current Implementation Status (237 Collected Tests: 230 Passing Locally + 7 DB Integration Tests in CI)

The test suite collects **237 tests** under `pytest` (**230 passing locally**; **7 PostgreSQL integration tests** skip locally when `DATABASE_URL` is unset and are enforced in CI via `REQUIRE_DB_TESTS=1`):

- **`test_physics.py` (64 passing tests)**:
  - Validates UTC enforcement, `Australia/Darwin` normalization (MR5), duplicate/unsorted timestamp behavior, and all-night series handling.
  - Validates Faiman cell temperature against `pvlib.temperature.faiman` (`U0 = 25.0`, `U1 = 6.84`, `wind_speed_ms=None` -> `0.0 m/s` fallback) and strict `ValueError` bounds.
  - Validates clear-sky power calibration (`0.92`), thermal derating (`-40°C`, `45°C`, `120°C`, `300°C`), `5.0 kW` inverter clipping, twilight clamping (`< 0.1 kW` -> `0.0`), `is_night` boundaries/zenith override, MR4 zero nighttime invariance, June/December Alice Springs solstice golden curves, backward-compatibility aliases, and AST purity.
- **`test_config.py` (40 passing tests)**:
  - Validates immutable defaults of `PlantConfig`, `FrozenInstanceError` on mutation, `load_plant_config("plant_config.yaml")`, and `config.py` AST purity.
  - Validates rejection of missing files, malformed/empty YAML, all 13 missing mandatory keys, `.nan`/`.inf`/`-.inf`, booleans, non-numeric values, blank `plant_id`/`tz`, invalid IANA timezones, and physical bound violations.
- **`test_features.py` (39 passing tests)**:
  - Validates locked 16-column `FEATURE_COLUMNS`, `MONOTONE_CONSTRAINTS`, `solar_core` exports, Faiman `temp_module_c` exactness, future-row anti-leakage, and caller DataFrame immutability.
  - Validates Open-Meteo/short/wind_speed_10m aliases, mixed-offset ISO strings, MR5 `Australia/Darwin == UTC` invariance, night/low-GHI `kc` zeroing and `1.2` clipping, UTC cyclical encodings, `make_target` filtering/clipping/all-night handling, strict dtype/bounds rejections, `extract_features` compatibility, and AST purity.
- **`test_api_routes.py` (35 passing tests)**:
  - Validates all 8 FastAPI routes, OpenAPI 3.0.3 schema compatibility (`validate`), query defaults/boundaries, error codes (`404`/`422`/`503`), measurement batch size/flag validation, and Pydantic model parity.
- **`test_weather_ingest.py` (26 passing tests)**:
  - Validates schema and column order of `data/raw/open_meteo_dka_2023_2025.csv`.
  - Validates UTC/mixed-offset parsing, chronological sorting, and rejection of empty CSVs, zero data rows, timezone-naive/duplicate/numeric/invalid timestamps, NaN/Inf/bool/non-numeric values, and out-of-bounds weather metrics.
- **`test_schemas.py` (8 passing tests)**:
  - Validates Pydantic request/response contracts, ordered 24h forecasts, non-finite/extra field rejections, and domain bounds.
- **`test_api_mock.py` (7 passing tests)**:
  - Validates deterministic `MOCK=1` responses across all 8 endpoints, `MOCK=0` `503` guard, duplicate normalized timestamp rejection, and deterministic health history windows.
- **`test_db_schema_postgres.py` (7 integration tests; skipped locally without `DATABASE_URL`, enforced in CI)**:
  - Validates schema inventory, constraints, seed parity, UTC round-trips, `MAX(ts_utc)` reference clock behavior, indexes, and idempotent upserts against PostgreSQL 16.
- **`test_contract.py` (3 passing tests)**:
  - Validates `docs/openapi.json` OpenAPI 3.0.3 validity (`validate`), coverage of all 8 endpoints, and parity with generated FastAPI schema.
- **`test_db_schema_static.py` (3 passing tests)**:
  - Validates SQL initialization order, DDL invariants (6 tables, 6 indexes, no `NOW()`, no `'night'`), Compose configuration, and `.env.example` `DATABASE_URL`.
- **`test_layout.py` (3 passing tests)**:
  - Asserts absence of generic `src/` directory, presence of all 8 decoupled rooms, and operational staging folders (`data/raw`, `data/processed`, `models/ACTIVE`).
- **`test_repo_hygiene.py` (2 passing tests)**:
  - Asserts zero UTF-8 BOMs and zero illegal control bytes across tracked repo files, and verifies `packages/solar_core/pyproject.toml` declares `pyyaml`, `numpy`, `pandas`, and `pvlib`.
- **Sprint 2 Roadmap**: Remaining metamorphic gate runner (`test_metamorphic.py` covering MR1–MR3, MR6–MR8) and validator/soiling/sim/clean tests.
