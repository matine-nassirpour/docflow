from socket import gethostname

import pytest

from backend.infrastructure.messaging.tasks import run_probe

pytestmark = pytest.mark.unit


def test_probe_returns_execution_metadata() -> None:
    result = run_probe("unit-test")

    assert result["label"] == "unit-test"
    assert result["worker"] == gethostname()


def test_probe_reports_valid_timestamps() -> None:
    result = run_probe("unit-test", delay_seconds=0)

    started_ns = result["started_ns"]
    finished_ns = result["finished_ns"]
    duration_ms = result["duration_ms"]

    assert isinstance(started_ns, int)
    assert isinstance(finished_ns, int)
    assert isinstance(duration_ms, int)

    assert finished_ns >= started_ns
    assert duration_ms >= 0


@pytest.mark.parametrize("delay_seconds", [-1, 6])
def test_probe_rejects_invalid_delays(
    delay_seconds: int,
) -> None:
    with pytest.raises(
        ValueError,
        match="Probe delay must be between 0 and 5 seconds",
    ):
        _ = run_probe("unit-test", delay_seconds)
