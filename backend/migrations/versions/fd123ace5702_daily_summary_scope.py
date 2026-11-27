"""Scope daily summaries to the active workspace."""

from alembic import op

revision = "fd123ace5702"
down_revision = "fd123ace5701"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE app.daily_summaries ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY workspace_scope ON app.daily_summaries "
        "USING (workspace_id = nullif(current_setting('praxis.workspace_id', true), '')::uuid)"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON app.daily_summaries TO praxis_app")


def downgrade():
    op.execute("REVOKE SELECT, INSERT, UPDATE ON app.daily_summaries FROM praxis_app")
    op.execute("DROP POLICY workspace_scope ON app.daily_summaries")
    op.execute("ALTER TABLE app.daily_summaries DISABLE ROW LEVEL SECURITY")
