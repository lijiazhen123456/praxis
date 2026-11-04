from uuid import UUID

from fastapi.encoders import jsonable_encoder
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Task, Workspace


def fail(code: str, message: str, status: int = 422):
    raise AppError(code=code, message=message, status_code=status)


def space_lock(session: Session, workspace_id: UUID):
    session.execute(select(Workspace).where(Workspace.id == workspace_id).with_for_update())


def scoped(session: Session, model, workspace_id: UUID, entity_id: UUID):
    entity = session.scalar(
        select(model).where(model.workspace_id == workspace_id, model.id == entity_id)
    )
    if entity is None:
        fail("NOT_ACCESSIBLE", "记录不存在或不可访问", 404)
    return entity


def task_for(session: Session, workspace_id: UUID, task_id: UUID) -> Task:
    task = scoped(session, Task, workspace_id, task_id)
    if task.deleted_at is not None:
        fail("NOT_ACCESSIBLE", "任务不存在或不可访问", 404)
    return task


def row(entity):
    return jsonable_encoder(
        {column.key: getattr(entity, column.key) for column in inspect(type(entity)).columns}
    )
