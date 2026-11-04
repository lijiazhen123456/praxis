from dataclasses import dataclass
from uuid import UUID

from app.errors import AppError
from app.models import User
from app.repositories.identity import IdentityRepository
from app.schemas.identity import MeResponse, WorkspaceSummary


@dataclass(frozen=True)
class WorkspaceContext:
    user_id: UUID
    workspace_id: UUID
    workspace_name: str
    role: str


class IdentityService:
    def __init__(self, repository: IdentityRepository):
        self.repository = repository

    def get_me(self, user: User) -> MeResponse:
        rows = self.repository.list_workspaces(user.id)

        return MeResponse(
            id=user.id,
            display_name=user.display_name,
            workspaces=[
                WorkspaceSummary(
                    id=workspace.id,
                    name=workspace.name,
                    role=membership.role,
                )
                for workspace, membership in rows
            ],
        )

    def require_workspace(
        self,
        *,
        user_id: UUID,
        workspace_id: UUID,
    ) -> WorkspaceContext:
        result = self.repository.find_membership(
            user_id=user_id,
            workspace_id=workspace_id,
        )

        if result is None:
            raise AppError(
                code="WORKSPACE_NOT_ACCESSIBLE",
                message="空间不存在或不可访问",
                status_code=404,
            )

        workspace, membership = result

        return WorkspaceContext(
            user_id=user_id,
            workspace_id=workspace.id,
            workspace_name=workspace.name,
            role=membership.role,
        )
