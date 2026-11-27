"""Document common metadata on the file version ledger."""

from alembic import op

revision = "fd123ace5713"
down_revision = "fd123ace5712"
branch_labels = None
depends_on = None

COMMENTS = {
    "workspace_id": "所属工作空间标识，用于数据隔离",
    "document_id": "关联知识资料标识",
    "revision": "业务内容修订序号",
    "actor_id": "执行操作的用户标识",
    "sha256": "文件内容SHA256摘要，用于完整性校验与去重",
    "object_key": "文件在对象存储中的键；当前实现为本地相对路径",
    "id": "记录唯一标识（UUID）",
    "created_at": "记录创建时间（带时区）",
    "updated_at": "记录最近更新时间（带时区）",
    "version": "记录版本号，用于乐观并发控制",
}


def upgrade():
    for name, comment in COMMENTS.items():
        op.alter_column("document_file_versions", name, comment=comment, schema="app")


def downgrade():
    for name in COMMENTS:
        op.alter_column("document_file_versions", name, comment=None, schema="app")
