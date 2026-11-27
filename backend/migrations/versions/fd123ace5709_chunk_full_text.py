"""Index the exact expression used by the experimental full text path."""

from alembic import op
from sqlalchemy import text

revision = "fd123ace5709"
down_revision = "fd123ace5708"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "ix_chunks_content_fts", "chunks",
        [text("to_tsvector('simple'::regconfig, content)")],
        schema="app", postgresql_using="gin",
    )


def downgrade():
    op.drop_index("ix_chunks_content_fts", table_name="chunks", schema="app")
