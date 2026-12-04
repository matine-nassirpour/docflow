import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration


@pytest.mark.parametrize(
    "scenario",
    [
        "pdf",
        "excel",
        "image",
        "rejected",
        "retry",
        "exhausted",
        "duplicate",
    ],
)
def test_distributed_document_workflow(
    scenario: str,
) -> None:
    docker = shutil.which("docker")
    assert docker is not None, "Docker CLI is required"

    repository = Path(__file__).resolve().parents[3]

    script = Path(__file__).with_name("workflow_scenarios.py")

    completed = subprocess.run(  # noqa: S603
        [
            docker,
            "compose",
            "exec",
            "-T",
            "backend",
            "python",
            "-",
            scenario,
        ],
        input=script.read_text(encoding="utf-8"),
        cwd=repository,
        capture_output=True,
        text=True,
        check=False,
        timeout=180,
    )

    assert completed.returncode == 0, (
        f"Scenario: {scenario}\n"
        f"STDOUT:\n{completed.stdout}\n"
        f"STDERR:\n{completed.stderr}"
    )
