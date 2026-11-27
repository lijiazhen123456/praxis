"""Persist versioned generated modules."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "fd123ace5703"
down_revision = "fd123ace5702"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "generated_modules",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("app.workspaces.id"), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("app.users.id"), nullable=False),
        sa.Column("state", JSONB(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        schema="app",
    )
    op.create_index(
        "ix_generated_modules_owner",
        "generated_modules",
        ["workspace_id", "actor_id"],
        schema="app",
    )
    op.execute("ALTER TABLE app.generated_modules ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY workspace_scope ON app.generated_modules "
        "USING (workspace_id = nullif(current_setting('praxis.workspace_id', true), '')::uuid)"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON app.generated_modules TO praxis_app")


def downgrade():
    op.drop_table("generated_modules", schema="app")
