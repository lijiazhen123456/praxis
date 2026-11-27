from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ReviewDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    week_start: date
    timezone: str = "Asia/Shanghai"
    request_id: UUID | None = None


class ReviewConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_version: int = Field(gt=0, strict=True)
    summary: str = Field(min_length=1, max_length=10000)
    next_actions: list[str] = Field(default_factory=list, max_length=20)


class EvaluationCase(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    case_id: str = Field(min_length=1, max_length=100)
    requirement: str = Field(min_length=1, max_length=100)
    input: str = Field(default="", max_length=10000)
    expected: str = Field(min_length=1, max_length=10000)
    actual: str = Field(default="", max_length=10000)
    status: Literal["pass", "fail", "na"]
    reason: str = Field(min_length=1, max_length=2000)
    critical: bool = False
    score: int | None = Field(default=None, ge=0, le=2, strict=True)


class EvaluationInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=100)
    dataset_version: str = Field(min_length=1, max_length=100)
    cases: list[EvaluationCase] = Field(min_length=1, max_length=100)
