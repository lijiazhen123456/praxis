from uuid import UUID

from fastapi import APIRouter
from sqlalchemy import select

from app.dependencies import SessionDep, WorkspaceDep
from app.models import Task
from app.models.v0 import PlanRevision, StudySession, TaskDependency, WeeklyPlan
from app.schemas.planning import DependencyInput, PlanInput, SessionEnd, SessionStart, VersionInput
from app.services import planning
from app.services.common import row, scoped

router = APIRouter(prefix="/v1/workspaces/{workspace_id}", tags=["planning"])


def commit(session, operation):
    try:
        result = operation()
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise


@router.get("/dependencies")
def dependencies(context: WorkspaceDep, session: SessionDep):
    active = select(Task.id).where(
        Task.workspace_id == context.workspace_id, Task.deleted_at.is_(None)
    )
    return [
        row(d)
        for d in session.scalars(
            select(TaskDependency).where(
                TaskDependency.workspace_id == context.workspace_id,
                TaskDependency.task_id.in_(active),
                TaskDependency.depends_on_id.in_(active),
            )
        )
    ]


@router.post("/tasks/{task_id}/dependencies")
def add_dependency(
    task_id: UUID, data: DependencyInput, context: WorkspaceDep, session: SessionDep
):
    commit(
        session,
        lambda: planning.dependency(session, context.workspace_id, task_id, data.depends_on_id),
    )
    return {"ok": True}


@router.delete("/tasks/{task_id}/dependencies/{parent_id}")
def remove_dependency(task_id: UUID, parent_id: UUID, context: WorkspaceDep, session: SessionDep):
    commit(
        session,
        lambda: planning.dependency(session, context.workspace_id, task_id, parent_id, True),
    )
    return {"ok": True}


@router.post("/plans/draft")
def draft(data: PlanInput, context: WorkspaceDep, session: SessionDep):
    return commit(
        session, lambda: planning.draft_plan(session, context.workspace_id, context.user_id, data)
    )


@router.get("/plans")
def plans(context: WorkspaceDep, session: SessionDep):
    confirmed = (
        planning.plan_revisions(session, context.workspace_id, WeeklyPlan.id)
        .with_only_columns(PlanRevision.snapshot)
        .correlate(WeeklyPlan)
        .limit(1)
        .scalar_subquery()
    )
    return [
        {**row(plan), "confirmed": snapshot}
        for plan, snapshot in session.execute(
            select(WeeklyPlan, confirmed)
            .where(WeeklyPlan.workspace_id == context.workspace_id)
            .order_by(WeeklyPlan.week_start.desc())
        )
    ]


@router.post("/plans/{plan_id}/confirm")
def confirm(plan_id: UUID, data: VersionInput, context: WorkspaceDep, session: SessionDep):
    return commit(
        session,
        lambda: planning.confirm_plan(
            session, context.workspace_id, plan_id, data.expected_version
        ),
    )


@router.get("/plans/{plan_id}/revisions")
def revisions(plan_id: UUID, context: WorkspaceDep, session: SessionDep):
    scoped(session, WeeklyPlan, context.workspace_id, plan_id)
    return [
        row(p)
        for p in session.scalars(planning.plan_revisions(session, context.workspace_id, plan_id))
    ]


@router.get("/sessions")
def sessions(context: WorkspaceDep, session: SessionDep):
    return [
        row(s)
        for s in session.scalars(
            select(StudySession)
            .where(
                StudySession.workspace_id == context.workspace_id,
                StudySession.user_id == context.user_id,
            )
            .order_by(StudySession.started_at.desc())
            .limit(100)
        )
    ]


@router.post("/sessions/start")
def start(data: SessionStart, context: WorkspaceDep, session: SessionDep):
    return commit(
        session,
        lambda: planning.start_session(
            session, context.workspace_id, context.user_id, data.task_id
        ),
    )


@router.post("/sessions/{session_id}/end")
def end(session_id: UUID, data: SessionEnd, context: WorkspaceDep, session: SessionDep):
    return commit(
        session,
        lambda: planning.end_session(
            session, context.workspace_id, context.user_id, session_id, data
        ),
    )
