"""Add project_id to investigation.evidence and scope composite FK/index."""

import sqlalchemy as sa
from alembic import op

revision: str = "0003_add_evidence_project_id"
down_revision: str | None = "0002_create_evidence"
branch_labels: tuple[str, ...] | None = None
depends_on: tuple[str, ...] | None = None

SCHEMA = "investigation"


def upgrade() -> None:
    op.add_column("evidence", sa.Column("project_id", sa.Uuid(), nullable=True), schema=SCHEMA)
    op.execute(
        sa.text(
            f"""
            UPDATE {SCHEMA}.evidence AS e
            SET project_id = i.project_id
            FROM {SCHEMA}.investigations AS i
            WHERE e.workspace_id = i.workspace_id
              AND e.investigation_id = i.id
            """
        )
    )
    op.alter_column("evidence", "project_id", existing_type=sa.Uuid(), nullable=False, schema=SCHEMA)

    op.drop_constraint("fk_evidence_investigation", "evidence", schema=SCHEMA, type_="foreignkey")
    op.drop_index("uq_investigations_workspace_id_id", table_name="investigations", schema=SCHEMA)
    op.create_index(
        "uq_investigations_workspace_project_id",
        "investigations",
        ["workspace_id", "project_id", "id"],
        unique=True,
        schema=SCHEMA,
    )
    op.create_foreign_key(
        "fk_evidence_investigation",
        "evidence",
        "investigations",
        ["workspace_id", "project_id", "investigation_id"],
        ["workspace_id", "project_id", "id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="CASCADE",
    )

    op.drop_index("ix_evidence_workspace_source", table_name="evidence", schema=SCHEMA)
    op.create_index(
        "ix_evidence_workspace_project_source",
        "evidence",
        ["workspace_id", "project_id", "source_type", "source_record_id"],
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_index("ix_evidence_workspace_project_source", table_name="evidence", schema=SCHEMA)
    op.create_index(
        "ix_evidence_workspace_source",
        "evidence",
        ["workspace_id", "source_type", "source_record_id"],
        schema=SCHEMA,
    )

    op.drop_constraint("fk_evidence_investigation", "evidence", schema=SCHEMA, type_="foreignkey")
    op.drop_index(
        "uq_investigations_workspace_project_id", table_name="investigations", schema=SCHEMA
    )
    op.create_index(
        "uq_investigations_workspace_id_id",
        "investigations",
        ["workspace_id", "id"],
        unique=True,
        schema=SCHEMA,
    )
    op.create_foreign_key(
        "fk_evidence_investigation",
        "evidence",
        "investigations",
        ["workspace_id", "investigation_id"],
        ["workspace_id", "id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="CASCADE",
    )

    op.drop_column("evidence", "project_id", schema=SCHEMA)
