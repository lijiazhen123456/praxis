from datetime import date
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PlanInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    week_start: date
    timezone: str = "Asia/Shanghai"
    budget_minutes: int | None = Field(default=None, ge=0, le=2400, strict=True)
    buffer_percent: int = Field(default=20, ge=0, le=100, strict=True)
    expected_version: int | None = Field(default=None, gt=0)

    @field_validator("week_start")
    @classmethod
    def monday(cls, value):
        if value.weekday() != 0:
            raise ValueError("请选择周一作为周起始")
        return value

    @field_validator("timezone")
    @classmethod
    def timezone_valid(cls, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("时区无效") from None
        return value


class VersionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(gt=0, strict=True)


class DependencyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    depends_on_id: UUID


class SessionStart(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: UUID


class SessionEnd(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    confirmed: bool
    note: str = Field(default="", max_length=1000)
