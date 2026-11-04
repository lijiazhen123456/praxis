from typing import Annotated
from uuid import UUID

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, StringConstraints

NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class LinkArtifact(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=100)
    uri: AnyHttpUrl
    summary: str = Field(min_length=1, max_length=5000)
    previous_version_id: UUID | None = None


class EvidenceInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    task_id: UUID
    artifact_version_id: UUID
    run_result: str = Field(min_length=1, max_length=5000)


class AcceptanceInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_version: int = Field(gt=0, strict=True)
    command_key: UUID
    checks: list[bool]
    evidence_ids: list[UUID] = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=2000)


class SkillInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    skill_code: str = Field(min_length=1, max_length=40)
    target_level: int = Field(ge=1, le=3, strict=True)
    self_level: int | None = Field(default=None, ge=0, le=3, strict=True)


class RatingInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    evidence_id: UUID
    skill_code: str = Field(min_length=1, max_length=40)
    level: int = Field(ge=0, le=3, strict=True)
    reason: str = Field(min_length=1, max_length=2000)
    rubric_version: str = Field(min_length=1, max_length=40)


class CustomSkillInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    code: str = Field(pattern=r"^custom_[a-z0-9_]{1,30}$")
    name: str = Field(min_length=1, max_length=100)
