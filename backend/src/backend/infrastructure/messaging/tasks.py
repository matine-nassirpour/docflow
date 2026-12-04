from socket import gethostname
from time import monotonic_ns, sleep

PROBE_TASK_NAME = "docflow.probe"
MAX_PROBE_DELAY_SECONDS = 5


def run_probe(
    label: str,
    delay_seconds: int = 0,
) -> dict[str, str | int]:
    """Execute a bounded diagnostic task."""
    if not 0 <= delay_seconds <= MAX_PROBE_DELAY_SECONDS:
        raise ValueError("Probe delay must be between 0 and 5 seconds")

    started_ns = monotonic_ns()

    sleep(delay_seconds)

    finished_ns = monotonic_ns()

    return {
        "label": label,
        "worker": gethostname(),
        "started_ns": started_ns,
        "finished_ns": finished_ns,
        "duration_ms": (finished_ns - started_ns) // 1_000_000,
    }
