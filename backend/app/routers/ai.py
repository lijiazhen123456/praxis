from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.dependencies import SessionDep, WorkspaceDep
from app.models.ai import AIRun
from app.routers.planning import commit
from app.schemas.ai import (
    ConfirmTaskDraftsRequest,
    ConfirmTaskDraftsResponse,
    EditDraftRequest,
    GenerateRunRequest,
    ReconcileUsageRequest,
)
from app.services import ai_runs
from app.services.ai_drafts import confirm_task_drafts
from app.services.common import scoped

router = APIRouter(prefix="/v1/workspaces/{workspace_id}/ai", tags=["ai"])


@router.post("/goal-breakdown", status_code=202)
def breakdown(body: GenerateRunRequest, context: WorkspaceDep, session: SessionDep):
    """持久入队，worker处理；HTTP断开不丢运行。"""
    return commit(
        session,
        lambda: ai_runs.public_run(
            ai_runs.enqueue(session, context.workspace_id, context.user_id, body)
        ),
    )


@router.get("/runs")
def history(
    context: WorkspaceDep,
    session: SessionDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    query = select(AIRun).where(AIRun.workspace_id == context.workspace_id)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    runs = session.scalars(
        query.order_by(AIRun.created_at.desc(), AIRun.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "items": [ai_runs.public_run(run) for run in runs],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/usage")
def usage(context: WorkspaceDep, session: SessionDep):
    from pydantic import ValidationError

    from app.services.ai_breakdown import AISettings

    result = ai_runs.usage_today(session, context.workspace_id)
    try:
        settings = AISettings()
    except ValidationError:
        return {**result, "configured": False}
    return {
        **result,
        "configured": True,
        "call_limit": settings.ai_daily_call_limit,
        "token_limit": settings.ai_daily_token_limit,
        "cost_limit": str(settings.ai_daily_cost_limit)
        if settings.ai_daily_cost_limit is not None
        else None,
        "currency": settings.ai_price_currency,
    }


@router.get("/runs/{run_id}")
def detail(run_id: UUID, context: WorkspaceDep, session: SessionDep):
    return ai_runs.public_run(scoped(session, AIRun, context.workspace_id, run_id))


@router.put("/runs/{run_id}/draft")
def save_draft(run_id: UUID, body: EditDraftRequest, context: WorkspaceDep, session: SessionDep):
    return commit(
        session,
        lambda: ai_runs.public_run(ai_runs.edit_draft(session, context.workspace_id, run_id, body)),
    )


@router.post("/runs/{run_id}/cancel")
def cancel(run_id: UUID, context: WorkspaceDep, session: SessionDep):
    return commit(
        session,
        lambda: ai_runs.public_run(ai_runs.cancel_queued(session, context.workspace_id, run_id)),
    )


@router.post("/task-drafts/confirm", response_model=ConfirmTaskDraftsResponse)
def confirm_drafts(body: ConfirmTaskDraftsRequest, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: confirm_task_drafts(session, context.workspace_id, body))


@router.post("/runs/{run_id}/reconcile-usage")
def reconcile(
    run_id: UUID, body: ReconcileUsageRequest, context: WorkspaceDep, session: SessionDep
):
    return commit(
        session,
        lambda: ai_runs.public_run(
            ai_runs.reconcile_usage(session, context.workspace_id, run_id, context.user_id, body)
        ),
    )
