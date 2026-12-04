import pytest
from fastapi.testclient import TestClient

from backend.main import create_app

pytestmark = pytest.mark.unit


def test_health_endpoint_returns_ok() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_application_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOCFLOW_APP_NAME", "DocFlow Test")
    monkeypatch.setenv("DOCFLOW_APP_VERSION", "1.0.0")

    application = create_app()

    assert application.title == "DocFlow Test"
    assert application.version == "1.0.0"


def test_swagger_documentation_is_available() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/docs")

    assert response.status_code == 200


def test_openapi_specification_is_available() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/openapi.json")

    assert response.status_code == 200
    assert "/health" in response.json()["paths"]


def test_unknown_endpoint_returns_not_found() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/unknown")

    assert response.status_code == 404
