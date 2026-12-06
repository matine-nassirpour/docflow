from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection

from backend.core.config import DatabaseSettings
from backend.infrastructure.database.models import Base
from backend.infrastructure.database.session import create_database_engine

config = context.config

if config.config_file_name is not None and config.attributes.get("connection") is None:
    fileConfig(
        config.config_file_name,
        disable_existing_loggers=False,
    )

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Generate migration SQL without connecting to PostgreSQL."""
    context.configure(
        dialect_name="postgresql",
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_with_connection(connection: Connection) -> None:
    """Execute migrations using an existing database connection."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Execute migrations against PostgreSQL."""
    connection = config.attributes.get("connection")

    if isinstance(connection, Connection):
        run_migrations_with_connection(connection)
        return

    if connection is not None:
        raise TypeError("Invalid Alembic database connection")

    engine = create_database_engine(DatabaseSettings())

    try:
        with engine.connect() as database_connection:
            run_migrations_with_connection(database_connection)
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
