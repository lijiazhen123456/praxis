from datetime import date
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProfileInput(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    display_name: str = Field(min_length=1, max_length=30)
    timezone: str = "Asia/Shanghai"
    background: str = Field(default="", max_length=2000)
    direction: str = Field(min_length=1, max_length=100)
    weekly_hours: Decimal = Field(ge=0, le=40)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("请输入有效时区") from None
        return value

    @field_validator("weekly_hours")
    @classmethod
    def validate_hours(cls, value: Decimal) -> Decimal:
        if value % Decimal("0.5") != 0:
            raise ValueError("可用时间必须是 0.5 小时的整数倍")
        return value


class SetupInput(ProfileInput):
    first_goal_title: str = Field(min_length=1, max_length=100)
    first_goal_date: date | None = None


class ProfileResponse(BaseModel):
    display_name: str
    timezone: str
    background: str
    direction: str
    weekly_minutes: int
    initialized: bool
