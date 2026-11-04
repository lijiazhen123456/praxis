from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ProjectImport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal_id: UUID | None = None


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    goal_id: UUID | None
    title: str
    business_problem: str
    value_hypothesis: str
    acceptance: str
