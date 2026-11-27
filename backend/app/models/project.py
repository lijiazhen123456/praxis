import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, EntityMixin


class Project(EntityMixin, Base):
    __tablename__ = "projects"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app.workspaces.id", ondelete="RESTRICT"),
        nullable=False,
    )

    goal_id: Mapped[uuid.UUID | None] = mapped_column()

    template_key: Mapped[str | None] = mapped_column(String(80))

    title: Mapped[str] = mapped_column(String(100), nullable=False)
    business_problem: Mapped[str] = mapped_column(Text, nullable=False)
    value_hypothesis: Mapped[str] = mapped_column(Text, nullable=False)
    acceptance: Mapped[str] = mapped_column(Text, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(comment="执行软删除的用户标识")
    deletion_reason: Mapped[str | None] = mapped_column(String(1000), comment="软删除原因")

    __table_args__ = (
        UniqueConstraint("workspace_id", "id", name="uq_projects_workspace_id"),
        UniqueConstraint(
            "workspace_id",
            "template_key",
            name="uq_projects_workspace_template",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "goal_id"],
            ["app.goals.workspace_id", "app.goals.id"],
            name="fk_projects_workspace_goal",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "char_length(btrim(title)) > 0",
            name="title_not_blank",
        ),
        CheckConstraint("version > 0", name="version_positive"),
    )
