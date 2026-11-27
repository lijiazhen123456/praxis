"""AI草稿确认记录：与正式任务在同一事务保存。"""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, EntityMixin


class AIDraftConfirmation(EntityMixin, Base):
    __tablename__ = "ai_draft_confirmations"
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("app.workspaces.id"), nullable=False)
    request_id: Mapped[UUID] = mapped_column(nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    result: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        UniqueConstraint("workspace_id", "request_id", name="uq_ai_confirmation_request"),
    )


class AIRun(EntityMixin, Base):
    """一次生成即一条调用账本；未知结果仍占预算，不盲目重试。"""

    __tablename__ = "ai_runs"
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("app.workspaces.id"), nullable=False)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("app.users.id"), nullable=False)
    request_id: Mapped[UUID] = mapped_column(nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    input: Mapped[dict] = mapped_column(JSONB, nullable=False)
    model: Mapped[str] = mapped_column(String(200), nullable=False)
    provider_url: Mapped[str] = mapped_column(String(500), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(80), nullable=False)
    prompt_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt_text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    budget_day: Mapped[date] = mapped_column(Date, nullable=False)
    reserved_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    charged_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    max_output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    usage: Mapped[dict | None] = mapped_column(JSONB)
    pricing: Mapped[dict] = mapped_column(JSONB, nullable=False)
    estimated_cost: Mapped[str | None] = mapped_column(String(80))
    elapsed_ms: Mapped[int | None] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(String(80))
    error_message: Mapped[str | None] = mapped_column(String(500))
    result: Mapped[dict | None] = mapped_column(JSONB)
    draft: Mapped[dict | None] = mapped_column(JSONB)
    goal_id: Mapped[UUID | None] = mapped_column()
    confirmation: Mapped[dict | None] = mapped_column(JSONB)
    lease_token: Mapped[UUID | None] = mapped_column()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="执行租约最近续约时间"
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("workspace_id", "request_id", name="uq_ai_runs_request"),
        Index("ix_ai_runs_space_created", "workspace_id", "created_at"),
        Index("ix_ai_runs_status_created", "status", "created_at"),
        CheckConstraint(
            "status IN ('queued','running','ready','confirmed','failed','unknown','cancelled')",
            name="status_valid",
        ),
        CheckConstraint("reserved_tokens > 0 AND charged_tokens >= 0", name="tokens_valid"),
    )
