"""Persist AI draft confirmation idempotency results."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a16c2d9e4101"
down_revision = "4754e71b97b9"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ai_draft_confirmations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("app.workspaces.id"), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("payload_hash", sa.String(64), nullable=False),
        sa.Column("result", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.UniqueConstraint("workspace_id", "request_id", name="uq_ai_confirmation_request"),
        schema="app",
    )


def downgrade():
    op.drop_table("ai_draft_confirmations", schema="app")
