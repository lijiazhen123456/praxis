"""Personal recruitment board, saved jobs and durable refresh runs."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, EntityMixin


class RecruitmentProfile(EntityMixin, Base):
    __tablename__ = "recruitment_profiles"
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("app.workspaces.id"), nullable=False)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("app.users.id"), nullable=False)
    experience: Mapped[str] = mapped_column(Text, nullable=False, default="")
    __table_args__ = (
        UniqueConstraint("workspace_id", "actor_id", name="uq_recruitment_profile_owner"),
    )


class RecruitmentJob(EntityMixin, Base):
    __tablename__ = "recruitment_jobs"
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("app.workspaces.id"), nullable=False)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("app.users.id"), nullable=False)
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    external_id: Mapped[str] = mapped_column(String(160), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    company: Mapped[str] = mapped_column(String(150), nullable=False)
    sector: Mapped[str] = mapped_column(String(30), nullable=False)
    location: Mapped[str] = mapped_column(String(200), nullable=False, default="未注明")
    url: Mapped[str] = mapped_column(String(1200), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    date_kind: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    bookmarked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "actor_id",
            "source",
            "external_id",
            name="uq_recruitment_job_owner_source",
        ),
        Index("ix_recruitment_jobs_owner", "workspace_id", "actor_id"),
    )


class RecruitmentRefresh(EntityMixin, Base):
    __tablename__ = "recruitment_refreshes"
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("app.workspaces.id"), nullable=False)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("app.users.id"), nullable=False)
    request_id: Mapped[UUID] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    results: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("workspace_id", "request_id", name="uq_recruitment_refresh_request"),
    )


for model, label in (
    (RecruitmentProfile, "个人招聘匹配经历"),
    (RecruitmentJob, "个人岗位发现与收藏"),
    (RecruitmentRefresh, "招聘来源抓取作业与逐源结果"),
):
    model.__table__.comment = label
