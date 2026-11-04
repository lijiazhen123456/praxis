from uuid import UUID

from pydantic import BaseModel


class WorkspaceSummary(BaseModel):
    id: UUID
    name: str
    role: str


class MeResponse(BaseModel):
    id: UUID
    display_name: str
    workspaces: list[WorkspaceSummary]
