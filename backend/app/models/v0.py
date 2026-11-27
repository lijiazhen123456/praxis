"""V0确定性业务表。JSON保存不可变输入快照，不保存可执行指令。"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, EntityMixin


class SpaceMixin:
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app.workspaces.id", ondelete="RESTRICT"), nullable=False, index=True
    )


class TaskDependency(Base):
    __tablename__ = "task_dependencies"
    workspace_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    task_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    depends_on_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "task_id"],
            ["app.tasks.workspace_id", "app.tasks.id"],
            ondelete="RESTRICT",
            name="fk_task_dependencies_child",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "depends_on_id"],
            ["app.tasks.workspace_id", "app.tasks.id"],
            ondelete="RESTRICT",
            name="fk_task_dependencies_parent",
        ),
        CheckConstraint("task_id <> depends_on_id", name="not_self"),
    )


class WeeklyPlan(EntityMixin, SpaceMixin, Base):
    __tablename__ = "weekly_plans"
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    budget_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    capacity_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    draft: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        UniqueConstraint("workspace_id", "id", name="uq_weekly_plans_workspace_id"),
        UniqueConstraint("workspace_id", "week_start", "timezone", name="uq_plans_week"),
        CheckConstraint("budget_minutes BETWEEN 0 AND 2400", name="budget_valid"),
        CheckConstraint(
            "capacity_minutes >= 0 AND capacity_minutes <= budget_minutes", name="capacity_valid"
        ),
        CheckConstraint("status IN ('draft','confirmed')", name="status_valid"),
    )


class PlanRevision(EntityMixin, Base):
    __tablename__ = "plan_revisions"
    workspace_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    plan_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "plan_id"],
            ["app.weekly_plans.workspace_id", "app.weekly_plans.id"],
            ondelete="RESTRICT",
        ),
    )


class PlanItem(EntityMixin, Base):
    __tablename__ = "plan_items"
    workspace_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    plan_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    task_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "plan_id"],
            ["app.weekly_plans.workspace_id", "app.weekly_plans.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "task_id"],
            ["app.tasks.workspace_id", "app.tasks.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("plan_id", "task_id", name="uq_plan_items_task"),
        CheckConstraint("minutes >= 0", name="minutes_valid"),
    )


class StudySession(EntityMixin, Base):
    __tablename__ = "study_sessions"
    workspace_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    task_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.users.id"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    minutes: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "task_id"],
            ["app.tasks.workspace_id", "app.tasks.id"],
            ondelete="RESTRICT",
        ),
        Index(
            "uq_sessions_user_open",
            "user_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
        CheckConstraint("minutes IS NULL OR minutes >= 0", name="minutes_valid"),
    )


class ArtifactVersion(EntityMixin, SpaceMixin, Base):
    __tablename__ = "artifact_versions"
    artifact_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    object_key: Mapped[str | None] = mapped_column(String(300))
    sha256: Mapped[str | None] = mapped_column(String(64))
    uri: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    sensitivity: Mapped[str] = mapped_column(String(20), default="private", nullable=False)
    __table_args__ = (
        UniqueConstraint("workspace_id", "id", name="uq_artifact_versions_workspace_id"),
        UniqueConstraint("workspace_id", "artifact_id", "revision", name="uq_artifact_revision"),
        CheckConstraint("revision > 0", name="revision_positive"),
        CheckConstraint("object_key IS NOT NULL OR uri IS NOT NULL", name="source_required"),
    )


class Evidence(EntityMixin, Base):
    __tablename__ = "evidence"
    workspace_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    task_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    artifact_version_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    run_result: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = (
        UniqueConstraint("workspace_id", "id", name="uq_evidence_workspace_id"),
        UniqueConstraint("task_id", "artifact_version_id", name="uq_evidence_task_artifact"),
        ForeignKeyConstraint(
            ["workspace_id", "task_id"],
            ["app.tasks.workspace_id", "app.tasks.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "artifact_version_id"],
            ["app.artifact_versions.workspace_id", "app.artifact_versions.id"],
            ondelete="RESTRICT",
        ),
    )


class TaskAcceptance(EntityMixin, Base):
    __tablename__ = "task_acceptances"
    workspace_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    task_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.users.id"), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    command_key: Mapped[uuid.UUID] = mapped_column(nullable=False)
    __table_args__ = (
        UniqueConstraint("workspace_id", "command_key", name="uq_acceptance_command"),
        ForeignKeyConstraint(
            ["workspace_id", "task_id"],
            ["app.tasks.workspace_id", "app.tasks.id"],
            ondelete="RESTRICT",
        ),
    )


class GoalSkill(EntityMixin, Base):
    __tablename__ = "goal_skills"
    workspace_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    goal_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    skill_code: Mapped[str] = mapped_column(String(40), nullable=False)
    target_level: Mapped[int] = mapped_column(Integer, nullable=False)
    self_level: Mapped[int | None] = mapped_column(Integer)
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "goal_id"],
            ["app.goals.workspace_id", "app.goals.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("goal_id", "skill_code", name="uq_goal_skill"),
        CheckConstraint("target_level BETWEEN 1 AND 3", name="target_valid"),
        CheckConstraint("self_level IS NULL OR self_level BETWEEN 0 AND 3", name="self_valid"),
    )


class CustomSkill(EntityMixin, SpaceMixin, Base):
    __tablename__ = "custom_skills"
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    archived: Mapped[bool] = mapped_column(default=False, nullable=False)
    __table_args__ = (UniqueConstraint("workspace_id", "code", name="uq_custom_skill_code"),)


class Rating(EntityMixin, Base):
    __tablename__ = "ratings"
    workspace_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    evidence_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.users.id"), nullable=False)
    skill_code: Mapped[str] = mapped_column(String(40), nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    rubric_version: Mapped[str] = mapped_column(String(40), nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "evidence_id"],
            ["app.evidence.workspace_id", "app.evidence.id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("level BETWEEN 0 AND 3", name="level_valid"),
    )


class Document(EntityMixin, SpaceMixin, Base):
    __tablename__ = "documents"
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    original_filename: Mapped[str | None] = mapped_column(
        String(255), comment="上传时的原始文件名，含扩展名；旧资料可能为空"
    )
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    object_key: Mapped[str | None] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    active_version: Mapped[int | None] = mapped_column(Integer)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    copy_origin: Mapped[dict | None] = mapped_column(JSONB)
    file_revision: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    __table_args__ = (
        UniqueConstraint("workspace_id", "id", name="uq_documents_workspace_id"),
        Index(
            "uq_documents_live_hash",
            "workspace_id",
            "sha256",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )


class DocumentFileVersion(EntityMixin, Base):
    __tablename__ = "document_file_versions"
    workspace_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    document_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    revision: Mapped[int] = mapped_column(Integer)
    based_on: Mapped[int | None] = mapped_column(Integer)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app.users.id"))
    original_filename: Mapped[str | None] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64))
    object_key: Mapped[str | None] = mapped_column(String(300))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "document_id"], ["app.documents.workspace_id", "app.documents.id"]
        ),
        UniqueConstraint(
            "workspace_id", "document_id", "revision", name="uq_document_file_revision"
        ),
        UniqueConstraint("workspace_id", "document_id", "id", name="uq_document_file_scope"),
    )


class Chunk(EntityMixin, Base):
    __tablename__ = "chunks"
    workspace_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    document_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    index_version: Mapped[int] = mapped_column(Integer, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    locator: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "document_id"],
            ["app.documents.workspace_id", "app.documents.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("document_id", "index_version", "position", name="uq_chunk_position"),
        UniqueConstraint("workspace_id", "document_id", "id", name="uq_chunks_space_document_id"),
        Index(
            "ix_chunks_content_fts",
            text("to_tsvector('simple'::regconfig, content)"),
            postgresql_using="gin",
        ),
    )


class Job(EntityMixin, SpaceMixin, Base):
    __tablename__ = "jobs"
    document_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lease_token: Mapped[uuid.UUID | None] = mapped_column()
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(String(300))
    file_version_id: Mapped[uuid.UUID | None] = mapped_column()
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "document_id"],
            ["app.documents.workspace_id", "app.documents.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "document_id", "file_version_id"],
            [
                "app.document_file_versions.workspace_id",
                "app.document_file_versions.document_id",
                "app.document_file_versions.id",
            ],
            name="fk_jobs_document_file_version",
        ),
    )


class Review(EntityMixin, SpaceMixin, Base):
    __tablename__ = "reviews"
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    request_id: Mapped[uuid.UUID | None] = mapped_column(comment="生成复盘草稿的幂等请求标识")
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    next_actions: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    __table_args__ = (
        UniqueConstraint(
            "workspace_id", "week_start", "timezone", "revision", name="uq_review_revision"
        ),
        UniqueConstraint("workspace_id", "request_id", name="uq_reviews_request"),
    )


class Evaluation(EntityMixin, SpaceMixin, Base):
    __tablename__ = "evaluations"
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(100), nullable=False)
    cases: Mapped[list] = mapped_column(JSONB, nullable=False)
    report: Mapped[dict] = mapped_column(JSONB, nullable=False)
