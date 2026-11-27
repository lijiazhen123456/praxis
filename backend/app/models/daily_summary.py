from datetime import date, datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DailySummary(Base):
    __tablename__ = "daily_summaries"

    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("app.workspaces.id"), primary_key=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("app.users.id"), primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    content: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
