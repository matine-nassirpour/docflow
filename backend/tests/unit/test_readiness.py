from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.dependencies import get_readiness_service
from backend.infrastructure.monitoring.readiness import (
    ReadinessService,
    check_storage,
)
from backend.main import create_app

pytestmark = pytest.mark.unit

DEPENDENCIES = (
    "postgres",
    "rabbitmq",
    "redis",
    "storage",
)


def available() -> None:
    """Simulate a successful readiness probe."""


def unavailable() -> None:
    """Simulate an unavailable infrastructure dependency."""
    raise ConnectionError("Private connection diagnostic")


@asynccontextmanager
async def isolated_lifespan(
    _application: FastAPI,
) -> AsyncGenerator[None]:
    yield


def make_application(
    readiness: ReadinessService,
) -> FastAPI:
    application = create_app(
        app_lifespan=isolated_lifespan,
    )

    application.dependency_overrides[get_readiness_service] = lambda: readiness

    return application


def test_all_dependencies_are_available() -> None:
    service = ReadinessService(dict.fromkeys(DEPENDENCIES, available))

    assert service.check() == {
        "postgres": True,
        "rabbitmq": True,
        "redis": True,
        "storage": True,
    }


@pytest.mark.parametrize(
    "failed_dependency",
    DEPENDENCIES,
)
def test_one_dependency_is_unavailable(
    failed_dependency: str,
) -> None:
    service = ReadinessService(
        {
            dependency: (unavailable if dependency == failed_dependency else available)
            for dependency in DEPENDENCIES
        }
    )

    results = service.check()

    assert len(results) == 4
    assert results[failed_dependency] is False

    assert sum(results.values()) == 3


def test_storage_probe_cleans_up_temporary_files(
    tmp_path: Path,
) -> None:
    check_storage(tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_missing_storage_is_unavailable(
    tmp_path: Path,
) -> None:
    missing = tmp_path / "missing"

    service = ReadinessService(
        {
            "storage": partial(
                check_storage,
                missing,
            )
        }
    )

    assert service.check() == {"storage": False}


def test_readiness_endpoint_is_ready() -> None:
    service = ReadinessService(dict.fromkeys(DEPENDENCIES, available))

    application = make_application(service)

    with TestClient(application) as client:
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


@pytest.mark.parametrize(
    "failed_dependency",
    DEPENDENCIES,
)
def test_readiness_endpoint_is_degraded(
    failed_dependency: str,
) -> None:
    service = ReadinessService(
        {
            dependency: (unavailable if dependency == failed_dependency else available)
            for dependency in DEPENDENCIES
        }
    )

    application = make_application(service)

    with TestClient(application) as client:
        readiness = client.get("/health/ready")
        liveness = client.get("/health/live")
        legacy = client.get("/health")

    assert readiness.status_code == 503
    assert readiness.json()["status"] == "not_ready"

    assert readiness.json()["dependencies"][failed_dependency] is False

    assert "Private connection diagnostic" not in (readiness.text)

    assert liveness.status_code == 200
    assert legacy.status_code == 200


def test_empty_readiness_is_not_ready() -> None:
    application = make_application(ReadinessService({}))

    with TestClient(application) as client:
        response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"
