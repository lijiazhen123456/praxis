from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Task
from app.schemas.tasks import TaskCreate


class TaskRepository:
    def __init__(self, session: Session, workspace_id: UUID):
        self.session = session
        self.workspace_id = workspace_id

    def add(self, data: TaskCreate) -> Task:
        task = Task(
            **data.model_dump(),
            workspace_id=self.workspace_id,
            remaining_minutes=data.estimate_minutes,
            status="todo",
        )
        self.session.add(task)
        self.session.flush()
        return task

    def get(self, task_id: UUID) -> Task | None:
        return self.session.scalar(
            select(Task).where(
                Task.workspace_id == self.workspace_id,
                Task.id == task_id,
                Task.deleted_at.is_(None),
            )
        )

    def list_page(
        self,
        page: int,
        page_size: int,
        *,
        project_id: UUID | None = None,
        goal_id: UUID | None = None,
        status: str | None = None,
    ) -> tuple[list[Task], int]:
        conditions = [Task.workspace_id == self.workspace_id, Task.deleted_at.is_(None)]
        if project_id is not None:
            conditions.append(Task.project_id == project_id)
        if goal_id is not None:
            conditions.append(Task.goal_id == goal_id)
        conditions.append(Task.status == status if status else Task.status != "archived")
        total = self.session.scalar(select(func.count()).select_from(Task).where(*conditions))
        items = self.session.scalars(
            select(Task)
            .where(*conditions)
            .order_by(Task.updated_at.desc(), Task.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return list(items), total or 0
