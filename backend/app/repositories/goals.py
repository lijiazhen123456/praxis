from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Goal


class GoalRepository:
    def __init__(self, session: Session, workspace_id: UUID):
        self.session = session
        self.workspace_id = workspace_id

    def add(
        self,
        *,
        title: str,
        description: str,
        target_date,
    ) -> Goal:
        goal = Goal(
            workspace_id=self.workspace_id,
            title=title,
            description=description,
            target_date=target_date,
            status="active",
        )
        self.session.add(goal)
        self.session.flush()
        return goal

    def get(self, goal_id: UUID) -> Goal | None:
        return self.session.scalar(
            select(Goal).where(
                Goal.id == goal_id,
                Goal.workspace_id == self.workspace_id,
                Goal.deleted_at.is_(None),
            )
        )

    def list_page(self, *, page: int, page_size: int, status: str | None = None):
        conditions = [
            Goal.workspace_id == self.workspace_id,
            Goal.deleted_at.is_(None),
        ]
        conditions.append(Goal.status == status if status else Goal.status != "archived")

        total = self.session.scalar(select(func.count()).select_from(Goal).where(*conditions))

        items = self.session.scalars(
            select(Goal)
            .where(*conditions)
            .order_by(Goal.updated_at.desc(), Goal.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        return list(items), total or 0
