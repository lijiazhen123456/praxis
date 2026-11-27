"""Align daily summary and generated module column comments."""

from alembic import op

revision = "fd123ace5704"
down_revision = "fd123ace5703"
branch_labels = None
depends_on = None

_comments = {
    "workspace_id": "所属工作空间标识，用于数据隔离",
    "actor_id": "执行操作的用户标识",
    "id": "记录唯一标识（UUID）",
    "created_at": "记录创建时间（带时区）",
    "updated_at": "记录最近更新时间（带时区）",
    "version": "记录版本号，用于乐观并发控制",
}
_columns = {
    "daily_summaries": ("workspace_id", "actor_id", "created_at", "updated_at"),
    "generated_modules": tuple(_comments),
}


def upgrade():
    for table, columns in _columns.items():
        for column in columns:
            op.alter_column(table, column, comment=_comments[column], schema="app")


def downgrade():
    for table, columns in _columns.items():
        for column in columns:
            op.alter_column(table, column, comment=None, schema="app")
