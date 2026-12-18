"""Create investigation.recommendations table."""

import sqlalchemy as sa
from alembic import op

revision: str = "0004_create_recommendations"
down_revision: str | None = "0003_add_evidence_project_id"
branch_labels: tuple[str, ...] | None = None
depends_on: tuple[str, ...] | None = None

SCHEMA = "investigation"


def upgrade() -> None:
    op.create_table(
        "recommendations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("action_type", sa.String(30), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("rationale", sa.Text()),
        sa.Column("priority", sa.String(30)),
        sa.Column("status", sa.String(), nullable=False, server_default="proposed"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(
            ["workspace_id", "project_id", "investigation_id"],
            [
                f"{SCHEMA}.investigations.workspace_id",
                f"{SCHEMA}.investigations.project_id",
                f"{SCHEMA}.investigations.id",
            ],
            ondelete="CASCADE",
            name="fk_recommendations_investigation",
        ),
        sa.CheckConstraint(
            "action_type IN ("
            "'rollback', 'config_change', 'code_fix', 'investigate_further', 'other'"
            ")",
            name="recommendations_action_type_ck",
        ),
        # Extended when approval workflows are added
        sa.CheckConstraint(
            "status IN ('proposed')",
            name="recommendations_status_ck",
        ),
        sa.CheckConstraint(
            "priority IS NULL OR priority IN ('low', 'medium', 'high')",
            name="recommendations_priority_ck",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_recommendations_investigation_id",
        "recommendations",
        ["investigation_id"],
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_index("ix_recommendations_investigation_id", table_name="recommendations", schema=SCHEMA)
    op.drop_table("recommendations", schema=SCHEMA)
