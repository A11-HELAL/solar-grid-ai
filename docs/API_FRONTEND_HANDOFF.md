# Solar-Grid AI Backend API — Frontend Handoff

## 1. Purpose and mock-mode scope

The backend exposes eight analytical API operations for the Solar-Grid AI frontend.
The supported local integration mode is deterministic mock mode:

```text
MOCK=1
```

Mock mode does not require PostgreSQL, workers, or trained ML artifacts. Forecast,
measurements, plant health, alerts, and model-health values are deterministic
development fixtures. The measurements `POST` endpoint validates a batch and
returns an acknowledgement in mock mode. Persistence is outside the current mock
implementation.

The frozen contract is [docs/openapi.json](openapi.json). The generated schema is
available at `/openapi.json` while the application is running.

## 2. Local startup

Run these commands in PowerShell from the repository root:

```powershell
# Run these commands from the repository root.
& .\.venv\Scripts\Activate.ps1
$env:MOCK = "1"
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

The project virtual environment is expected at `.venv`. The API defaults to mock
mode when `MOCK` is unset, but setting it explicitly avoids ambiguity.

Local URLs:

| Resource | URL |
|---|---|
| Base URL | `http://127.0.0.1:8000` |
| Swagger UI | `http://127.0.0.1:8000/docs` |
| ReDoc | `http://127.0.0.1:8000/redoc` |
| Generated OpenAPI JSON | `http://127.0.0.1:8000/openapi.json` |
| Health | `http://127.0.0.1:8000/api/v1/health` |

The generated schema and frozen contract use the relative server URL `/`, so
hosted tools use the current API origin. For this local startup, the concrete
base URL is `http://127.0.0.1:8000`.

## 3. Endpoint reference

The configured mock plant is `dka_01`.

| Method and URL | Purpose | Parameters/body | Success | Relevant errors |
|---|---|---|---:|---|
| `GET /api/v1/health` | Service health response | None | 200 | No mock-mode guard; currently returns 200 when the app is running |
| `GET /api/v1/plants` | List configured plants | None | 200 | 503 when `MOCK` is not `1` |
| `GET /api/v1/plants/{id}/forecast` | 24-hour forecast | Path `id`; required query `date=YYYY-MM-DD` | 200 | 404 unknown plant; 422 missing/invalid date; 503 when mock mode is disabled |
| `GET /api/v1/plants/{id}/measurements` | Daily measurements | Path `id`; required query `date=YYYY-MM-DD` | 200 | 404 unknown plant; 422 missing/invalid date; 503 when mock mode is disabled |
| `POST /api/v1/plants/{id}/measurements` | Validate and accept a measurement batch | Path `id`; JSON array with 1–1000 records | 202 | 404 unknown plant; 422 invalid/empty/duplicate/oversized batches; 503 when mock mode is disabled |
| `GET /api/v1/plants/{id}/health` | Daily plant-health history | Path `id`; optional `days`, default `30`, range `1–365` | 200 | 404 unknown plant; 422 invalid `days`; 503 when mock mode is disabled |
| `GET /api/v1/plants/{id}/alerts` | Operational alerts | Path `id`; optional `limit`, default `20`, range `0–100` | 200 | 404 unknown plant; 422 invalid `limit`; 503 when mock mode is disabled |
| `GET /api/v1/plants/{id}/model-health` | Model drift metrics | Path `id`; optional `days`, default `7`, range `1–365` | 200 | 404 unknown plant; 422 invalid `days`; 503 when mock mode is disabled |

The `forecast` array contains exactly 24 hourly records with `hour` values from
`0` through `23`. The measurements endpoint returns the daily hourly fixture
series and preserves `null` values for missing measurements.

## 4. Request and response examples

Examples below were obtained from the running application with `MOCK=1` and
`dka_01`. Forecast and measurement examples are excerpts; the forecast response
contains 24 records and the measurement response contains 24 records.

### Health

```http
GET /api/v1/health
```

```json
{
  "status": "ok",
  "version": "1.1.0"
}
```

### Plants

```http
GET /api/v1/plants
```

```json
[
  {
    "plant_id": "dka_01",
    "name": "DKA Solar Centre Site 14",
    "capacity_kwp": 5.4,
    "inverter_max_kw": 5.0
  }
]
```

### Forecast

```http
GET /api/v1/plants/dka_01/forecast?date=2024-01-01
```

Response excerpt:

```json
{
  "plant_id": "dka_01",
  "date": "2024-01-01",
  "forecast": [
    {
      "hour": 0,
      "predicted_kw": 3.4574910827258605,
      "raw_model_kw": 3.4574910827258605,
      "clear_sky_kw": 3.4574910827258605,
      "guardrail_activated": false
    },
    {
      "hour": 1,
      "predicted_kw": 4.368475482377727,
      "raw_model_kw": 4.368475482377727,
      "clear_sky_kw": 4.368475482377727,
      "guardrail_activated": false
    }
  ]
}
```

### Measurements

```http
GET /api/v1/plants/dka_01/measurements?date=2024-01-01
```

Response excerpt:

```json
[
  {
    "ts_utc": "2024-01-01T00:00:00Z",
    "power_kw": 3.319191439416826,
    "poa_wm2": 695.9523113377335,
    "temp_module_c": null,
    "quality_flag": "ok"
  },
  {
    "ts_utc": "2024-01-01T18:00:00Z",
    "power_kw": null,
    "poa_wm2": null,
    "temp_module_c": null,
    "quality_flag": "missing"
  }
]
```

