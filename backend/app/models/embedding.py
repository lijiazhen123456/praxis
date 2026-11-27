"""Embedding作业和可重建索引；pgvector保存可检索向量，JSONB保留历史兼容。"""

import uuid

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, EntityMixin


class EmbeddingRun(EntityMixin, Base):
    __tablename__ = "embedding_runs"
    workspace_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    document_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    document_version: Mapped[int] = mapped_column(Integer, nullable=False)
    config: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    vectors: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    usage: Mapped[dict | None] = mapped_column(JSONB)
    checkpoint: Mapped[dict | None] = mapped_column(JSONB, comment="向量批次断点与在途标记")
    error: Mapped[str | None] = mapped_column(String(200))
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "document_id"],
            ["app.documents.workspace_id", "app.documents.id"],
            ondelete="RESTRICT",
        ),
    )


class ChunkEmbedding(EntityMixin, Base):
    __tablename__ = "chunk_embeddings"
    workspace_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    document_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    chunk_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app.embedding_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    embedding: Mapped[list] = mapped_column(VECTOR(), nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "document_id", "chunk_id"],
            ["app.chunks.workspace_id", "app.chunks.document_id", "app.chunks.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("run_id", "chunk_id", name="uq_chunk_embeddings_run_chunk"),
        CheckConstraint("vector_dims(embedding) BETWEEN 1 AND 8192", name="dimensions_valid"),
    )
