import json
import shutil
import subprocess
from io import BytesIO
from pathlib import Path
from time import monotonic, sleep
from typing import cast
from uuid import UUID, uuid4

import httpx2
import pytest
from PIL import Image

pytestmark = pytest.mark.integration

BASE_URL = "http://127.0.0.1:8000"
POLL_TIMEOUT_SECONDS = 60
POLL_INTERVAL_SECONDS = 0.1


def create_image_content() -> bytes:
    with (
        Image.new("RGB", (800, 400), color="blue") as image,
        BytesIO() as output,
    ):
        image.save(output, format="PNG")
        return output.getvalue()


def wait_for_completion(
    client: httpx2.Client,
    job_id: UUID,
) -> dict[str, object]:
    deadline = monotonic() + POLL_TIMEOUT_SECONDS

    while monotonic() < deadline:
        response = client.get(f"/api/v1/jobs/{job_id}")

        _ = response.raise_for_status()
        payload = response.json()

        if payload["status"] == "SUCCEEDED":
            return payload

        if payload["status"] in {
            "FAILED",
            "REJECTED",
        }:
            pytest.fail(f"Unexpected terminal result: {payload}")

        sleep(POLL_INTERVAL_SECONDS)

    raise TimeoutError(f"Job {job_id} did not complete")


def read_distributed_logs() -> list[dict[str, object]]:
    """Read recent structured events from the API and workers."""
    docker = shutil.which("docker")
    assert docker is not None, "Docker CLI is required"

    repository = Path(__file__).resolve().parents[3]

    completed = subprocess.run(  # noqa: S603
        [
            docker,
            "compose",
            "logs",
            "--no-color",
            "--no-log-prefix",
            "--since",
            "2m",
            "backend",
            "worker-1",
            "worker-2",
        ],
        cwd=repository,
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )

    events: list[dict[str, object]] = []

    for line in completed.stdout.splitlines():
        try:
            payload: object = json.loads(line)
        except json.JSONDecodeError:
            continue

        if isinstance(payload, dict):
            events.append(cast("dict[str, object]", payload))

    return events


def assert_distributed_correlation(
    job_id: UUID,
    request_id: str,
) -> None:
    """Verify HTTP correlation across real Docker processes."""
    expected = {
        "Document and job persisted",
        "Job task published",
        "Document task started",
        "Job attempt claimed",
        "Job outcome persisted",
        "Document task completed",
    }

    deadline = monotonic() + 15
    identifier = str(job_id)

    while monotonic() < deadline:
        events = read_distributed_logs()

        correlated = [
            event
            for event in events
            if event.get("job_id") == identifier
            and event.get("request_id") == request_id
        ]

        messages = {event.get("message") for event in correlated}

        if expected.issubset(messages):
            assert any(event.get("service") == "api" for event in correlated)

            assert any(
                event.get("service") == "celery-worker"
                and event.get("task_id") == identifier
                for event in correlated
            )

            assert any(
                event.get("message") == "Job outcome persisted"
                and event.get("job_status") == "SUCCEEDED"
                for event in correlated
            )

            return

        sleep(0.25)

    pytest.fail(f"Distributed correlation events missing for job {job_id}")


def test_real_http_image_workflow(
    tmp_path: Path,
) -> None:
    filename = f"api-e2e-{uuid4()}.png"

    with httpx2.Client(
        base_url=BASE_URL,
        timeout=30,
    ) as client:
        upload = client.post(
            "/api/v1/documents",
            files={
                "file": (
                    filename,
                    create_image_content(),
                    "image/png",
                )
            },
        )

        assert upload.status_code == 202

        job_id = UUID(upload.json()["job_id"])

        request_id = upload.headers["X-Request-ID"]

        assert str(UUID(request_id)) == request_id

        detail = wait_for_completion(
            client,
            job_id,
        )

        assert detail["status"] == "SUCCEEDED"
        assert detail["attempt_count"] == 1
        assert detail["worker_name"] in {
            "worker-1",
            "worker-2",
        }

        assert_distributed_correlation(
            job_id,
            request_id,
        )

        thumbnail_url = detail["thumbnail_url"]
        assert isinstance(thumbnail_url, str)

        thumbnail = client.get(thumbnail_url)

        assert thumbnail.status_code == 200
        assert thumbnail.headers["content-type"].startswith("image/png")

        path = tmp_path / "thumbnail.png"
        _ = path.write_bytes(thumbnail.content)

        with Image.open(path) as image:
            assert image.format == "PNG"
            assert image.size == (256, 128)
            _ = image.load()

        history = client.get(
            "/api/v1/jobs",
            params={"search": filename},
        )

        assert history.status_code == 200
        assert history.json()["total"] == 1

        statistics = client.get("/api/v1/jobs/stats")

        assert statistics.status_code == 200
        assert statistics.json()["succeeded"] >= 1

        conflict = client.post(f"/api/v1/jobs/{job_id}/retry")

        assert conflict.status_code == 409


def test_real_http_rejects_unsupported_file() -> None:
    with httpx2.Client(
        base_url=BASE_URL,
        timeout=30,
    ) as client:
        response = client.post(
            "/api/v1/documents",
            files={
                "file": (
                    "sample.exe",
                    b"Unsupported sample",
                )
            },
        )

    assert response.status_code == 415
    assert response.json()["code"] == "UNSUPPORTED_FILE_TYPE"


def test_real_http_rejects_empty_file() -> None:
    with httpx2.Client(
        base_url=BASE_URL,
        timeout=30,
    ) as client:
        response = client.post(
            "/api/v1/documents",
            files={"file": ("empty.pdf", b"")},
        )

    assert response.status_code == 400
    assert response.json()["code"] == "EMPTY_FILE"


def test_real_http_rejects_invalid_signature() -> None:
    with httpx2.Client(
        base_url=BASE_URL,
        timeout=30,
    ) as client:
        response = client.post(
            "/api/v1/documents",
            files={
                "file": (
                    "invalid.pdf",
                    b"Not a PDF document",
                )
            },
        )

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_FILE_CONTENT"
