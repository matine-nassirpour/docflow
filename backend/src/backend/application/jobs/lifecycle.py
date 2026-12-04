import errno

from backend.domain.enums import JobStatus

MAX_RETRIES = 3
MAX_ATTEMPTS = MAX_RETRIES + 1

TERMINAL_STATUSES = frozenset(
    {
        JobStatus.SUCCEEDED,
        JobStatus.FAILED,
        JobStatus.REJECTED,
    }
)

TRANSIENT_IO_ERRORS = frozenset(
    {
        errno.EAGAIN,
        errno.EBUSY,
        errno.EINTR,
        errno.ESTALE,
        errno.ETIMEDOUT,
    }
)


def is_terminal(status: JobStatus) -> bool:
    """Return whether a processing job has reached a final state."""
    return status in TERMINAL_STATUSES


def is_transient_io_error(error: OSError) -> bool:
    """Identify explicitly retryable storage failures."""
    return isinstance(error, FileNotFoundError) or error.errno in TRANSIENT_IO_ERRORS
