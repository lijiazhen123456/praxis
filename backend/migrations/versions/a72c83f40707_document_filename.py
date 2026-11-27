"""保存资料原始文件名，旧记录保留为空。"""

import sqlalchemy as sa
from alembic import op

revision = "a72c83f40707"
down_revision = "f61b72e39606"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "documents",
        sa.Column(
            "original_filename",
            sa.String(255),
            nullable=True,
            comment="上传时的原始文件名，含扩展名；旧资料可能为空",
        ),
        schema="app",
    )


def downgrade():
    op.drop_column("documents", "original_filename", schema="app")
