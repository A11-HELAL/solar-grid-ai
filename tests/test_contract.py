"""Contract verification tests for docs/openapi.json (Room 6 API contract)."""

import json
from pathlib import Path

import pytest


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


def test_openapi_contract_is_valid_with_optional_validator(repo_root: Path) -> None:
    """Validate the frozen contract when the optional validator is installed."""
    openapi_path = repo_root / "docs" / "openapi.json"
    data = json.loads(openapi_path.read_text(encoding="utf-8"))
    openapi_validator = pytest.importorskip(
        "openapi_spec_validator",
        reason="Optional independent OpenAPI validation dependency is not installed.",
    )
    openapi_validator.validate_spec(data)
