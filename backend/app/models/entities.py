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


class User(EntityMixin, Base):
    __tablename__ = "users"
    password_hash: Mapped[str | None] = mapped_column(String(160))

    email: Mapped[str] = mapped_column(
        String(254),
        nullable=False,
        unique=True,
    )

    display_name: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "email = lower(btrim(email)) AND char_length(email) > 0",
            name="email_normalized",
        ),
        CheckConstraint(
            "char_length(btrim(display_name)) > 0",
            name="display_name_not_blank",
        ),
        CheckConstraint("version > 0", name="version_positive"),
    )


class Workspace(EntityMixin, Base):
    __tablename__ = "workspaces"

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    personal_owner_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app.users.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    __table_args__ = (
        CheckConstraint(
            "char_length(btrim(name)) > 0",
            name="name_not_blank",
        ),
        CheckConstraint("version > 0", name="version_positive"),
    )


class Membership(EntityMixin, Base):
    __tablename__ = "memberships"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app.users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app.workspaces.id", ondelete="RESTRICT"),
        nullable=False,
    )

    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="member",
        server_default=text("'member'"),
    )

    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "user_id",
            name="uq_memberships_workspace_user",
        ),
        CheckConstraint(
            "role IN ('owner', 'member', 'viewer')",
            name="role_valid",
        ),
        CheckConstraint("version > 0", name="version_positive"),
        Index("ix_memberships_user_id", "user_id"),
    )


class Goal(EntityMixin, Base):
    __tablename__ = "goals"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app.workspaces.id", ondelete="RESTRICT"),
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default=text("''"),
    )

    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="active",
        server_default=text("'active'"),
    )

    target_date: Mapped[date | None] = mapped_column(Date)

    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(comment="执行软删除的用户标识")
    deletion_reason: Mapped[str | None] = mapped_column(String(1000), comment="软删除原因")

    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "id",
            name="uq_goals_workspace_id",
        ),
        CheckConstraint(
            "char_length(btrim(title)) > 0",
            name="title_not_blank",
        ),
        CheckConstraint(
            "status IN ('active', 'paused', 'completed', 'archived')",
            name="status_valid",
        ),
        CheckConstraint(
            "char_length(description) <= 2000",
            name="description_length",
        ),
        CheckConstraint("version > 0", name="version_positive"),
        Index(
            "ix_goals_workspace_status",
            "workspace_id",
            "status",
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )


class Task(EntityMixin, Base):
    __tablename__ = "tasks"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app.workspaces.id", ondelete="RESTRICT"),
        nullable=False,
    )

    goal_id: Mapped[uuid.UUID | None] = mapped_column()
    project_id: Mapped[uuid.UUID | None] = mapped_column()
    priority: Mapped[int] = mapped_column(
        Integer, nullable=False, default=3, server_default=text("3")
    )
    due_date: Mapped[date | None] = mapped_column(Date)

    title: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default=text("''"),
    )

    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="todo",
        server_default=text("'todo'"),
    )

    estimate_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    remaining_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    acceptance: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )

    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(comment="执行软删除的用户标识")
    deletion_reason: Mapped[str | None] = mapped_column(String(1000), comment="软删除原因")

    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "id",
            name="uq_tasks_workspace_id",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "project_id"],
            ["app.projects.workspace_id", "app.projects.id"],
            name="fk_tasks_workspace_project",
            ondelete="RESTRICT",
        ),
        CheckConstraint("priority BETWEEN 1 AND 5", name="priority_valid"),
        ForeignKeyConstraint(
            ["workspace_id", "goal_id"],
            ["app.goals.workspace_id", "app.goals.id"],
            name="fk_tasks_workspace_goal",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "char_length(btrim(title)) > 0",
            name="title_not_blank",
        ),
        CheckConstraint(
            "status IN ('todo', 'doing', 'blocked', 'pending_acceptance', 'done', 'archived')",
            name="status_valid",
        ),
        CheckConstraint(
            "estimate_minutes > 0",
            name="estimate_minutes_positive",
        ),
        CheckConstraint(
            "remaining_minutes >= 0",
            name="remaining_minutes_nonnegative",
        ),
        CheckConstraint(
            "remaining_minutes <= estimate_minutes",
            name="remaining_minutes_within_estimate",
        ),
        CheckConstraint(
            "jsonb_typeof(acceptance) = 'array'",
            name="acceptance_array",
        ),
        CheckConstraint("version > 0", name="version_positive"),
        Index(
            "ix_tasks_workspace_status",
            "workspace_id",
            "status",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_tasks_workspace_goal", "workspace_id", "goal_id"),
    )
