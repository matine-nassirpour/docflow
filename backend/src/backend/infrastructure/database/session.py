from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from backend.core.config import DatabaseSettings


def create_database_engine(settings: DatabaseSettings) -> Engine:
    """Create the PostgreSQL database engine."""
    return create_engine(
        settings.build_url(),
        pool_pre_ping=True,
        connect_args={"options": "-c timezone=UTC"},
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a factory for independent database sessions."""
    return sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )
