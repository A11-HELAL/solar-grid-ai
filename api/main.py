"""FastAPI entry point exposing the deterministic analytical API."""

from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

from .routes.alerts import router as alerts_router
from .routes.forecast import router as forecast_router
from .routes.health import router as health_router
from .routes.measurements import router as measurements_router
from .routes.model_health import router as model_health_router
from .routes.plant_health import router as plant_health_router
from .routes.plants import router as plants_router


app = FastAPI(
    title="Solar-Grid AI Analytical API",
    version="1.1.0",
    description="Read-only analytical API for solar forecasting and plant health intelligence.",
)


def _openapi_30_compatible(value: Any) -> Any:
    """Convert Pydantic's nullable JSON Schema form to OpenAPI 3.0 form."""
    if isinstance(value, list):
        return [_openapi_30_compatible(item) for item in value]
    if not isinstance(value, dict):
        return value

    converted = {key: _openapi_30_compatible(item) for key, item in value.items()}
    for exclusive_key, bound_key in (
        ("exclusiveMinimum", "minimum"),
        ("exclusiveMaximum", "maximum"),
    ):
        bound = converted.get(exclusive_key)
        if isinstance(bound, (int, float)) and not isinstance(bound, bool):
            converted[bound_key] = bound
            converted[exclusive_key] = True

    alternatives = converted.get("anyOf")
    if isinstance(alternatives, list) and len(alternatives) == 2:
        non_null = [item for item in alternatives if item != {"type": "null"}]
        has_null = len(non_null) == 1 and len(alternatives) == 2
        if has_null:
            converted.pop("anyOf")
            converted.update(non_null[0])
            converted["nullable"] = True
    return converted


def _custom_openapi() -> dict[str, Any]:
    """Build the repository's OpenAPI 3.0.3-compatible contract."""
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
        servers=[
            {
                "url": "http://localhost:8000",
                "description": "Local development server",
            }
        ],
    )
    schema = _openapi_30_compatible(schema)
    schema["openapi"] = "3.0.3"
    app.openapi_schema = schema
    return schema


app.openapi = _custom_openapi


app.include_router(health_router)
app.include_router(plants_router)
app.include_router(forecast_router)
app.include_router(measurements_router)
app.include_router(plant_health_router)
app.include_router(alerts_router)
app.include_router(model_health_router)
