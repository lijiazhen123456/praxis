from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Membership, Workspace


class IdentityRepository:
    def __init__(self, session: Session):
        self.session = session

    def list_workspaces(
        self,
        user_id: UUID,
    ) -> list[tuple[Workspace, Membership]]:
        rows = self.session.execute(
            select(Workspace, Membership)
            .join(
                Membership,
                Membership.workspace_id == Workspace.id,
            )
            .where(Membership.user_id == user_id)
            .order_by(Workspace.created_at, Workspace.id)
        ).all()

        return [(workspace, membership) for workspace, membership in rows]

    def find_membership(
        self,
        *,
        user_id: UUID,
        workspace_id: UUID,
    ) -> tuple[Workspace, Membership] | None:
        row = self.session.execute(
            select(Workspace, Membership)
            .join(
                Membership,
                Membership.workspace_id == Workspace.id,
            )
            .where(
                Workspace.id == workspace_id,
                Membership.user_id == user_id,
            )
            .execution_options(populate_existing=True)
        ).one_or_none()

        if row is None:
            return None

        workspace, membership = row
        return workspace, membership
