from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Index, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import (
    INVESTIGATION_SCHEMA,
    MAX_CONFIDENCE_LABEL_LENGTH,
    MAX_MODEL_NAME_LENGTH,
    MAX_SUBJECT_TYPE_LENGTH,
)
from app.core.db import Base


class Investigation(Base):
    """Persisted investigation record for an incident or issue."""

    __tablename__ = "investigations"
    __table_args__ = (
        CheckConstraint(
            "subject_type IN ('incident', 'issue')",
            name="investigations_subject_type_ck",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'inconclusive', 'failed')",
            name="investigations_status_ck",
        ),
        CheckConstraint(
            "confidence_label IS NULL OR confidence_label IN ('low', 'medium', 'high')",
            name="investigations_confidence_label_ck",
        ),
        Index(
            "uq_investigations_active_subject",
            "workspace_id",
            "subject_type",
            "subject_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'running')"),
        ),
        Index(
            "ix_investigations_subject_created_at",
            "workspace_id",
            "subject_type",
            "subject_id",
            "created_at",
        ),
        {"schema": INVESTIGATION_SCHEMA},
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID]
    project_id: Mapped[UUID]
    subject_type: Mapped[str] = mapped_column(String(MAX_SUBJECT_TYPE_LENGTH))
    subject_id: Mapped[UUID]
    status: Mapped[str] = mapped_column(String(), server_default="pending")
    summary: Mapped[str | None] = mapped_column(Text)
    likely_cause: Mapped[str | None] = mapped_column(Text)
    confidence_label: Mapped[str | None] = mapped_column(String(MAX_CONFIDENCE_LABEL_LENGTH))
    model_name: Mapped[str | None] = mapped_column(String(MAX_MODEL_NAME_LENGTH))
    started_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