Do not replace missing `null` values with zero. Supported quality flags are:
`ok`, `interpolated`, `missing`, `fault_suspect`, and `out_of_range`. Nighttime
zero-power records use the normal `ok` quality flag.

### Measurement ingestion

```http
POST /api/v1/plants/dka_01/measurements
Content-Type: application/json
```

```json
[
  {
    "ts_utc": "2024-01-01T00:00:00Z",
    "power_kw": 0.0,
    "poa_wm2": 0.0,
    "quality_flag": "ok"
  }
]
```

Response (`202 Accepted`):

```json
{
  "status": "accepted",
  "records_received": 1
}
```

In mock mode this returns a validation/acceptance acknowledgement. The current
implementation does not provide persistence or cross-request deduplication.

### Plant health

```http
GET /api/v1/plants/dka_01/health?days=1
```

```json
[
  {
    "date": "2024-01-01",
    "pr_tc_daily": 0.9043199999999999,
    "pr_smooth": 0.9043199999999999,
    "soiling_loss_pct": 5.8,
    "status": "CLEAN"
  }
]
```

### Alerts

```http
GET /api/v1/plants/dka_01/alerts
```

```json
[
  {
    "id": 1002,
    "ts_utc": "2024-01-01T14:00:00Z",
    "severity": "INFO",
    "rule_type": "model_health",
    "message": "Mock model health is within the expected intervention range."
  },
  {
    "id": 1001,
    "ts_utc": "2024-01-01T09:00:00Z",
    "severity": "WARNING",
    "rule_type": "soiling_watch",
    "message": "Deterministic mock fixture indicates a watch-level soiling trend."
  }
]
```

### Model health

```http
GET /api/v1/plants/dka_01/model-health
```

```json
{
  "plant_id": "dka_01",
  "intervention_rate_pct": 2.5,
  "drift_status": "stable",
  "nmae_pct": 4.2
}
```

## 5. Error handling

The API uses standard FastAPI JSON error responses.

Unknown plant (`404`):

```json
{
  "detail": "unknown plant_id: unknown"
}
```

Invalid or missing query/body data (`422`) includes a `detail` list containing
the validation location and message. For example, a missing forecast date
returns a validation error located at `query.date`.

When mock mode is disabled, routes that require mock providers return `503`:

```json
{
  "detail": "non-mock API providers are not configured"
}
```

The health endpoint does not use the mock-mode guard and remains available when
`MOCK=0`; its current response is a deterministic service-health response, not
a live database readiness check.

## 6. Date and time conventions

- Query dates use ISO calendar format: `YYYY-MM-DD`.
- Measurement and alert timestamps use timezone-aware RFC 3339/ISO 8601 values,
  for example `2024-01-01T00:00:00Z`.
- Measurement timestamps must include a timezone offset. The schema normalizes
  aware timestamps to UTC.
- API response timestamps are emitted in UTC with the `Z` suffix.
- The mock fixtures use deterministic reference data and do not represent the
  current clock or live database state.

## 7. CORS and development proxy

The backend currently does not configure `CORSMiddleware`. The frontend is a
Vite application, and no Vite proxy configuration currently exists.

### Recommended local development: Vite proxy

Use a relative frontend API base URL:

```text
/api/v1
```

Frontend requests should therefore use relative paths, for example:

```text
/api/v1/health
/api/v1/plants/dka_01/forecast?date=2024-01-01
```

Configure the Vite development server to proxy the `/api` prefix to:

```text
http://127.0.0.1:8000
```

This keeps browser requests same-origin during local development and avoids
requiring backend CORS configuration for the local frontend.

### Direct cross-origin API access

If the frontend calls the backend directly with an absolute URL such as
`http://127.0.0.1:8000/api/v1`, the browser origins are different and a suitable
backend CORS policy will be required. The allowed production frontend origin is
not defined in the current repository and must be agreed during deployment.

## 8. Known limitations

- All analytical data is deterministic mock data.
- The measurement `POST` endpoint does not persist records.
- Database repositories and PostgreSQL connectivity are not implemented.
- Worker jobs and ML training/evaluation/export integrations are outside this
  handoff and are not implemented in the current repository.
- No authentication or authorization contract is defined for these endpoints.
- The frozen contract documents successful responses; FastAPI also generates
  standard `422` validation responses for invalid requests.

## 9. Frontend integration checklist

- [ ] Start the backend with `MOCK=1`.
- [ ] Configure the Vite proxy for `/api` to `http://127.0.0.1:8000`.
- [ ] Configure the frontend API base URL as `/api/v1`.
- [ ] Use relative API paths such as `/api/v1/health`.
- [ ] Load the plant ID from `/api/v1/plants`; use `dka_01` for the current mock.
- [ ] Send required `date` query parameters for forecast and measurements.
- [ ] Keep measurement batches between 1 and 1,000 records; treat oversized batches as `422`.
- [ ] Preserve measurement `null` values and display quality flags.
- [ ] Validate and handle `404`, `422`, and `503` responses.
- [ ] Show loading, empty, and error states around every request.
- [ ] Treat ingestion `202` as validation acknowledgement, not persistence.
- [ ] Use Swagger UI or the frozen [OpenAPI contract](openapi.json) for reference.
