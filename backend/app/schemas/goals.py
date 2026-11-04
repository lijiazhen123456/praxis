from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

GoalStatus = Literal["active", "paused", "completed", "archived"]


class GoalCreate(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    title: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=2000)
    target_date: date | None = None


class GoalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    title: str
    description: str
    status: GoalStatus
    target_date: date | None
    version: int
    created_at: datetime
    updated_at: datetime


class GoalPage(BaseModel):
    items: list[GoalResponse]
    total: int
    page: int
    page_size: int


class GoalUpdate(GoalCreate):
    expected_version: int = Field(gt=0, strict=True)
    status: GoalStatus
    reason: str = Field(default="", max_length=2000)
