"""Contract verification tests for docs/openapi.json (Room 6 API contract)."""

import json
from pathlib import Path

from openapi_spec_validator import validate_spec

from api.main import app


def test_openapi_contract_validity(repo_root: Path) -> None:
    """Verify the frozen contract is valid OpenAPI 3.0.3."""
    openapi_path = repo_root / "docs" / "openapi.json"
    assert openapi_path.exists(), f"Missing OpenAPI contract file at {openapi_path}"

    content = openapi_path.read_text(encoding="utf-8")
    data = json.loads(content)

    assert data["openapi"] == "3.0.3"
    assert "paths" in data, "Missing paths section in openapi.json"
    expected_operations = {
        "/api/v1/health": {"get"},
        "/api/v1/plants": {"get"},
        "/api/v1/plants/{id}/forecast": {"get"},
        "/api/v1/plants/{id}/measurements": {"get", "post"},
        "/api/v1/plants/{id}/health": {"get"},
        "/api/v1/plants/{id}/alerts": {"get"},
        "/api/v1/plants/{id}/model-health": {"get"},
    }

    for endpoint, methods in expected_operations.items():
        assert endpoint in data["paths"], f"Missing required analytical endpoint in contract: {endpoint}"
        assert set(data["paths"][endpoint]) == methods


def test_openapi_contract_is_valid(repo_root: Path) -> None:
    """Independently validate the frozen contract as OpenAPI 3.0.3."""
    openapi_path = repo_root / "docs" / "openapi.json"
    data = json.loads(openapi_path.read_text(encoding="utf-8"))
    validate_spec(data)


def test_contract_and_generated_schema_have_required_api_parity(repo_root: Path) -> None:
    """Check agreed metadata, enum, required, nullable, and batch constraints only."""
    contract = json.loads(
        (repo_root / "docs" / "openapi.json").read_text(encoding="utf-8")
    )
    generated = app.openapi()

    assert contract["openapi"] == generated["openapi"] == "3.0.3"
    assert contract["info"]["title"] == generated["info"]["title"]
    assert contract["info"]["version"] == generated["info"]["version"]
    assert contract["servers"] == generated["servers"]

    contract_measurement = contract["paths"]["/api/v1/plants/{id}/measurements"]["get"][
        "responses"
    ]["200"]["content"]["application/json"]["schema"]["items"]
    generated_measurement = generated["components"]["schemas"]["MeasurementRecord"]
    assert set(contract_measurement["required"]) == set(generated_measurement["required"])
    assert set(contract_measurement["properties"]["quality_flag"]["enum"]) == {
        "ok",
        "interpolated",
        "missing",
        "fault_suspect",
        "out_of_range",
    }
    assert contract_measurement["properties"]["quality_flag"]["enum"] == generated_measurement[
        "properties"
    ]["quality_flag"]["enum"]

    forecast_item = contract["paths"]["/api/v1/plants/{id}/forecast"]["get"]["responses"][
        "200"
    ]["content"]["application/json"]["schema"]["properties"]["forecast"]["items"]
    generated_forecast = generated["components"]["schemas"]["ForecastPoint"]
    for field in ("raw_model_kw", "guardrail_activated"):
        assert forecast_item["properties"][field]["nullable"] is True
        assert generated_forecast["properties"][field]["nullable"] is True

    health_item = contract["paths"]["/api/v1/plants/{id}/health"]["get"]["responses"]["200"][
        "content"
    ]["application/json"]["schema"]["items"]
    generated_health = generated["components"]["schemas"]["PlantHealthRecord"]
    for field in ("pr_tc_daily", "pr_smooth"):
        assert health_item["properties"][field]["nullable"] is True
        assert generated_health["properties"][field]["nullable"] is True

    model_health = contract["paths"]["/api/v1/plants/{id}/model-health"]["get"]["responses"][
        "200"
    ]["content"]["application/json"]["schema"]
    generated_model_health = generated["components"]["schemas"]["ModelHealthResponse"]
    assert model_health["properties"]["nmae_pct"]["nullable"] is True
    assert generated_model_health["properties"]["nmae_pct"]["nullable"] is True

    contract_batch = contract["paths"]["/api/v1/plants/{id}/measurements"]["post"][
        "requestBody"
    ]["content"]["application/json"]["schema"]
    generated_batch = generated["paths"]["/api/v1/plants/{id}/measurements"]["post"][
        "requestBody"
    ]["content"]["application/json"]["schema"]
    assert contract_batch["minItems"] == generated_batch["minItems"] == 1
    assert contract_batch["maxItems"] == generated_batch["maxItems"] == 1000
