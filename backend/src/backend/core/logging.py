import json
import logging
from contextvars import ContextVar
from datetime import UTC, datetime
from logging.config import dictConfig
from socket import gethostname
from uuid import UUID

from backend.core.config import ObservabilitySettings

request_id_context: ContextVar[str | None] = ContextVar(
    "request_id",
    default=None,
)

task_id_context: ContextVar[str | None] = ContextVar(
    "task_id",
    default=None,
)

CONTEXT_FIELDS = (
    "request_id",
    "task_id",
    "job_id",
    "document_id",
    "parent_job_id",
    "job_status",
    "attempt_count",
    "duration_ms",
    "method",
    "route",
    "status_code",
    "error_code",
    "error_type",
    "dependency",
    "response_started",
    "response_completed",
)


def normalize_identifier(value: object) -> str | None:
    """Accept only valid UUID identifiers for log correlation."""
    if not isinstance(value, str):
        return None

    try:
        return str(UUID(value))
    except ValueError:
        return None


class JsonLogFormatter(logging.Formatter):
    """Serialize application events using an explicit field allowlist."""

    def __init__(self, service: str) -> None:
        super().__init__()
        self._service = service
        self._hostname = gethostname()

    def format(self, record: logging.LogRecord) -> str:
        """Return a single JSON log event."""
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(
                record.created,
                tz=UTC,
            ).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "service": self._service,
            "hostname": self._hostname,
            "logger": record.name,
            "message": (
                record.getMessage()
                if record.name.startswith("backend.")
                else "Third-party log event"
            ),
        }

        request_id = request_id_context.get()
        task_id = task_id_context.get()

        if request_id is not None:
            payload["request_id"] = request_id

        if task_id is not None:
            payload["task_id"] = task_id

        for field in CONTEXT_FIELDS:
            value: object = getattr(record, field, None)

            if isinstance(value, (str, int, float, bool)):
                payload[field] = value

        if record.exc_info is not None:
            exception_type = record.exc_info[0]

            if exception_type is not None:
                payload["error_type"] = exception_type.__name__

        return json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
        )


def configure_logging(service: str) -> None:
    """Install structured logging for the current process."""
    settings = ObservabilitySettings()

    dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "json": {
                    "()": JsonLogFormatter,
                    "service": service,
                },
            },
            "handlers": {
                "stdout": {
                    "class": "logging.StreamHandler",
                    "formatter": "json",
                    "stream": "ext://sys.stdout",
                },
            },
            "root": {
                "handlers": ["stdout"],
                "level": settings.log_level,
            },
            "loggers": {
                "uvicorn": {
                    "handlers": [],
                    "level": settings.log_level,
                    "propagate": True,
                },
                "uvicorn.error": {
                    "handlers": [],
                    "level": settings.log_level,
                    "propagate": True,
                },
                "uvicorn.access": {
                    "handlers": [],
                    "level": "CRITICAL",
                    "propagate": False,
                },
                "celery": {
                    "handlers": [],
                    "level": settings.log_level,
                    "propagate": True,
                },
                "celery.task": {
                    "handlers": [],
                    "level": settings.log_level,
                    "propagate": True,
                },
            },
        }
    )
