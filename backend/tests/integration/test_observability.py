from pathlib import Path

import httpx2
import pytest

from backend.core.config import (
    CelerySettings,
    DatabaseSettings,
    ObservabilitySettings,
    StorageSettings,
)
from backend.infrastructure.monitoring.readiness import (
    create_readiness_service,
)

pytestmark = pytest.mark.integration

BASE_URL = "http://127.0.0.1:8000"
FLOWER_URL = "http://127.0.0.1:5555"


def test_real_infrastructure_probes(
    tmp_path: Path,
) -> None:
    service = create_readiness_service(
        DatabaseSettings(),
        CelerySettings(),
        StorageSettings(root_path=tmp_path),
        ObservabilitySettings(),
    )

    assert service.check() == {
        "postgres": True,
        "rabbitmq": True,
        "redis": True,
        "storage": True,
    }

    assert list(tmp_path.iterdir()) == []


def test_real_liveness_endpoint() -> None:
    with httpx2.Client(
        base_url=BASE_URL,
        timeout=30,
    ) as client:
        response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_real_readiness_endpoint() -> None:
    with httpx2.Client(
        base_url=BASE_URL,
        timeout=30,
    ) as client:
        response = client.get("/health/ready")

    assert response.status_code == 200

    assert response.json() == {
        "status": "ready",
        "dependencies": {
            "postgres": True,
            "rabbitmq": True,
            "redis": True,
            "storage": True,
        },
    }


def test_flower_healthcheck() -> None:
    with httpx2.Client(
        base_url=FLOWER_URL,
        timeout=10,
    ) as client:
        response = client.get("/healthcheck")

    assert response.status_code == 200


def test_openapi_documents_health_endpoints() -> None:
    with httpx2.Client(
        base_url=BASE_URL,
        timeout=30,
    ) as client:
        response = client.get("/openapi.json")

    assert response.status_code == 200

    paths = response.json()["paths"]

    assert "/health" in paths
    assert "/health/live" in paths
    assert "/health/ready" in paths

    assert "503" in paths["/health/ready"]["get"]["responses"]
