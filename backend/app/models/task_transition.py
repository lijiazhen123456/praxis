import uuid

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, EntityMixin


class TaskTransition(EntityMixin, Base):
    __tablename__ = "task_transitions"

    workspace_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    task_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    actor_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    from_status: Mapped[str] = mapped_column(String(24), nullable=False)
    to_status: Mapped[str] = mapped_column(String(24), nullable=False)
    task_version: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "task_id"],
            ["app.tasks.workspace_id", "app.tasks.id"],
            name="fk_task_transitions_workspace_task",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["actor_id"], ["app.users.id"], name="fk_task_transitions_actor", ondelete="RESTRICT"
        ),
        CheckConstraint("task_version > 0", name="task_version_positive"),
    )
