from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query

from app.dependencies import OwnerDep, SessionDep, WorkspaceDep
from app.http_errors import ErrorResponse
from app.models import Task
from app.repositories.tasks import TaskRepository
from app.routers.planning import commit
from app.schemas.tasks import TaskCreate, TaskPage, TaskResponse, TaskTransitionInput, TaskUpdate
from app.services.entity_deletion import DeleteEntity, delete_entity
from app.services.tasks import TaskService

router = APIRouter(
    prefix="/v1/workspaces/{workspace_id}/tasks",
    tags=["tasks"],
    responses={code: {"model": ErrorResponse} for code in (401, 404, 409, 422, 503)},
)


@router.post("", response_model=TaskResponse, status_code=201)
def create_task(data: TaskCreate, context: WorkspaceDep, session: SessionDep):
    try:
        result = TaskService(TaskRepository(session, context.workspace_id)).create(data)
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise


@router.get("", response_model=TaskPage)
def list_tasks(
    context: WorkspaceDep,
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    project_id: UUID | None = None,
    goal_id: UUID | None = None,
    status: Literal["todo", "doing", "blocked", "pending_acceptance", "done", "archived"]
    | None = None,
):
    return TaskService(TaskRepository(session, context.workspace_id)).list_page(
        page, page_size, project_id=project_id, goal_id=goal_id, status=status
    )


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(task_id: UUID, context: WorkspaceDep, session: SessionDep):
    return TaskService(TaskRepository(session, context.workspace_id)).get(task_id)


@router.delete("/{task_id}")
def delete_task(task_id: UUID, data: DeleteEntity, context: OwnerDep, session: SessionDep):
    return commit(session, lambda: delete_entity(session, context, Task, task_id, data))


@router.post("/{task_id}/transitions", response_model=TaskResponse)
def transition_task(
    task_id: UUID, data: TaskTransitionInput, context: WorkspaceDep, session: SessionDep
):
    try:
        result = TaskService(TaskRepository(session, context.workspace_id)).transition(
            task_id, data, context.user_id
        )
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise


@router.patch("/{task_id}", response_model=TaskResponse)
def edit_task(task_id: UUID, data: TaskUpdate, context: WorkspaceDep, session: SessionDep):
    from app.repositories.goals import GoalRepository
    from app.services.common import fail, space_lock, task_for
    from app.services.projects import ProjectService

    try:
        space_lock(session, context.workspace_id)
        task = task_for(session, context.workspace_id, task_id)
        if task.version != data.expected_version:
            fail("TASK_VERSION_CONFLICT", "任务已变化，请加载最新版本", 409)
        if task.status not in {"todo", "doing", "blocked"}:
            fail("TASK_NOT_EDITABLE", "请先退回处理或重新打开任务，再编辑内容")
        if data.goal_id and GoalRepository(session, context.workspace_id).get(data.goal_id) is None:
            fail("GOAL_NOT_ACCESSIBLE", "目标不存在或不可访问", 404)
        if data.project_id:
            project = ProjectService(session, context.workspace_id).get(data.project_id)
            if project.goal_id and project.goal_id != data.goal_id:
                fail("PROJECT_GOAL_MISMATCH", "任务目标必须与项目关联目标一致")
        for key, value in data.model_dump(exclude={"expected_version"}).items():
            setattr(task, key, value)
        task.version += 1
        session.flush()
        result = TaskResponse.model_validate(task)
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise
