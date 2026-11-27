"""持久化查询向量调用账本；不保存检索命中的原文快照。"""

import uuid

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, EntityMixin


class SearchRun(EntityMixin, Base):
    __tablename__ = "search_runs"
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.workspaces.id"), nullable=False)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.users.id"), nullable=False)
    request_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    previous_answer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app.ai_runs.id", ondelete="SET NULL")
    )
    query: Mapped[str] = mapped_column(Text, nullable=False)
    retrieval_text: Mapped[str | None] = mapped_column(Text, comment="独立检索文本；旧作业为空")
    config: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    query_vector: Mapped[list | None] = mapped_column(JSONB)
    usage: Mapped[dict | None] = mapped_column(JSONB)
    charged_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    error: Mapped[str | None] = mapped_column(String(200))
    __table_args__ = (
        UniqueConstraint("workspace_id", "request_id", name="uq_search_runs_request"),
        {"comment": "自然语言检索查询向量作业：授权输入、模型配置与用量账本"},
    )


for _column, _comment in {
    "workspace_id": "所属工作空间标识",
    "actor_id": "提交查询的用户标识",
    "request_id": "客户端幂等请求标识",
    "previous_answer_id": "追问所引用的上一轮回答",
    "query": "用户同意外发的查询文字",
    "config": "Embedding模型与供应商配置快照，不含密钥",
    "status": "作业状态：queued、running、ready、failed或unknown",
    "query_vector": "生成的查询向量，用于实时重查当前有效资料",
    "usage": "供应商实际用量；为空表示未知",
    "charged_tokens": "查询预算占用Token数；未知用量继续占用保守预留",
    "error": "可展示的失败或结果未知说明",
    "id": "查询作业唯一标识",
    "created_at": "创建时间（带时区）",
    "updated_at": "最近更新时间（带时区）",
    "version": "记录版本号",
}.items():
    SearchRun.__table__.c[_column].comment = _comment
