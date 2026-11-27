"""Personal, workspace-scoped guided learning plans and imported originals."""

from datetime import date
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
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


class LearningPlan(EntityMixin, Base):
    __tablename__ = "learning_plans"
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("app.workspaces.id"), nullable=False)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("app.users.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    target_date: Mapped[date] = mapped_column(Date, nullable=False)
    weekly_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    profile: Mapped[dict] = mapped_column(JSONB, nullable=False)
    curriculum: Mapped[dict | None] = mapped_column(JSONB)
    progress: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    __table_args__ = (
        CheckConstraint("kind IN ('career','exam')", name="kind_valid"),
        CheckConstraint("status IN ('draft','active','archived')", name="status_valid"),
        CheckConstraint("weekly_hours BETWEEN 1 AND 40", name="hours_valid"),
        UniqueConstraint("workspace_id", "id", name="uq_learning_plans_workspace_id"),
        Index("ix_learning_plans_owner", "workspace_id", "actor_id"),
    )


class LearningSource(EntityMixin, Base):
    __tablename__ = "learning_sources"
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("app.workspaces.id"), nullable=False)
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("app.learning_plans.id"), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    object_key: Mapped[str] = mapped_column(String(300), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = (UniqueConstraint("plan_id", "sha256", name="uq_learning_source_hash"),)


LearningPlan.__table__.comment = "个人自定义岗位与考试成长计划：引导、确认和训练记录"
LearningSource.__table__.comment = "成长计划导入资料：原件对象与解析正文"
for model, comments in (
    (
        LearningPlan,
        {
            "kind": "计划类型：career岗位或exam考试",
            "title": "用户自定义目标名称",
            "target_date": "用户设定的完成日期，不代表官方考期",
            "weekly_hours": "每周学习时间预算（小时）",
            "profile": "目标、基础、要求、偏好与引导步骤",
            "curriculum": "人工确认的能力、阶段、任务和练习",
            "progress": "本版计划的任务勾选、能力自评与练习记录",
            "status": "draft草稿、active学习中、archived归档",
        },
    ),
    (
        LearningSource,
        {
            "plan_id": "所属个人成长计划",
            "filename": "净化后的原始文件名",
            "object_key": "原件在对象存储中的键",
            "sha256": "原件内容SHA256摘要",
            "text": "有界解析正文",
        },
    ),
):
    for column, comment in comments.items():
        model.__table__.columns[column].comment = comment
