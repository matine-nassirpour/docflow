from datetime import datetime
from uuid import UUID, uuid4

from pydantic import JsonValue
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.domain.enums import DocumentType, JobStatus
from backend.infrastructure.database.base import Base


class Document(Base):
    """Metadata of an uploaded document."""

    __tablename__ = "documents"

    __table_args__ = (
        CheckConstraint(
            "size_bytes > 0",
            name="ck_documents_size_positive",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4,
    )

    original_filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    storage_path: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        unique=True,
    )

    document_type: Mapped[DocumentType] = mapped_column(
        Enum(
            DocumentType,
            name="document_type",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
        ),
        nullable=False,
    )

    mime_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    size_bytes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class ProcessingJob(Base):
    """Persistent business state of a document processing job."""

    __tablename__ = "processing_jobs"

    __table_args__ = (
        CheckConstraint(
            "attempt_count >= 0",
            name="ck_processing_jobs_attempt_count",
        ),
        CheckConstraint(
            "duration_ms >= 0",
            name="ck_processing_jobs_duration",
        ),
        CheckConstraint(
            "parent_job_id IS NULL OR parent_job_id <> id",
            name="ck_processing_jobs_parent",
        ),
        Index(
            "ix_processing_jobs_status_created_at",
            "status",
            "created_at",
        ),
        Index(
            "ix_processing_jobs_document_id_created_at",
            "document_id",
            "created_at",
        ),
        Index(
            "ix_processing_jobs_parent_job_id",
            "parent_job_id",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4,
    )

    document_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "documents.id",
            name="fk_processing_jobs_document_id",
        ),
        nullable=False,
    )

    parent_job_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "processing_jobs.id",
            name="fk_processing_jobs_parent_job_id",
        ),
        nullable=True,
    )

    celery_task_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        nullable=True,
        unique=True,
    )

    status: Mapped[JobStatus] = mapped_column(
        Enum(
            JobStatus,
            name="job_status",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
        ),
        nullable=False,
        default=JobStatus.QUEUED,
        server_default=JobStatus.QUEUED.value,
    )

    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    worker_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    result: Mapped[dict[str, JsonValue] | None] = mapped_column(
        JSONB(none_as_null=True),
        nullable=True,
    )

    error_code: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    duration_ms: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
