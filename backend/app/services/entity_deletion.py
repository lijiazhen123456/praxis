from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.models import Goal, Project, Task
from app.models.v0 import StudySession, TaskDependency
from app.services.common import fail, row, scoped, space_lock


class DeleteEntity(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_version: int = Field(gt=0, strict=True)
    reason: str = Field(min_length=1, max_length=1000)


def delete_entity(session, context, model, entity_id, data):
    workspace_id = context.workspace_id
    space_lock(session, workspace_id)
    entity = scoped(session, model, workspace_id, entity_id)
    if entity.deleted_at is not None:
        return row(entity)
    if entity.version != data.expected_version:
        fail("ENTITY_VERSION_CONFLICT", "记录已变化，请加载最新版本后删除", 409)
    active_tasks = select(Task.id).where(
        Task.workspace_id == workspace_id, Task.deleted_at.is_(None)
    )
    if model is Goal:
        projects = select(Project.id).where(
            Project.workspace_id == workspace_id,
            Project.goal_id == entity_id,
            Project.deleted_at.is_(None),
        )
        if session.scalar(projects.limit(1)) or session.scalar(
            active_tasks.where(Task.goal_id == entity_id).limit(1)
        ):
            fail("GOAL_IN_USE", "请先解除或删除关联项目和任务", 409)
    elif model is Project:
        if session.scalar(active_tasks.where(Task.project_id == entity_id).limit(1)):
            fail("PROJECT_IN_USE", "请先解除或删除项目下的任务", 409)
        entity.template_key = None
    else:
        if session.scalar(
            select(StudySession.id)
            .where(
                StudySession.workspace_id == workspace_id,
                StudySession.task_id == entity_id,
                StudySession.ended_at.is_(None),
            )
            .limit(1)
        ):
            fail("TASK_SESSION_OPEN", "请先结束该任务的计时会话", 409)
        if session.scalar(
            select(TaskDependency.task_id)
            .where(
                TaskDependency.workspace_id == workspace_id,
                TaskDependency.depends_on_id == entity_id,
                TaskDependency.task_id.in_(active_tasks),
            )
            .limit(1)
        ):
            fail("TASK_IN_USE", "请先解除其他任务对该任务的依赖", 409)
    entity.deleted_at = datetime.now(UTC)
    entity.deleted_by = context.user_id
    entity.deletion_reason = data.reason
    entity.version += 1
    session.flush()
    return row(entity)
