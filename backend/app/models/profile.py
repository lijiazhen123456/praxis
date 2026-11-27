import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, EntityMixin


class UserProfile(EntityMixin, Base):
    __tablename__ = "user_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app.users.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )

    timezone: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="Asia/Shanghai",
        server_default=text("'Asia/Shanghai'"),
    )

    background: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default=text("''"),
    )

    direction: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="自主学习",
        server_default=text("'自主学习'"),
    )

    weekly_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=600,
        server_default=text("600"),
    )

    initialized: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )

    __table_args__ = (
        CheckConstraint(
            "weekly_minutes BETWEEN 0 AND 2400 AND mod(weekly_minutes, 30) = 0",
            name="weekly_minutes_valid",
        ),
        CheckConstraint(
            "char_length(background) <= 2000",
            name="background_length",
        ),
        CheckConstraint("version > 0", name="version_positive"),
    )
