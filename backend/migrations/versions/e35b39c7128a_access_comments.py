"""Synchronize access table column comments on already upgraded databases."""

from alembic import op

revision = "e35b39c7128a"
down_revision = "b41ad92c780e"
branch_labels = None
depends_on = None

COMMON = {
    "id": "记录唯一标识（UUID）",
    "created_at": "记录创建时间（带时区）",
    "updated_at": "记录最近更新时间（带时区）",
    "version": "记录版本号，用于乐观并发控制",
}
TABLES = {
    "auth_sessions": {"user_id": "关联用户标识"},
    "workspace_invitations": {"workspace_id": "所属工作空间标识，用于数据隔离"},
}


def upgrade():
    for table, extra in TABLES.items():
        for name, comment in {**COMMON, **extra}.items():
            op.alter_column(table, name, schema="app", comment=comment)


def downgrade():
    for table, extra in TABLES.items():
        for name in (*COMMON, *extra):
            op.alter_column(table, name, schema="app", comment=None)
