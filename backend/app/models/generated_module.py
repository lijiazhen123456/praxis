"""User-published declarative modules."""

from uuid import UUID

from sqlalchemy import ForeignKey, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, EntityMixin


class GeneratedModule(EntityMixin, Base):
    __tablename__ = "generated_modules"
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("app.workspaces.id"), nullable=False)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("app.users.id"), nullable=False)
    state: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (Index("ix_generated_modules_owner", "workspace_id", "actor_id"),)
