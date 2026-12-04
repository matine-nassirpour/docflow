import errno

import pytest

from backend.application.jobs.lifecycle import (
    MAX_ATTEMPTS,
    MAX_RETRIES,
    is_terminal,
    is_transient_io_error,
)
from backend.domain.enums import JobStatus

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "status",
    [
        JobStatus.SUCCEEDED,
        JobStatus.FAILED,
        JobStatus.REJECTED,
    ],
)
def test_terminal_job_statuses(status: JobStatus) -> None:
    assert is_terminal(status)


@pytest.mark.parametrize(
    "status",
    [
        JobStatus.QUEUED,
        JobStatus.PROCESSING,
        JobStatus.RETRYING,
    ],
)
def test_non_terminal_job_statuses(status: JobStatus) -> None:
    assert not is_terminal(status)


@pytest.mark.parametrize(
    "error",
    [
        FileNotFoundError(),
        OSError(errno.EAGAIN, "Temporary failure"),
        OSError(errno.EBUSY, "Resource busy"),
        OSError(errno.EINTR, "Interrupted operation"),
        OSError(errno.ESTALE, "Stale file handle"),
        OSError(errno.ETIMEDOUT, "Operation timed out"),
    ],
)
def test_transient_storage_errors(error: OSError) -> None:
    assert is_transient_io_error(error)


@pytest.mark.parametrize(
    "error",
    [
        PermissionError(),
        OSError(errno.ENOSPC, "No space left"),
        OSError(errno.EIO, "I/O failure"),
        OSError(),
    ],
)
def test_non_transient_storage_errors(error: OSError) -> None:
    assert not is_transient_io_error(error)


def test_retry_budget() -> None:
    assert MAX_RETRIES == 3
    assert MAX_ATTEMPTS == 4
