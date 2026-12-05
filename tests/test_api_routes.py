"""Focused tests for the modular FastAPI route layer."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from openapi_spec_validator import validate_spec
import pytest

from api.main import app
from api.schemas import (
    AlertResponse,
    ForecastResponse,
    HealthResponse,
    MeasurementIngestResponse,
    MeasurementRecord,
    ModelHealthResponse,
    PlantHealthRecord,
    PlantResponse,
)


client = TestClient(app)
PLANT_ID = "dka_01"
DATE = "2024-01-01"
VALID_RECORD = {
    "ts_utc": "2024-01-01T00:00:00Z",
    "power_kw": 0.0,
    "poa_wm2": 0.0,
    "quality_flag": "ok",
}


def test_route_paths_and_methods_match_openapi_contract(repo_root: Path) -> None:
    """The application exposes exactly the documented eight operations."""
    expected = json.loads(
        (repo_root / "docs" / "openapi.json").read_text(encoding="utf-8")
    )["paths"]
    actual = app.openapi()["paths"]

    assert set(actual) == set(expected)
    for path, operations in expected.items():
        assert set(actual[path]) == set(operations)
        for operation in operations.values():
            path_parameters = {
                parameter["name"]
                for parameter in operation.get("parameters", [])
                if parameter["in"] == "path"
            }
            expected_path_parameters = {segment[1:-1] for segment in path.split("/") if segment.startswith("{")}
            assert path_parameters == expected_path_parameters


def test_generated_openapi_is_valid_30_3() -> None:
    """The generated schema is independently valid OpenAPI 3.0.3."""
    generated = app.openapi()

    assert generated["openapi"] == "3.0.3"
    validate_spec(generated)


def test_generated_openapi_converts_json_schema_bounds_and_nullability() -> None:
    """Generated schemas use OpenAPI 3.0-compatible bounds and nullability."""
    generated = app.openapi()

    def assert_compatible(value: object) -> None:
        if isinstance(value, dict):
            if "exclusiveMinimum" in value:
                assert isinstance(value["exclusiveMinimum"], bool)
            if "exclusiveMaximum" in value:
                assert isinstance(value["exclusiveMaximum"], bool)
            for child in value.values():
                assert_compatible(child)
        elif isinstance(value, list):
            for child in value:
                assert_compatible(child)

    assert_compatible(generated)
    plant_schema = generated["components"]["schemas"]["PlantResponse"]["properties"]
    assert plant_schema["capacity_kwp"] == {
        "title": "Capacity Kwp",
        "type": "number",
        "exclusiveMinimum": True,
        "minimum": 0.0,
    }
    assert plant_schema["inverter_max_kw"] == {
        "title": "Inverter Max Kw",
        "type": "number",
        "exclusiveMinimum": True,
        "minimum": 0.0,
    }

    measurement_schema = generated["components"]["schemas"]["MeasurementRecord"]["properties"]
    for field in ("power_kw", "poa_wm2", "temp_module_c"):
        assert measurement_schema[field]["nullable"] is True
        assert "anyOf" not in measurement_schema[field]


def test_query_requirements_and_defaults_are_preserved() -> None:
    """Required dates and existing query defaults remain unchanged."""
    paths = app.openapi()["paths"]

    forecast_parameters = paths["/api/v1/plants/{id}/forecast"]["get"]["parameters"]
    measurements_parameters = paths["/api/v1/plants/{id}/measurements"]["get"]["parameters"]
    assert next(item for item in forecast_parameters if item["name"] == "date")["required"] is True
    assert next(item for item in measurements_parameters if item["name"] == "date")["required"] is True

    health_parameters = paths["/api/v1/plants/{id}/health"]["get"]["parameters"]
    alerts_parameters = paths["/api/v1/plants/{id}/alerts"]["get"]["parameters"]
    model_parameters = paths["/api/v1/plants/{id}/model-health"]["get"]["parameters"]
    assert next(item for item in health_parameters if item["name"] == "days")["schema"]["default"] == 30
    assert next(item for item in alerts_parameters if item["name"] == "limit")["schema"]["default"] == 20
    assert next(item for item in model_parameters if item["name"] == "days")["schema"]["default"] == 7


def test_query_parameter_boundaries_are_preserved(monkeypatch) -> None:
    """Existing query bounds reject values outside the documented ranges."""
    monkeypatch.setenv("MOCK", "1")

    for days in (0, 366):
        assert client.get(f"/api/v1/plants/{PLANT_ID}/health", params={"days": days}).status_code == 422
        assert client.get(
            f"/api/v1/plants/{PLANT_ID}/model-health", params={"days": days}
        ).status_code == 422

    for limit in (-1, 101):
        assert client.get(f"/api/v1/plants/{PLANT_ID}/alerts", params={"limit": limit}).status_code == 422

    for days in (1, 365):
        assert client.get(f"/api/v1/plants/{PLANT_ID}/health", params={"days": days}).status_code == 200
        assert client.get(
            f"/api/v1/plants/{PLANT_ID}/model-health", params={"days": days}
        ).status_code == 200
    for limit in (0, 100):
        assert client.get(f"/api/v1/plants/{PLANT_ID}/alerts", params={"limit": limit}).status_code == 200


def test_required_dates_and_invalid_dates_are_rejected(monkeypatch) -> None:
    """Forecast and measurement dates remain required ISO dates."""
    monkeypatch.setenv("MOCK", "1")
    for path in (
        f"/api/v1/plants/{PLANT_ID}/forecast",
        f"/api/v1/plants/{PLANT_ID}/measurements",
    ):
        assert client.get(path).status_code == 422
        assert client.get(path, params={"date": "not-a-date"}).status_code == 422


def test_openapi_contract_metadata_and_version_are_preserved() -> None:
    """Generated OpenAPI remains aligned with the checked-in 3.0.3 contract."""
    schema = app.openapi()
    documented = json.loads(
        Path(__file__).parents[1].joinpath("docs", "openapi.json").read_text(encoding="utf-8")
    )

    assert schema["openapi"] == "3.0.3"
    assert schema["info"]["title"] == documented["info"]["title"]
    assert schema["info"]["version"] == documented["info"]["version"]
    assert schema["servers"] == documented["servers"]
    for path, operations in documented["paths"].items():
        for method, operation in operations.items():
            generated = schema["paths"][path][method]
            assert generated["summary"] == operation["summary"]
            assert generated["description"] == operation["description"]
            assert set(generated["responses"]) >= set(operation["responses"])


def test_mock_routes_and_post_status_are_preserved(monkeypatch) -> None:
    """All routes use MOCK mode and measurements POST still returns 202."""
    monkeypatch.setenv("MOCK", "1")
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/plants").status_code == 200
    assert client.get(f"/api/v1/plants/{PLANT_ID}/forecast", params={"date": DATE}).status_code == 200
    assert client.get(f"/api/v1/plants/{PLANT_ID}/measurements", params={"date": DATE}).status_code == 200
    assert client.post(f"/api/v1/plants/{PLANT_ID}/measurements", json=[VALID_RECORD]).status_code == 202
    assert client.get(f"/api/v1/plants/{PLANT_ID}/health").status_code == 200
    assert client.get(f"/api/v1/plants/{PLANT_ID}/alerts").status_code == 200
    assert client.get(f"/api/v1/plants/{PLANT_ID}/model-health").status_code == 200


def test_successful_responses_match_declared_models(monkeypatch) -> None:
    """Successful mock responses remain structurally compatible with their models."""
    monkeypatch.setenv("MOCK", "1")
    assert isinstance(HealthResponse.model_validate(client.get("/api/v1/health").json()), HealthResponse)
    assert all(
        isinstance(PlantResponse.model_validate(item), PlantResponse)
        for item in client.get("/api/v1/plants").json()
    )
    assert isinstance(
        ForecastResponse.model_validate(
            client.get(f"/api/v1/plants/{PLANT_ID}/forecast", params={"date": DATE}).json()
        ),
        ForecastResponse,
    )
    assert all(
        isinstance(MeasurementRecord.model_validate(item), MeasurementRecord)
        for item in client.get(
            f"/api/v1/plants/{PLANT_ID}/measurements", params={"date": DATE}
        ).json()
    )
    assert isinstance(
        MeasurementIngestResponse.model_validate(
            client.post(
                f"/api/v1/plants/{PLANT_ID}/measurements", json=[VALID_RECORD]
            ).json()
        ),
        MeasurementIngestResponse,
    )
    assert all(
        isinstance(PlantHealthRecord.model_validate(item), PlantHealthRecord)
        for item in client.get(f"/api/v1/plants/{PLANT_ID}/health").json()
    )
    assert all(
        isinstance(AlertResponse.model_validate(item), AlertResponse)
        for item in client.get(f"/api/v1/plants/{PLANT_ID}/alerts").json()
    )
    assert isinstance(
        ModelHealthResponse.model_validate(
            client.get(f"/api/v1/plants/{PLANT_ID}/model-health").json()
        ),
        ModelHealthResponse,
    )


def test_existing_error_behavior_is_preserved(monkeypatch) -> None:
    """Unknown plants, invalid inputs, and non-mock mode retain their status codes."""
    monkeypatch.setenv("MOCK", "1")
    assert client.get("/api/v1/plants/unknown/forecast", params={"date": DATE}).status_code == 404
    assert client.get(f"/api/v1/plants/{PLANT_ID}/forecast", params={"date": "bad"}).status_code == 422
    assert client.post(f"/api/v1/plants/{PLANT_ID}/measurements", json=[]).status_code == 422
    assert client.post("/api/v1/plants/unknown/measurements", json=[VALID_RECORD]).status_code == 404

    monkeypatch.setenv("MOCK", "0")
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/plants").status_code == 503
    assert client.get(f"/api/v1/plants/{PLANT_ID}/health").status_code == 503


@pytest.mark.parametrize(
    "path",
    (
        f"/api/v1/plants/unknown/forecast",
        f"/api/v1/plants/unknown/measurements",
        f"/api/v1/plants/unknown/health",
        f"/api/v1/plants/unknown/alerts",
        f"/api/v1/plants/unknown/model-health",
    ),
)
def test_unknown_plants_are_rejected_across_routes(monkeypatch, path: str) -> None:
    """All plant-specific GET routes preserve the 404 behavior."""
    monkeypatch.setenv("MOCK", "1")
    params = {"date": DATE} if path.endswith(("forecast", "measurements")) else {}
    assert client.get(path, params=params).status_code == 404


@pytest.mark.parametrize(
    "record, expected_status",
    (
        ({"power_kw": 0.0, "poa_wm2": 0.0, "quality_flag": "ok"}, 422),
        ({**VALID_RECORD, "ts_utc": "not-a-timestamp"}, 422),
        ({**VALID_RECORD, "quality_flag": "invalid"}, 422),
        ({**VALID_RECORD, "temp_module_c": "not-a-number"}, 422),
        ({**VALID_RECORD, "unexpected": 1}, 422),
        ({**VALID_RECORD, "quality_flag": "missing", "power_kw": 1.0}, 422),
        ({**VALID_RECORD, "quality_flag": "ok", "power_kw": None}, 422),
        ({**VALID_RECORD, "quality_flag": "ok", "poa_wm2": None}, 422),
        ({**VALID_RECORD, "quality_flag": "ok", "power_kw": None, "poa_wm2": None}, 422),
        ({**VALID_RECORD, "ts_utc": "2024-01-01T02:00:00+02:00"}, 202),
    ),
)
def test_measurement_batch_validation_is_preserved(
    monkeypatch, record: dict[str, object], expected_status: int
) -> None:
    """Measurement records follow the existing schema and provider validation rules."""
    monkeypatch.setenv("MOCK", "1")
    response = client.post(
        f"/api/v1/plants/{PLANT_ID}/measurements", json=[record]
    )
    assert response.status_code == expected_status


@pytest.mark.parametrize(
    "quality_flag, power_kw, poa_wm2, should_accept",
    (
        ("missing", None, None, True),
        ("missing", None, 120.0, False),
        ("missing", 100.0, None, False),
        ("missing", 100.0, 120.0, False),
        ("ok", 100.0, 120.0, True),
        ("ok", None, 120.0, False),
        ("ok", 100.0, None, False),
        ("ok", None, None, False),
    ),
)
def test_measurement_quality_readings_validate_independently(
    quality_flag: str,
    power_kw: float | None,
    poa_wm2: float | None,
    should_accept: bool,
) -> None:
    """Validate missing and valid readings against both fields independently."""
    values = {
        "ts_utc": "2024-01-01T00:00:00Z",
        "power_kw": power_kw,
        "poa_wm2": poa_wm2,
        "quality_flag": quality_flag,
    }
    if should_accept:
        assert isinstance(MeasurementRecord.model_validate(values), MeasurementRecord)
    else:
        with pytest.raises(ValueError):
            MeasurementRecord.model_validate(values)


def _batch_records(count: int) -> list[dict[str, object]]:
    """Build a valid batch with unique UTC timestamps for HTTP tests."""
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    return [
        {**VALID_RECORD, "ts_utc": (start + timedelta(hours=index)).isoformat().replace("+00:00", "Z")}
        for index in range(count)
    ]


def test_guarded_routes_return_503_when_mock_is_disabled(monkeypatch) -> None:
    """All seven provider-backed routes fail through their HTTP guard in non-mock mode."""
    monkeypatch.setenv("MOCK", "0")
    assert client.get("/api/v1/plants").status_code == 503
    assert client.get(f"/api/v1/plants/{PLANT_ID}/forecast", params={"date": DATE}).status_code == 503
    assert client.get(f"/api/v1/plants/{PLANT_ID}/measurements", params={"date": DATE}).status_code == 503
    assert client.post(f"/api/v1/plants/{PLANT_ID}/measurements", json=[VALID_RECORD]).status_code == 503
    assert client.get(f"/api/v1/plants/{PLANT_ID}/health", params={"days": 30}).status_code == 503
    assert client.get(f"/api/v1/plants/{PLANT_ID}/alerts", params={"limit": 20}).status_code == 503
    assert client.get(f"/api/v1/plants/{PLANT_ID}/model-health", params={"days": 7}).status_code == 503
    assert client.get("/api/v1/health").status_code == 200


def test_measurement_batch_size_boundaries_are_enforced_over_http(monkeypatch) -> None:
    """The documented 1,000-record maximum is accepted, while 1,001 is rejected."""
    monkeypatch.setenv("MOCK", "1")
    assert client.post(
        f"/api/v1/plants/{PLANT_ID}/measurements", json=_batch_records(1000)
    ).status_code == 202
    assert client.post(
        f"/api/v1/plants/{PLANT_ID}/measurements", json=_batch_records(1001)
    ).status_code == 422
