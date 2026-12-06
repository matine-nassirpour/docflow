from __future__ import annotations

import logging
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

import psycopg
from kombu import Connection
from redis import Redis
from redis.backoff import NoBackoff
from redis.retry import Retry

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from backend.core.config import (
        CelerySettings,
        DatabaseSettings,
        ObservabilitySettings,
        StorageSettings,
    )

logger = logging.getLogger(__name__)

STORAGE_PROBE_CONTENT = b"docflow-readiness"


def check_postgres(
    settings: DatabaseSettings,
    timeout: int,
) -> None:
    """Check PostgreSQL authentication and query execution."""
    with (
        psycopg.connect(
            host=settings.host,
            port=settings.port,
            dbname=settings.db,
            user=settings.user,
            password=settings.password.get_secret_value(),
            connect_timeout=timeout,
            options=f"-c statement_timeout={timeout * 1000}",
        ) as connection,
        connection.cursor() as cursor,
    ):
        _ = cursor.execute("SELECT 1")

        if cursor.fetchone() != (1,):
            raise RuntimeError("Unexpected PostgreSQL probe response")


def check_rabbitmq(
    settings: CelerySettings,
    timeout: int,
) -> None:
    """Check RabbitMQ authentication and AMQP connectivity."""
    with Connection(
        settings.build_broker_url(),
        connect_timeout=timeout,
        transport_options={
            "read_timeout": timeout,
            "write_timeout": timeout,
        },
    ) as connection:
        _ = connection.ensure_connection(max_retries=0)


def check_redis(
    settings: CelerySettings,
    timeout: int,
) -> None:
    """Check Redis connectivity without modifying stored results."""
    with Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=settings.redis_db,
        socket_connect_timeout=timeout,
        socket_timeout=timeout,
        retry=Retry(NoBackoff(), 0),
    ) as client:
        if not client.ping():  # pyright: ignore[reportUnknownMemberType]
            raise RuntimeError("Unexpected Redis probe response")


def check_storage(root_path: Path) -> None:
    """Check shared storage read/write access and cleanup."""
    with TemporaryDirectory(
        prefix=".readiness-",
        dir=root_path,
    ) as directory:
        path = Path(directory) / "probe.bin"

        _ = path.write_bytes(STORAGE_PROBE_CONTENT)

        if path.read_bytes() != STORAGE_PROBE_CONTENT:
            raise OSError("Unexpected storage probe content")


class ReadinessService:
    """Evaluate infrastructure readiness using independent probes."""

    def __init__(
        self,
        probes: Mapping[str, Callable[[], None]],
    ) -> None:
        self._probes = dict(probes)

    def check(self) -> dict[str, bool]:
        """Run all probes and return their availability."""
        results: dict[str, bool] = {}

        for dependency, probe in self._probes.items():
            results[dependency] = self._check_dependency(
                dependency,
                probe,
            )

        return results

    @staticmethod
    def _check_dependency(
        dependency: str,
        probe: Callable[[], None],
    ) -> bool:
        try:
            probe()
        except Exception:
            logger.exception(
                "Readiness dependency unavailable",
                extra={"dependency": dependency},
            )
            return False

        return True


def create_readiness_service(
    database_settings: DatabaseSettings,
    celery_settings: CelerySettings,
    storage_settings: StorageSettings,
    observability_settings: ObservabilitySettings,
) -> ReadinessService:
    """Configure the four infrastructure readiness probes."""
    timeout = observability_settings.readiness_timeout_seconds

    return ReadinessService(
        {
            "postgres": partial(
                check_postgres,
                database_settings,
                timeout,
            ),
            "rabbitmq": partial(
                check_rabbitmq,
                celery_settings,
                timeout,
            ),
            "redis": partial(
                check_redis,
                celery_settings,
                timeout,
            ),
            "storage": partial(
                check_storage,
                storage_settings.root_path.resolve(),
            ),
        }
    )
