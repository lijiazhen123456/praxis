"""Add personal daily summaries."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "fd123ace5701"
down_revision = "fc60d8e95213"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "daily_summaries",
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("app.workspaces.id"), primary_key=True),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("app.users.id"), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("content", JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        schema="app",
    )


def downgrade():
    op.drop_table("daily_summaries", schema="app")
