import json
import logging
from collections.abc import AsyncGenerator, Iterator
from contextlib import asynccontextmanager
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.core.logging import (
    JsonLogFormatter,
    request_id_context,
)
from backend.main import create_app

pytestmark = pytest.mark.unit


@asynccontextmanager
async def isolated_lifespan(
    _application: FastAPI,
) -> AsyncGenerator[None]:
    yield


@pytest.fixture
def client() -> Iterator[TestClient]:
    application = create_app(
        app_lifespan=isolated_lifespan,
    )

    @application.get(
        "/test/context/{value}",
        include_in_schema=False,
    )
    def context_route(
        value: str,
    ) -> dict[str, str | None]:
        return {
            "value": value,
            "request_id": request_id_context.get(),
        }

    @application.get(
        "/test/validation/{identifier}",
        include_in_schema=False,
    )
    def validation_route(
        identifier: UUID,
    ) -> dict[str, str]:
        return {"identifier": str(identifier)}

    @application.get(
        "/test/failure",
        include_in_schema=False,
    )
    def failure_route() -> None:
        raise RuntimeError("Private diagnostic information")

    with TestClient(
        application,
        raise_server_exceptions=False,
    ) as test_client:
        yield test_client


def test_request_id_is_returned(
    client: TestClient,
) -> None:
    response = client.get("/health/live")

    assert response.status_code == 200

    request_id = response.headers["X-Request-ID"]

    assert str(UUID(request_id)) == request_id


def test_request_ids_are_unique(
    client: TestClient,
) -> None:
    first = client.get("/health")
    second = client.get("/health")

    assert first.headers["X-Request-ID"] != second.headers["X-Request-ID"]


def test_untrusted_client_request_id_is_ignored(
    client: TestClient,
) -> None:
    response = client.get(
        "/health",
        headers={"X-Request-ID": "untrusted-value"},
    )

    assert response.headers["X-Request-ID"] != "untrusted-value"

    _ = UUID(response.headers["X-Request-ID"])


def test_context_is_visible_inside_sync_endpoint(
    client: TestClient,
) -> None:
    response = client.get("/test/context/sample")

    assert response.status_code == 200

    assert response.json()["request_id"] == (response.headers["X-Request-ID"])


def test_http_request_is_logged(
    client: TestClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(
        logging.INFO,
        logger="backend.api.middleware",
    ):
        response = client.get(
            "/test/context/private-value",
            params={"search": "private-query"},
        )

    records = [
        record
        for record in caplog.records
        if record.getMessage() == "HTTP request finished"
    ]

    assert len(records) == 1

    serialized = JsonLogFormatter("api").format(records[0])

    payload = json.loads(serialized)

    assert payload["method"] == "GET"
    assert payload["route"] == "/test/context/{value}"
    assert payload["status_code"] == 200
    assert payload["duration_ms"] >= 0
    assert payload["response_started"] is True
    assert payload["response_completed"] is True

    assert payload["request_id"] == (response.headers["X-Request-ID"])

    assert "private-value" not in serialized
    assert "private-query" not in serialized


@pytest.mark.parametrize(
    ("path", "expected_status"),
    [
        ("/unknown-endpoint", 404),
        ("/test/validation/not-a-uuid", 422),
        ("/test/failure", 500),
    ],
)
def test_error_responses_include_request_id(
    client: TestClient,
    path: str,
    expected_status: int,
) -> None:
    response = client.get(path)

    assert response.status_code == expected_status

    _ = UUID(response.headers["X-Request-ID"])

    assert "Private diagnostic information" not in response.text


def test_unexpected_error_is_correlated(
    client: TestClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO):
        response = client.get("/test/failure")

    assert response.status_code == 500

    formatter = JsonLogFormatter("api")

    events = [
        json.loads(formatter.format(record))
        for record in caplog.records
        if record.getMessage()
        in {
            "HTTP request finished",
            "Unexpected API error",
        }
    ]

    assert len(events) == 2

    assert {event["request_id"] for event in events} == {
        response.headers["X-Request-ID"]
    }
