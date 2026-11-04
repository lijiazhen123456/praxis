"""Enable pgvector and backfill versioned chunk embeddings without model calls."""

from alembic import op

revision = "d49f50c17404"
down_revision = "c38e4fb06303"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
    op.execute(
        "ALTER TABLE app.chunks ADD CONSTRAINT uq_chunks_space_document_id UNIQUE (workspace_id, document_id, id)"
    )
    op.execute("""
    CREATE TABLE app.chunk_embeddings (
        id UUID PRIMARY KEY,
        workspace_id UUID NOT NULL,
        document_id UUID NOT NULL,
        chunk_id UUID NOT NULL,
        run_id UUID NOT NULL REFERENCES app.embedding_runs(id) ON DELETE CASCADE,
        embedding public.vector NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        version INTEGER NOT NULL DEFAULT 1,
        CONSTRAINT fk_chunk_embeddings_workspace_id_chunks
          FOREIGN KEY (workspace_id, document_id, chunk_id)
          REFERENCES app.chunks(workspace_id, document_id, id) ON DELETE CASCADE,
        CONSTRAINT uq_chunk_embeddings_run_chunk UNIQUE (run_id, chunk_id),
        CONSTRAINT ck_chunk_embeddings_dimensions_valid
          CHECK (vector_dims(embedding) BETWEEN 1 AND 8192)
    )
    """)
    op.create_index(
        "ix_chunk_embeddings_workspace_id", "chunk_embeddings", ["workspace_id"], schema="app"
    )
    # Only live/current/ready vectors are activated; invalid historical data aborts
    # the transaction rather than being silently truncated or partially migrated.
    op.execute("""
    INSERT INTO app.chunk_embeddings
      (id, workspace_id, document_id, chunk_id, run_id, embedding)
    SELECT gen_random_uuid(), r.workspace_id, r.document_id, c.id, r.id,
           (item->'vector')::text::public.vector
    FROM app.embedding_runs r
    JOIN app.documents d ON d.id=r.document_id AND d.workspace_id=r.workspace_id
    CROSS JOIN LATERAL jsonb_array_elements(r.vectors) item
    JOIN app.chunks c ON c.id=(item->>'chunk_id')::uuid
      AND c.workspace_id=r.workspace_id AND c.document_id=r.document_id
      AND c.index_version=r.document_version
    WHERE r.status='ready' AND d.deleted_at IS NULL
      AND d.active_version=r.document_version
      AND jsonb_array_length(item->'vector')=(r.config->>'dimensions')::integer
    """)


def downgrade():
    op.drop_table("chunk_embeddings", schema="app")
    op.drop_constraint("uq_chunks_space_document_id", "chunks", schema="app", type_="unique")
    # The extension may be used by other applications: retain it.
