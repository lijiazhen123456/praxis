from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

AcceptanceItem = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]


class TaskCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=2000)
    goal_id: UUID | None = None
    project_id: UUID | None = None
    priority: int = Field(default=3, ge=1, le=5, strict=True)
    due_date: date | None = None
    estimate_minutes: int = Field(gt=0, le=10080, strict=True)
    acceptance: list[AcceptanceItem] = Field(min_length=1, max_length=50)


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    workspace_id: UUID
    goal_id: UUID | None
    project_id: UUID | None
    priority: int
    due_date: date | None
    title: str
    description: str
    status: Literal["todo", "doing", "blocked", "pending_acceptance", "done", "archived"]
    estimate_minutes: int
    remaining_minutes: int
    acceptance: list[str]
    version: int
    created_at: datetime
    updated_at: datetime


class TaskPage(BaseModel):
    items: list[TaskResponse]
    total: int
    page: int
    page_size: int


class TaskTransitionInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    expected_version: int = Field(gt=0, strict=True)
    target_status: Literal["doing", "blocked", "pending_acceptance", "done", "archived"]
    reason: str = Field(default="", max_length=1000)


class TaskUpdate(TaskCreate):
    expected_version: int = Field(gt=0, strict=True)
    remaining_minutes: int = Field(ge=0, le=10080, strict=True)

    @model_validator(mode="after")
    def remaining_within_estimate(self):
        if self.remaining_minutes > self.estimate_minutes:
            raise ValueError("剩余分钟不能超过预计分钟")
        return self
