"""Frozen PostgreSQL embedding run schema."""
from alembic import op

revision = "c38e4fb06303"
down_revision = "b27d3eaf5202"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE app.embedding_runs (
      id UUID PRIMARY KEY, workspace_id UUID NOT NULL, document_id UUID NOT NULL,
      document_version INTEGER NOT NULL, config JSONB NOT NULL,
      status VARCHAR(20) NOT NULL, vectors JSONB NOT NULL, usage JSONB,
      error VARCHAR(200), version INTEGER NOT NULL DEFAULT 1,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      FOREIGN KEY (workspace_id, document_id)
        REFERENCES app.documents(workspace_id, id) ON DELETE RESTRICT
    )
    """)
    op.create_index("ix_embedding_runs_workspace_id", "embedding_runs", ["workspace_id"], schema="app")


def downgrade():
    op.drop_table("embedding_runs", schema="app")
