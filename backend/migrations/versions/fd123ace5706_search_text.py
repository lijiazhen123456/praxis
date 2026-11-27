"""Store the retrieval text with each query embedding."""

import sqlalchemy as sa
from alembic import op

revision = "fd123ace5706"
down_revision = "fd123ace5705"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "search_runs",
        sa.Column("retrieval_text", sa.Text(), nullable=True, comment="独立检索文本；旧作业为空"),
        schema="app",
    )


def downgrade():
    op.drop_column("search_runs", "retrieval_text", schema="app")
