# Room 6: Analytical API Service (`api/`) - Architectural Manual

---

## 1. Room Scope & Purpose

`api` provides the read-only RESTful analytical backend for Solar-Grid AI, serving telemetry, model forecasts, plant health analytics, alerts, and model guardrail monitoring to the UI and external grid operators.

### Locked Architectural Invariants
- **OpenAPI 3.0 Contract Adherence**: All route paths, parameters, request bodies, and response payloads MUST strictly match `docs/openapi.json` (verified by `tests/test_contract.py`).
- **Deterministic Mock Mode (`MOCK=1`)**: When `MOCK=1` environment variable is set, the API service must return pre-baked deterministic JSON fixtures without requiring an active PostgreSQL database.
- **Demo Reference Clock (Engineering Decision #7)**: Since historical datasets do not extend to the current calendar day, time queries MUST compute reference time as $\tau_{\text{ref}} = \max(\text{ts\_utc})$ from the `measurements` table instead of calling host system `NOW()` or `CURRENT_DATE`.
- **Read-Only Separation**: The API serves analytical queries; long-running model training and bulk data ingest are strictly isolated to `ml_training/` and `worker/`.

---

## 2. Analytical Endpoints Roster (8 Operations in `docs/openapi.json`)

| Method | Endpoint | Purpose | Key Parameters / Body |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Service liveness response | Returns `{ "status": "ok", "version": "1.1.0" }`; database connectivity is not verified |
| `GET` | `/api/v1/plants` | Plant metadata & nameplate configuration | Returns list of configured plants (`dka_01`) |
| `GET` | `/api/v1/plants/{id}/forecast` | 24-hour day-ahead forecast | Required `date=YYYY-MM-DD` |
| `GET` | `/api/v1/plants/{id}/measurements` | Historical telemetry time series | Required `date=YYYY-MM-DD` |
| `POST` | `/api/v1/plants/{id}/measurements` | Validate and accept telemetry batches | JSON array of 1–1,000 timestamped measurement records |
| `GET` | `/api/v1/plants/{id}/health` | Daily plant-health and soiling history | Optional `days` (`1–365`, default `30`) |
| `GET` | `/api/v1/plants/{id}/alerts` | Operational alerts | Optional `limit` (`0–100`, default `20`) |
| `GET` | `/api/v1/plants/{id}/model-health` | Model drift and intervention metrics | Optional `days` (`1–365`, default `7`) |

---

## 3. Current Implementation Status

- **`main.py`**:
  - FastAPI application initialized with metadata (v1.1.0).
  - `GET /api/v1/health` fully implemented and responding.
  - Contract validation in `tests/test_contract.py` actively passes against `docs/openapi.json`.
  - All 8 documented endpoint operations are implemented through modular routers in mock mode.
  - Frontend integration instructions and verified examples are available in [`docs/API_FRONTEND_HANDOFF.md`](../docs/API_FRONTEND_HANDOFF.md).
- **API module roster**:
  - `routes/` contains the seven mock-guarded routers plus the unguarded liveness route.
  - `services.py` is the route-facing service layer; `mock_data.py` owns deterministic providers.
  - `schemas.py` defines the Pydantic request and response contract.
