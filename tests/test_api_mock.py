"""HTTP contract tests for the deterministic MOCK API."""

from datetime import date

from fastapi.testclient import TestClient

from api.main import app
from api.mock_data import get_measurements, get_plant_health, validate_measurement_batch


client = TestClient(app)
PLANT_ID = "dka_01"
DATE = "2024-01-01"
VALID_RECORD = {
    "ts_utc": "2024-01-01T00:00:00Z",
    "power_kw": 0.0,
    "poa_wm2": 0.0,
    "quality_flag": "ok",
}


def test_all_documented_mock_endpoints_are_reachable(monkeypatch) -> None:
    """Every OpenAPI operation returns a contract-compatible mock response."""
    monkeypatch.setenv("MOCK", "1")
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/plants").status_code == 200
    assert client.get(f"/api/v1/plants/{PLANT_ID}/forecast", params={"date": DATE}).status_code == 200
    assert client.get(f"/api/v1/plants/{PLANT_ID}/measurements", params={"date": DATE}).status_code == 200
    assert client.post(
        f"/api/v1/plants/{PLANT_ID}/measurements", json=[VALID_RECORD]
    ).status_code == 202
    assert client.get(f"/api/v1/plants/{PLANT_ID}/health").status_code == 200
    assert client.get(f"/api/v1/plants/{PLANT_ID}/alerts").status_code == 200
    assert client.get(f"/api/v1/plants/{PLANT_ID}/model-health").status_code == 200


def test_mock_zero_returns_service_unavailable(monkeypatch) -> None:
    """Database-backed routes fail clearly until the non-mock layer exists."""
    monkeypatch.setenv("MOCK", "0")
    assert client.get("/api/v1/plants").status_code == 503
    assert client.get(f"/api/v1/plants/{PLANT_ID}/health").status_code == 503


def test_unknown_plant_returns_not_found(monkeypatch) -> None:
    """Unknown plant identifiers map to HTTP 404."""
    monkeypatch.setenv("MOCK", "1")
    response = client.get("/api/v1/plants/unknown/forecast", params={"date": DATE})
    assert response.status_code == 404


def test_invalid_query_and_body_return_unprocessable_entity(monkeypatch) -> None:
    """FastAPI and provider validation expose invalid inputs as HTTP 422."""
    monkeypatch.setenv("MOCK", "1")
    assert client.get(f"/api/v1/plants/{PLANT_ID}/forecast", params={"date": "bad"}).status_code == 422
    assert client.get(f"/api/v1/plants/{PLANT_ID}/health", params={"days": 0}).status_code == 422
    assert client.post(f"/api/v1/plants/{PLANT_ID}/measurements", json=[]).status_code == 422


def test_zero_power_measurements_use_ok_quality_flag() -> None:
    """Nighttime zero-power fixtures use the canonical valid quality flag."""
    records = get_measurements(PLANT_ID, date(2024, 1, 1))
    zero_power_records = [record for record in records if record.power_kw == 0.0]
    assert zero_power_records
    assert all(record.quality_flag == "ok" for record in zero_power_records)


def test_measurement_batch_rejects_duplicate_normalized_timestamps() -> None:
    """Offset representations of one UTC instant cannot coexist in a batch."""
    first = {**VALID_RECORD, "ts_utc": "2024-01-01T00:00:00Z"}
    second = {**VALID_RECORD, "ts_utc": "2024-01-01T02:00:00+02:00"}
    try:
        validate_measurement_batch([first, second])
    except ValueError as exc:
        assert "duplicate UTC timestamps" in str(exc)
    else:
        raise AssertionError("duplicate normalized timestamps were accepted")


def test_health_history_is_window_independent_and_deterministic() -> None:
    """Overlapping health dates retain identical values across query windows."""
    short = {record.date: record for record in get_plant_health(days=7, end_date=date(2024, 1, 30))}
    long = {record.date: record for record in get_plant_health(days=30, end_date=date(2024, 1, 30))}
    for record_date in short:
        assert short[record_date] == long[record_date]
    assert get_plant_health(days=7, end_date=date(2024, 1, 30)) == get_plant_health(
        days=7, end_date=date(2024, 1, 30)
    )
