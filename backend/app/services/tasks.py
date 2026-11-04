from uuid import UUID

from sqlalchemy import func, select, update

from app.domain.task_policy import validate_transition
from app.errors import AppError
from app.models import Task, TaskTransition
from app.models.v0 import TaskDependency
from app.repositories.goals import GoalRepository
from app.repositories.tasks import TaskRepository
from app.schemas.tasks import TaskCreate, TaskPage, TaskResponse, TaskTransitionInput
from app.services.common import fail, space_lock
from app.services.evidence import valid_evidence
from app.services.projects import ProjectService


class TaskService:
    def __init__(self, repository: TaskRepository):
        self.repository = repository

    def create(self, data: TaskCreate) -> TaskResponse:
        space_lock(self.repository.session, self.repository.workspace_id)
        if data.goal_id is not None:
            goal = GoalRepository(self.repository.session, self.repository.workspace_id).get(
                data.goal_id
            )
            if goal is None:
                raise AppError(
                    code="GOAL_NOT_ACCESSIBLE", message="目标不存在或不可访问", status_code=404
                )
        if data.project_id is not None:
            project = ProjectService(self.repository.session, self.repository.workspace_id).get(
                data.project_id
            )
            if project.goal_id is not None and data.goal_id != project.goal_id:
                raise AppError(
                    code="PROJECT_GOAL_MISMATCH",
                    message="任务目标必须与项目目标一致",
                    status_code=422,
                )
        return TaskResponse.model_validate(self.repository.add(data))

    def get(self, task_id: UUID) -> TaskResponse:
        task = self.repository.get(task_id)
        if task is None:
            raise AppError(
                code="TASK_NOT_ACCESSIBLE", message="任务不存在或不可访问", status_code=404
            )
        return TaskResponse.model_validate(task)

    def list_page(
        self,
        page: int,
        page_size: int,
        *,
        project_id: UUID | None = None,
        goal_id: UUID | None = None,
        status: str | None = None,
    ) -> TaskPage:
        if project_id is not None:
            ProjectService(self.repository.session, self.repository.workspace_id).get(project_id)
        if (
            goal_id is not None
            and GoalRepository(self.repository.session, self.repository.workspace_id).get(goal_id)
            is None
        ):
            raise AppError(
                code="GOAL_NOT_ACCESSIBLE", message="目标不存在或不可访问", status_code=404
            )
        items, total = self.repository.list_page(
            page, page_size, project_id=project_id, goal_id=goal_id, status=status
        )
        return TaskPage(
            items=[TaskResponse.model_validate(item) for item in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    def transition(self, task_id: UUID, data: TaskTransitionInput, actor_id: UUID) -> TaskResponse:
        space_lock(self.repository.session, self.repository.workspace_id)
        task = self.repository.get(task_id)
        if task is None:
            raise AppError(
                code="TASK_NOT_ACCESSIBLE", message="任务不存在或不可访问", status_code=404
            )
        if task.version != data.expected_version:
            raise AppError(
                code="TASK_VERSION_CONFLICT",
                message="任务已被修改，请加载最新版本",
                status_code=409,
            )
        old_status = task.status
        validate_transition(old_status, data.target_status, data.reason)
        session = self.repository.session
        if data.target_status == "doing":
            dependencies = session.scalars(
                select(TaskDependency).where(
                    TaskDependency.workspace_id == self.repository.workspace_id,
                    TaskDependency.task_id == task_id,
                )
            )
            for dependency in dependencies:
                parent = self.repository.get(dependency.depends_on_id)
                if parent is None or parent.status != "done":
                    fail("DEPENDENCY_NOT_DONE", "前置任务尚未完成，不能开始")
        if data.target_status == "pending_acceptance" and not valid_evidence(
            session, self.repository.workspace_id, task_id
        ):
            fail("EVIDENCE_REQUIRED", "请先关联可复核的产物证据和运行结果")
        version = session.execute(
            update(Task)
            .where(
                Task.workspace_id == self.repository.workspace_id,
                Task.id == task_id,
                Task.version == data.expected_version,
                Task.status == old_status,
                Task.deleted_at.is_(None),
            )
            .values(status=data.target_status, version=Task.version + 1, updated_at=func.now())
            .returning(Task.version)
            .execution_options(synchronize_session=False)
        ).scalar_one_or_none()
        if version is None:
            raise AppError(
                code="TASK_VERSION_CONFLICT",
                message="任务已被修改，请加载最新版本",
                status_code=409,
            )
        session.add(
            TaskTransition(
                workspace_id=self.repository.workspace_id,
                task_id=task_id,
                actor_id=actor_id,
                from_status=old_status,
                to_status=data.target_status,
                task_version=version,
                reason=data.reason,
            )
        )
        session.flush()
        session.refresh(task)
        return TaskResponse.model_validate(task)
