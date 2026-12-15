"""Create investigation.evidence table and composite FK target index."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0002_create_evidence"
down_revision: str | None = "0001_create_investigations"
branch_labels: tuple[str, ...] | None = None
depends_on: tuple[str, ...] | None = None

SCHEMA = "investigation"


def upgrade() -> None:
    op.create_index(
        "uq_investigations_workspace_id_id",
        "investigations",
        ["workspace_id", "id"],
        unique=True,
        schema=SCHEMA,
    )
    op.create_table(
        "evidence",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("source_type", sa.String(50), nullable=False),
        sa.Column("source_record_id", sa.Uuid()),
        sa.Column("source_reference", sa.Text()),
        sa.Column(
            "collection_status",
            sa.String(20),
            nullable=False,
            server_default="collected",
        ),
        sa.Column("evidence_summary", sa.Text()),
        sa.Column("relevance_score", sa.Numeric(6, 4)),
        sa.Column(
            "cited_by_llm",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("collected_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("metadata", JSONB()),
        sa.ForeignKeyConstraint(
            ["workspace_id", "investigation_id"],
            [f"{SCHEMA}.investigations.workspace_id", f"{SCHEMA}.investigations.id"],
            ondelete="CASCADE",
            name="fk_evidence_investigation",
        ),
        sa.CheckConstraint(
            "source_type IN ("
            "'issue', 'alert', 'deployment', 'release', 'incident', "
            "'knowledge_chunk', 'loki', 'prometheus', 'github'"
            ")",
            name="evidence_source_type_ck",
        ),
        sa.CheckConstraint(
            "collection_status IN ('collected', 'unavailable', 'empty')",
            name="evidence_collection_status_ck",
        ),
        sa.CheckConstraint(
            "relevance_score IS NULL OR relevance_score BETWEEN 0 AND 1",
            name="evidence_relevance_score_ck",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_evidence_investigation_collected_at",
        "evidence",
        ["investigation_id", "collected_at"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_evidence_workspace_source",
        "evidence",
        ["workspace_id", "source_type", "source_record_id"],
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_index("ix_evidence_workspace_source", table_name="evidence", schema=SCHEMA)
    op.drop_index("ix_evidence_investigation_collected_at", table_name="evidence", schema=SCHEMA)
    op.drop_table("evidence", schema=SCHEMA)
    op.drop_index("uq_investigations_workspace_id_id", table_name="investigations", schema=SCHEMA)
