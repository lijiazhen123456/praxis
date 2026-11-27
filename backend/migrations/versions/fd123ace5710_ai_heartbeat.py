"""Track AI worker heartbeats separately from the original start time."""

import sqlalchemy as sa
from alembic import op

revision = "fd123ace5710"
down_revision = "fd123ace5709"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "ai_runs",
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), comment="执行租约最近续约时间"),
        schema="app",
    )


def downgrade():
    op.drop_column("ai_runs", "heartbeat_at", schema="app")
