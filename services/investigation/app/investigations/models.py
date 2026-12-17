from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import (
    EMBEDDING_DIMENSIONS,
    INVESTIGATION_SCHEMA,
    MAX_ACTION_TYPE_LENGTH,
    MAX_COLLECTION_STATUS_LENGTH,
    MAX_CONFIDENCE_LABEL_LENGTH,
    MAX_CONTENT_HASH_LENGTH,
    MAX_DOCUMENT_STATUS_LENGTH,
    MAX_DOCUMENT_TITLE_LENGTH,
    MAX_EMBEDDING_MODEL_LENGTH,
    MAX_MODEL_NAME_LENGTH,
    MAX_PRIORITY_LENGTH,
    MAX_SOURCE_TYPE_LENGTH,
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
            "uq_investigations_workspace_project_id",
            "workspace_id",
            "project_id",
            "id",
            unique=True,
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
    subject_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(), server_default="pending")
    summary: Mapped[str | None] = mapped_column(Text)
    likely_cause: Mapped[str | None] = mapped_column(Text)
    confidence_label: Mapped[str | None] = mapped_column(String(MAX_CONFIDENCE_LABEL_LENGTH))
    model_name: Mapped[str | None] = mapped_column(String(MAX_MODEL_NAME_LENGTH))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Evidence(Base):
    """Collected evidence item linked to a tenant-scoped investigation."""

    __tablename__ = "evidence"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "project_id", "investigation_id"],
            [
                f"{INVESTIGATION_SCHEMA}.investigations.workspace_id",
                f"{INVESTIGATION_SCHEMA}.investigations.project_id",
                f"{INVESTIGATION_SCHEMA}.investigations.id",
            ],
            ondelete="CASCADE",
            name="fk_evidence_investigation",
        ),
        CheckConstraint(
            "source_type IN ("
            "'issue', 'alert', 'deployment', 'release', 'incident', "
            "'knowledge_chunk', 'loki', 'prometheus', 'github'"
            ")",
            name="evidence_source_type_ck",
        ),
        CheckConstraint(
            "collection_status IN ('collected', 'unavailable', 'empty')",
            name="evidence_collection_status_ck",
        ),
        CheckConstraint(
            "relevance_score IS NULL OR relevance_score BETWEEN 0 AND 1",
            name="evidence_relevance_score_ck",
        ),
        Index(
            "ix_evidence_investigation_collected_at",
            "investigation_id",
            "collected_at",
        ),
        Index(
            "ix_evidence_workspace_project_source",
            "workspace_id",
            "project_id",
            "source_type",
            "source_record_id",
        ),
        {"schema": INVESTIGATION_SCHEMA},
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID]
    project_id: Mapped[UUID]
    investigation_id: Mapped[UUID]
    source_type: Mapped[str] = mapped_column(String(MAX_SOURCE_TYPE_LENGTH))
    source_record_id: Mapped[UUID | None]
    source_reference: Mapped[str | None] = mapped_column(Text)
    collection_status: Mapped[str] = mapped_column(
        String(MAX_COLLECTION_STATUS_LENGTH),
        server_default="collected",
    )
    evidence_summary: Mapped[str | None] = mapped_column(Text)
    relevance_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    cited_by_llm: Mapped[bool] = mapped_column(Boolean(), server_default=text("false"))
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    evidence_metadata: Mapped[dict[str, object] | None] = mapped_column("metadata", JSONB)


class Recommendation(Base):
    """Proposed remediation or follow-up action for an investigation."""

    __tablename__ = "recommendations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "project_id", "investigation_id"],
            [
                f"{INVESTIGATION_SCHEMA}.investigations.workspace_id",
                f"{INVESTIGATION_SCHEMA}.investigations.project_id",
                f"{INVESTIGATION_SCHEMA}.investigations.id",
            ],
            ondelete="CASCADE",
            name="fk_recommendations_investigation",
        ),
        CheckConstraint(
            "action_type IN ("
            "'rollback', 'config_change', 'code_fix', 'investigate_further', 'other'"
            ")",
            name="recommendations_action_type_ck",
        ),
        # Extended when approval workflows are added
        CheckConstraint(
            "status IN ('proposed')",
            name="recommendations_status_ck",
        ),
        CheckConstraint(
            "priority IS NULL OR priority IN ('low', 'medium', 'high')",
            name="recommendations_priority_ck",
        ),
        Index(
            "ix_recommendations_investigation_id",
            "investigation_id",
        ),
        {"schema": INVESTIGATION_SCHEMA},
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID]
    project_id: Mapped[UUID]
    investigation_id: Mapped[UUID]
    action_type: Mapped[str] = mapped_column(String(MAX_ACTION_TYPE_LENGTH))
    description: Mapped[str] = mapped_column(Text)
    rationale: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str | None] = mapped_column(String(MAX_PRIORITY_LENGTH))
    status: Mapped[str] = mapped_column(String(), server_default="proposed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class KnowledgeDocument(Base):
    """Project-scoped knowledge document for retrieval."""

    __tablename__ = "knowledge_documents"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('runbook', 'resolved_incident', 'past_investigation', 'manual')",
            name="knowledge_documents_source_type_ck",
        ),
        # 'ready' only after all chunks are embedded and stored
        CheckConstraint(
            "status IN ('pending', 'ready', 'failed')",
            name="knowledge_documents_status_ck",
        ),
        Index(
            "uq_knowledge_documents_workspace_id_id",
            "workspace_id",
            "id",
            unique=True,
        ),
        Index(
            "uq_knowledge_documents_source_uri",
            "workspace_id",
            "project_id",
            "source_type",
            "source_uri",
            unique=True,
            postgresql_where=text("source_uri IS NOT NULL"),
        ),
        Index(
            "ix_knowledge_documents_workspace_project",
            "workspace_id",
            "project_id",
        ),
        {"schema": INVESTIGATION_SCHEMA},
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID]
    project_id: Mapped[UUID]
    title: Mapped[str] = mapped_column(String(MAX_DOCUMENT_TITLE_LENGTH))
    source_type: Mapped[str] = mapped_column(String(MAX_SOURCE_TYPE_LENGTH))
    source_uri: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str | None] = mapped_column(String(MAX_CONTENT_HASH_LENGTH))
    status: Mapped[str] = mapped_column(
        String(MAX_DOCUMENT_STATUS_LENGTH),
        server_default="pending",
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class KnowledgeChunk(Base):
    """Embedded chunk belonging to a knowledge document."""

    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "document_id"],
            [
                f"{INVESTIGATION_SCHEMA}.knowledge_documents.workspace_id",
                f"{INVESTIGATION_SCHEMA}.knowledge_documents.id",
            ],
            ondelete="CASCADE",
            name="fk_knowledge_chunks_document",
        ),
        Index(
            "uq_knowledge_chunks_document_chunk_index",
            "document_id",
            "chunk_index",
            unique=True,
        ),
        Index(
            "ix_knowledge_chunks_workspace_project",
            "workspace_id",
            "project_id",
        ),
        Index(
            "ix_knowledge_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        {"schema": INVESTIGATION_SCHEMA},
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID]
    project_id: Mapped[UUID | None]
    document_id: Mapped[UUID]
    chunk_index: Mapped[int] = mapped_column(Integer())
    content: Mapped[str] = mapped_column(Text)
    embedding_model: Mapped[str] = mapped_column(String(MAX_EMBEDDING_MODEL_LENGTH))
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    chunk_metadata: Mapped[dict[str, object] | None] = mapped_column("metadata", JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
