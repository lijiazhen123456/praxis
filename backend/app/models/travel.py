from uuid import UUID

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, EntityMixin


class TravelState(EntityMixin, Base):
    __tablename__ = "travel_states"
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("app.workspaces.id"), nullable=False)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("app.users.id"), nullable=False)
    state: Mapped[dict] = mapped_column(
        JSONB, nullable=False, comment="个人旅行目标、文字练习和词汇复习，不包含音频"
    )
    __table_args__ = (UniqueConstraint("workspace_id", "actor_id", name="uq_travel_state_owner"),)


TravelState.__table__.comment = "个人旅行英语进度云端快照"
