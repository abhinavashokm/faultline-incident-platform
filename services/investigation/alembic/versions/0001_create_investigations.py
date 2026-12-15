"""Create investigation.investigations table."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.schema import CreateSchema, DropSchema

revision: str = "0001_create_investigations"
down_revision: str | None = None
branch_labels: tuple[str, ...] | None = None
depends_on: tuple[str, ...] | None = None

SCHEMA = "investigation"


def upgrade() -> None:
    op.execute(CreateSchema(SCHEMA, if_not_exists=True))
    op.create_table(
        "investigations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("subject_type", sa.String(20), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("summary", sa.Text()),
        sa.Column("likely_cause", sa.Text()),
        sa.Column("confidence_label", sa.String(30)),
        sa.Column("model_name", sa.String(100)),
        sa.Column("started_at", sa.DateTime()),
        sa.Column("completed_at", sa.DateTime()),
        sa.Column("error_message", sa.Text()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "subject_type IN ('incident', 'issue')",
            name="investigations_subject_type_ck",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'inconclusive', 'failed')",
            name="investigations_status_ck",
        ),
        sa.CheckConstraint(
            "confidence_label IS NULL OR confidence_label IN ('low', 'medium', 'high')",
            name="investigations_confidence_label_ck",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "uq_investigations_active_subject",
        "investigations",
        ["workspace_id", "subject_type", "subject_id"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("status IN ('pending', 'running')"),
    )
    op.create_index(
        "ix_investigations_subject_created_at",
        "investigations",
        ["workspace_id", "subject_type", "subject_id", "created_at"],
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_index("ix_investigations_subject_created_at", table_name="investigations", schema=SCHEMA)
    op.drop_index("uq_investigations_active_subject", table_name="investigations", schema=SCHEMA)
    op.drop_table("investigations", schema=SCHEMA)
    op.execute(DropSchema(SCHEMA))
