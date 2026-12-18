"""Create investigation.knowledge_documents and investigation.knowledge_chunks tables."""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0005_create_knowledge_tables"
down_revision: str | None = "0004_create_recommendations"
branch_labels: tuple[str, ...] | None = None
depends_on: tuple[str, ...] | None = None

SCHEMA = "investigation"


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "knowledge_documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid()),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("source_type", sa.String(50), nullable=False),
        sa.Column("source_uri", sa.Text()),
        sa.Column("content_hash", sa.String(128)),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "source_type IN ('runbook', 'resolved_incident', 'past_investigation', 'manual')",
            name="knowledge_documents_source_type_ck",
        ),
        # 'ready' only after all chunks are embedded and stored
        sa.CheckConstraint(
            "status IN ('pending', 'ready', 'failed')",
            name="knowledge_documents_status_ck",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "uq_knowledge_documents_workspace_id_id",
        "knowledge_documents",
        ["workspace_id", "id"],
        unique=True,
        schema=SCHEMA,
    )
    op.create_index(
        "uq_knowledge_documents_source_uri",
        "knowledge_documents",
        ["workspace_id", "source_type", "source_uri"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("source_uri IS NOT NULL"),
    )
    op.create_index(
        "ix_knowledge_documents_workspace_project",
        "knowledge_documents",
        ["workspace_id", "project_id"],
        schema=SCHEMA,
    )

    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid()),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding_model", sa.String(100), nullable=False),
        sa.Column("embedding", Vector(1536), nullable=False),
        sa.Column("metadata", JSONB()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(
            ["workspace_id", "document_id"],
            [f"{SCHEMA}.knowledge_documents.workspace_id", f"{SCHEMA}.knowledge_documents.id"],
            ondelete="CASCADE",
            name="fk_knowledge_chunks_document",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "uq_knowledge_chunks_document_chunk_index",
        "knowledge_chunks",
        ["document_id", "chunk_index"],
        unique=True,
        schema=SCHEMA,
    )
    op.create_index(
        "ix_knowledge_chunks_workspace_project",
        "knowledge_chunks",
        ["workspace_id", "project_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_knowledge_chunks_embedding_hnsw",
        "knowledge_chunks",
        ["embedding"],
        schema=SCHEMA,
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_knowledge_chunks_embedding_hnsw", table_name="knowledge_chunks", schema=SCHEMA)
    op.drop_index("ix_knowledge_chunks_workspace_project", table_name="knowledge_chunks", schema=SCHEMA)
    op.drop_index(
        "uq_knowledge_chunks_document_chunk_index",
        table_name="knowledge_chunks",
        schema=SCHEMA,
    )
    op.drop_table("knowledge_chunks", schema=SCHEMA)

    op.drop_index(
        "ix_knowledge_documents_workspace_project",
        table_name="knowledge_documents",
        schema=SCHEMA,
    )
    op.drop_index(
        "uq_knowledge_documents_source_uri",
        table_name="knowledge_documents",
        schema=SCHEMA,
    )
    op.drop_index(
        "uq_knowledge_documents_workspace_id_id",
        table_name="knowledge_documents",
        schema=SCHEMA,
    )
    op.drop_table("knowledge_documents", schema=SCHEMA)
