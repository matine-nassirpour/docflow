"""Create documents and processing jobs tables."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def create_documents_table() -> None:
    """Create the documents table."""
    op.create_table(
        "documents",
        sa.Column(
            "id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "original_filename",
            sa.String(length=255),
            nullable=False,
        ),
        sa.Column(
            "storage_path",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "document_type",
            sa.Enum(
                "EXCEL",
                "PDF",
                "IMAGE",
                name="document_type",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "mime_type",
            sa.String(length=100),
            nullable=False,
        ),
        sa.Column(
            "size_bytes",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "size_bytes > 0",
            name="ck_documents_size_positive",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_path"),
    )


def create_processing_jobs_table() -> None:
    """Create the processing jobs table."""
    op.create_table(
        "processing_jobs",
        sa.Column(
            "id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "document_id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "parent_job_id",
            sa.Uuid(),
            nullable=True,
        ),
        sa.Column(
            "celery_task_id",
            sa.Uuid(),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "QUEUED",
                "PROCESSING",
                "RETRYING",
                "SUCCEEDED",
                "FAILED",
                "REJECTED",
                name="job_status",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="QUEUED",
            nullable=False,
        ),
        sa.Column(
            "attempt_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "worker_name",
            sa.String(length=255),
            nullable=True,
        ),
        sa.Column(
            "result",
            postgresql.JSONB(none_as_null=True),
            nullable=True,
        ),
        sa.Column(
            "error_code",
            sa.String(length=100),
            nullable=True,
        ),
        sa.Column(
            "error_message",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "finished_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "duration_ms",
            sa.Integer(),
            nullable=True,
        ),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name="ck_processing_jobs_attempt_count",
        ),
        sa.CheckConstraint(
            "duration_ms >= 0",
            name="ck_processing_jobs_duration",
        ),
        sa.CheckConstraint(
            "parent_job_id IS NULL OR parent_job_id <> id",
            name="ck_processing_jobs_parent",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name="fk_processing_jobs_document_id",
        ),
        sa.ForeignKeyConstraint(
            ["parent_job_id"],
            ["processing_jobs.id"],
            name="fk_processing_jobs_parent_job_id",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("celery_task_id"),
    )


def create_processing_jobs_indexes() -> None:
    """Create indexes for processing job queries."""
    op.create_index(
        "ix_processing_jobs_status_created_at",
        "processing_jobs",
        ["status", "created_at"],
    )

    op.create_index(
        "ix_processing_jobs_document_id_created_at",
        "processing_jobs",
        ["document_id", "created_at"],
    )

    op.create_index(
        "ix_processing_jobs_parent_job_id",
        "processing_jobs",
        ["parent_job_id"],
    )


def upgrade() -> None:
    """Create the initial database schema."""
    create_documents_table()
    create_processing_jobs_table()
    create_processing_jobs_indexes()


def downgrade() -> None:
    """Remove the initial database schema."""
    op.drop_table("processing_jobs")
    op.drop_table("documents")
