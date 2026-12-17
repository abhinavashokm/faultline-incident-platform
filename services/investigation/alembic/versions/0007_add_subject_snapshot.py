"""Add subject_snapshot column to investigation.investigations."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_add_subject_snapshot"
down_revision: str | None = "0006_timestamptz_and_project_id"
branch_labels: tuple[str, ...] | None = None
depends_on: tuple[str, ...] | None = None

SCHEMA = "investigation"


def upgrade() -> None:
    op.add_column(
        "investigations",
        sa.Column("subject_snapshot", postgresql.JSONB(), nullable=False),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_column("investigations", "subject_snapshot", schema=SCHEMA)
