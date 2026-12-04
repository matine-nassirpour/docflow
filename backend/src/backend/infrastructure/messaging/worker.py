from backend.core.config import CelerySettings
from backend.infrastructure.messaging.celery_app import create_celery_app

app = create_celery_app(CelerySettings())
