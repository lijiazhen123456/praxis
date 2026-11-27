"""Constrain remaining work and make weekly review creation idempotent."""

import sqlalchemy as sa
from alembic import op

revision = "fd123ace5705"
down_revision = "fd123ace5704"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        sa.text(
            "UPDATE app.tasks SET remaining_minutes = estimate_minutes, "
            "version = version + 1, updated_at = now() WHERE remaining_minutes > estimate_minutes"
        )
    )
    op.create_check_constraint(
        op.f("ck_tasks_remaining_minutes_within_estimate"),
        "tasks",
        "remaining_minutes <= estimate_minutes",
        schema="app",
    )
    op.add_column(
        "reviews",
        sa.Column("request_id", sa.Uuid(), nullable=True, comment="生成复盘草稿的幂等请求标识"),
        schema="app",
    )
    op.create_unique_constraint(
        "uq_reviews_request", "reviews", ["workspace_id", "request_id"], schema="app"
    )


def downgrade():
    op.drop_constraint("uq_reviews_request", "reviews", schema="app", type_="unique")
    op.drop_column("reviews", "request_id", schema="app")
    op.drop_constraint(
        op.f("ck_tasks_remaining_minutes_within_estimate"), "tasks", schema="app", type_="check"
    )
