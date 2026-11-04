from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.tasks import AcceptanceItem


class SelectedTaskDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=100)
    estimate_minutes: int = Field(gt=0, le=2400, strict=True)
    acceptance: list[AcceptanceItem] = Field(min_length=1, max_length=5)


class ConfirmTaskDraftsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    goal_id: UUID
    tasks: list[SelectedTaskDraft] = Field(min_length=1, max_length=10)
    run_id: UUID | None = None
    expected_version: int | None = Field(default=None, gt=0)


class ConfirmTaskDraftsResponse(BaseModel):
    task_ids: list[UUID]
    count: int


class GenerationInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    goal: str = Field(min_length=1, max_length=1000)
    background: str = Field(min_length=1, max_length=2000)
    weekly_hours: int = Field(ge=1, le=40, strict=True)
    weeks: int = Field(default=1, ge=1, le=12, strict=True)


class GenerateRunRequest(GenerationInput):
    request_id: UUID
    allow_external: bool


class EditDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(gt=0)
    goal_id: UUID | None = None
    tasks: list[SelectedTaskDraft] = Field(min_length=1, max_length=10)


class ReconcileUsageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_version: int = Field(gt=0)
    prompt_tokens: int = Field(ge=0, strict=True)
    completion_tokens: int = Field(ge=0, strict=True)
    note: str = Field(min_length=1, max_length=500)
