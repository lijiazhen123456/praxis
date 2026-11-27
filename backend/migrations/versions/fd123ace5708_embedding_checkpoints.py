"""Persist document embedding batch checkpoints."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "fd123ace5708"
down_revision = "fd123ace5707"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "embedding_runs",
        sa.Column("checkpoint", JSONB(), nullable=True, comment="向量批次断点与在途标记"),
        schema="app",
    )


def downgrade():
    op.drop_column("embedding_runs", "checkpoint", schema="app")
