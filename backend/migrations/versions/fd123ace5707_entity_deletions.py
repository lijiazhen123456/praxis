"""Audit soft deletions for goals, projects and tasks."""

import sqlalchemy as sa
from alembic import op

revision = "fd123ace5707"
down_revision = "fd123ace5706"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "projects",
        sa.Column(
            "deleted_at",
            sa.DateTime(timezone=True),
            comment="软删除时间；为空表示未删除",
        ),
        schema="app",
    )
    for table in ("goals", "projects", "tasks"):
        op.add_column(
            table,
            sa.Column(
                "deleted_by",
                sa.Uuid(),
                comment="执行软删除的用户标识",
            ),
            schema="app",
        )
        op.add_column(
            table,
            sa.Column(
                "deletion_reason",
                sa.String(1000),
                comment="软删除原因",
            ),
            schema="app",
        )


def downgrade():
    for table in ("goals", "projects", "tasks"):
        op.drop_column(table, "deletion_reason", schema="app")
        op.drop_column(table, "deleted_by", schema="app")
    op.drop_column("projects", "deleted_at", schema="app")
