from celery.signals import setup_logging

from backend.core.config import CelerySettings
from backend.core.logging import configure_logging
from backend.infrastructure.messaging.celery_app import create_celery_app


def configure_worker_logging(**_kwargs: object) -> None:
    """Install DocFlow logging when Celery initializes its loggers."""
    configure_logging("celery-worker")


_ = setup_logging.connect(
    configure_worker_logging,
    weak=False,
)


app = create_celery_app(CelerySettings())
