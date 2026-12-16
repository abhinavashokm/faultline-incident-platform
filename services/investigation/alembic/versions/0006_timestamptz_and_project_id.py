"""Enforce timestamptz columns and non-null knowledge_documents.project_id."""

import sqlalchemy as sa
from alembic import op

revision: str = "0006_timestamptz_and_project_id"
down_revision: str | None = "0005_create_knowledge_tables"
branch_labels: tuple[str, ...] | None = None
depends_on: tuple[str, ...] | None = None

SCHEMA = "investigation"

TIMESTAMP_COLUMNS: tuple[tuple[str, str], ...] = (
    ("investigations", "started_at"),
    ("investigations", "completed_at"),
    ("investigations", "created_at"),
    ("evidence", "collected_at"),
    ("recommendations", "created_at"),
    ("knowledge_documents", "updated_at"),
    ("knowledge_documents", "created_at"),
    ("knowledge_chunks", "created_at"),
)


def upgrade() -> None:
    conn = op.get_bind()
    null_count = conn.execute(
        sa.text(f"SELECT COUNT(*) FROM {SCHEMA}.knowledge_documents WHERE project_id IS NULL")
    ).scalar_one()
    if null_count > 0:
        raise RuntimeError(
            f"Cannot set {SCHEMA}.knowledge_documents.project_id NOT NULL: "
            f"found {null_count} row(s) with NULL project_id. "
            "Backfill or delete workspace-wide documents before running this migration."
        )

    op.alter_column(
        "knowledge_documents",
        "project_id",
        existing_type=sa.Uuid(),
        nullable=False,
        schema=SCHEMA,
    )

    op.drop_index(
        "uq_knowledge_documents_source_uri",
        table_name="knowledge_documents",
        schema=SCHEMA,
    )
    op.create_index(
        "uq_knowledge_documents_source_uri",
        "knowledge_documents",
        ["workspace_id", "project_id", "source_type", "source_uri"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("source_uri IS NOT NULL"),
    )

    for table_name, column_name in TIMESTAMP_COLUMNS:
        op.alter_column(
            table_name,
            column_name,
            existing_type=sa.DateTime(),
            type_=sa.DateTime(timezone=True),
            postgresql_using=f"{column_name} AT TIME ZONE 'UTC'",
            schema=SCHEMA,
        )


def downgrade() -> None:
    for table_name, column_name in reversed(TIMESTAMP_COLUMNS):
        op.alter_column(
            table_name,
            column_name,
            existing_type=sa.DateTime(timezone=True),
            type_=sa.DateTime(),
            postgresql_using=f"{column_name} AT TIME ZONE 'UTC'",
            schema=SCHEMA,
        )

    op.drop_index(
        "uq_knowledge_documents_source_uri",
        table_name="knowledge_documents",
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

    op.alter_column(
        "knowledge_documents",
        "project_id",
        existing_type=sa.Uuid(),
        nullable=True,
        schema=SCHEMA,
    )
