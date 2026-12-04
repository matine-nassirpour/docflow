from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING

from sqlalchemy import text
from sqlalchemy.orm import Session

if TYPE_CHECKING:
    from collections.abc import Generator
    from uuid import UUID

    from sqlalchemy import Engine


@contextmanager
def locked_job_session(
    engine: Engine,
    job_id: UUID,
) -> Generator[Session]:
    """Hold an exclusive job lock across short transactions."""
    lock_key = int.from_bytes(
        job_id.bytes[:8],
        byteorder="big",
        signed=True,
    )

    with engine.connect() as connection:
        connection.detach()

        _ = connection.execute(
            text("SELECT pg_advisory_lock(:lock_key)"),
            {"lock_key": lock_key},
        )

        connection.commit()

        with Session(
            bind=connection,
            expire_on_commit=False,
        ) as session:
            yield session
