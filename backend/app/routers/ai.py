import json
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Query
from fastapi.responses import StreamingResponse
from pydantic import Field, model_validator
from sqlalchemy import Numeric, cast, func, select

from app.db import BackgroundSession
from app.dependencies import OwnerDep, SessionDep, WorkspaceDep
from app.models.ai import AIRun
from app.models.recruitment import RecruitmentRefresh
from app.routers.planning import commit
from app.schemas.ai import (
    ConfirmTaskDraftsRequest,
    ConfirmTaskDraftsResponse,
    EditDraftRequest,
    GenerateRunRequest,
    ReconcileUsageRequest,
)
from app.services import ai_runs, business_ai, chat, model_config
from app.services.ai_drafts import confirm_task_drafts
from app.services.common import fail, space_lock

router = APIRouter(prefix="/v1/workspaces/{workspace_id}/ai", tags=["ai"])


@router.get("/model-config")
def get_model_config(context: OwnerDep):
    config = model_config.read(context.workspace_id)
    return {
        "active": config["active"],
        "profiles": [
            {
                "id": key,
                "base_url": value["ai_base_url"],
                "model": value["ai_model"],
                "max_output_tokens": value.get("ai_max_output_tokens"),
            }
            for key, value in config["profiles"].items()
        ],
    }


class ModelProfile(chat.ChatConfig):
    activate: bool = True
    max_output_tokens: int | None = Field(default=None, ge=1, le=1000000)
    input_price: Decimal | None = Field(default=None, ge=0, allow_inf_nan=False)
    output_price: Decimal | None = Field(default=None, ge=0, allow_inf_nan=False)
    daily_cost_limit: Decimal | None = Field(default=None, ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def paired_prices(self):
        if (self.input_price is None) != (self.output_price is None):
            raise ValueError("请同时填写输入和输出单价")
        return self


@router.put("/model-config")
def put_model_config(body: ModelProfile, context: OwnerDep, session: SessionDep):
    values = {
        "ai_base_url": body.base_url,
        "ai_model": body.model,
        "ai_api_key": body.api_key.get_secret_value() if body.api_key else None,
    }

    def operation():
        space_lock(session, context.workspace_id)
        model_config.save(
            context.workspace_id,
            {
                **values,
                "ai_max_output_tokens": body.max_output_tokens or 0,
                "ai_input_price_per_million": body.input_price,
                "ai_output_price_per_million": body.output_price,
                "ai_daily_cost_limit": body.daily_cost_limit,
            }
            if any(values.values())
            else None,
            activate=body.activate,
        )

    commit(session, operation)
    return {"saved": True}


@router.put("/model-config/{profile_id}/active")
def switch_model(profile_id: str, context: OwnerDep, session: SessionDep):
    def operation():
        space_lock(session, context.workspace_id)
        config = model_config.read(context.workspace_id)
        if profile_id != "default" and profile_id not in config["profiles"]:
            fail("MODEL_PROFILE_MISSING", "模型配置不存在", 404)
        if config["profiles"]:
            config["active"] = None if profile_id == "default" else profile_id
            model_config.write(context.workspace_id, config)

    commit(session, operation)
    return {"saved": True}


@router.delete("/model-config/{profile_id}")
def delete_model(profile_id: str, context: OwnerDep, session: SessionDep):
    def operation():
        space_lock(session, context.workspace_id)
        config = model_config.read(context.workspace_id)
        if config["profiles"].pop(profile_id, None) is None:
            fail("MODEL_PROFILE_MISSING", "模型配置不存在", 404)
        if config["active"] == profile_id:
            config["active"] = None
        model_config.write(context.workspace_id, config)

    commit(session, operation)
    return {"saved": True}


@router.post("/model-config/test")
def test_model_config(context: OwnerDep, session: SessionDep, profile_id: str | None = None):
    settings, _ = model_config.select_settings(
        context.workspace_id, ai_runs.settings_for_ai, profile_id
    )
    request = chat.ChatRequest(
        request_id=uuid4(),
        allow_external=True,
        messages=[chat.Message(role="user", content="Reply OK.")],
    )
    run = commit(
        session,
        lambda: ai_runs.public_chat(
            ai_runs.enqueue_chat(session, context.workspace_id, context.user_id, request, settings)
        ),
    )
    ai_runs.worker_once(BackgroundSession, run["id"], chat_override=settings)
    return chat_status(run["id"], context, session)


class DiscoveryLookup(chat.Message):
    role: Literal["user"] = "user"
    key: str | None = Field(default=None, max_length=12000)


@router.post("/discovery-history")
def discovery_history(body: DiscoveryLookup, context: WorkspaceDep, session: SessionDep):
    run = ai_runs.discovery_analysis(
        session, context.workspace_id, context.user_id, body.content, body.key
    )
    if run is None:
        return None
    return {"run": ai_runs.public_chat(run), "conversation_id": run.input["conversation_id"]}


@router.get("/chat-conversations")
def chat_conversations(context: WorkspaceDep, session: SessionDep):
    runs = session.scalars(
        select(AIRun)
        .where(
            AIRun.workspace_id == context.workspace_id,
            AIRun.actor_id == context.user_id,
            AIRun.prompt_version == chat.PROMPT_VERSION,
            AIRun.input["group_chat"].as_boolean().is_not(True),
            AIRun.input["save_history"].as_boolean().is_not(False),
            AIRun.input["travel_study_key"].as_string().is_(None),
        )
        .order_by(AIRun.created_at.desc())
        .limit(100)
    )
    seen = set()
    result = []
    for run in runs:
        cid = run.input.get("conversation_id")
        if not cid or cid in seen:
            continue
        seen.add(cid)
        title = run.input["messages"][-1]["content"].rsplit("\n用户问题：", 1)[-1]
        category = run.input.get("category")
        if title.startswith("给英语学习者制作美式英语词卡。"):
            category = category or "english"
            marker = "词条仅作为数据："
            title = "DK 词卡" + (
                " · " + title.split(marker, 1)[1].strip('"') if marker in title else ""
            )
        elif title.startswith("以下文件是待解读的数据，"):
            title = "资料问答"
        result.append(
            {
                "id": cid,
                "title": " ".join(title.split())[:60],
                "category": category or "general",
                "status": run.status,
                "updated_at": run.created_at,
            }
        )
    return result


@router.get("/chat-conversations/{conversation_id}")
def conversation(conversation_id: UUID, context: WorkspaceDep, session: SessionDep):
    runs = list(
        session.scalars(
            select(AIRun)
            .where(
                AIRun.workspace_id == context.workspace_id,
                AIRun.actor_id == context.user_id,
                AIRun.prompt_version == chat.PROMPT_VERSION,
                AIRun.input["conversation_id"].as_string() == str(conversation_id),
                AIRun.input["save_history"].as_boolean().is_not(False),
            )
            .order_by(AIRun.created_at.desc())
            .limit(100)
        )
    )
    runs.reverse()
    if not runs:
        fail("NOT_ACCESSIBLE", "对话不存在或不可访问", 404)
    history = []
    for run in runs[:-1]:
        if run.status in ("ready", "cancelled") and (run.result or {}).get("content"):
            history.extend(
                [run.input["messages"][-1], {"role": "assistant", "content": run.result["content"]}]
            )
    last = runs[-1]
    return {
        "history": history,
        "question": last.input["messages"][-1]["content"],
        "run": ai_runs.public_chat(last),
        "mode": last.input.get("mode", "direct"),
        "category": last.input.get("category"),
    }


@router.post("/chat", status_code=202)
def start_chat(
    body: chat.ChatRequest,
    context: WorkspaceDep,
    session: SessionDep,
    background_tasks: BackgroundTasks,
):
    settings = ai_runs.chat_settings(body.config)
    result = commit(
        session,
        lambda: ai_runs.public_chat(
            ai_runs.enqueue_chat(session, context.workspace_id, context.user_id, body, settings)
        ),
    )
    if settings and result["status"] == "queued" and body.stream:
        background_tasks.add_task(
            ai_runs.worker_once, BackgroundSession, result["id"], chat_override=settings
        )
        return result
    if settings and result["status"] == "queued":
        ai_runs.worker_once(BackgroundSession, result["id"], chat_override=settings)
        return chat_status(result["id"], context, session)
    return result


@router.get("/chat/{run_id}")
def chat_status(run_id: UUID, context: WorkspaceDep, session: SessionDep):
    run = session.scalar(
        select(AIRun).where(
            AIRun.id == run_id,
            AIRun.workspace_id == context.workspace_id,
            AIRun.actor_id == context.user_id,
            AIRun.prompt_version == chat.PROMPT_VERSION,
        )
    )
    if run is None:
        fail("NOT_ACCESSIBLE", "对话请求不存在或不可访问", 404)
    return ai_runs.public_chat(run)


@router.post("/chat/{run_id}/cancel")
def stop_chat(run_id: UUID, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: ai_runs.cancel_chat(
        session, context.workspace_id, context.user_id, run_id
    ))


@router.get("/chat/{run_id}/events")
def chat_events(run_id: UUID, context: WorkspaceDep, session: SessionDep):
    chat_status(run_id, context, session)  # Actor + workspace authorization before headers.

    def events():
        last = None
        for _ in range(1500):
            with BackgroundSession() as fresh:
                current = chat_status(run_id, context, fresh)
            encoded = json.dumps(current, ensure_ascii=False, default=str)
            if encoded != last:
                yield "event: run\ndata: " + encoded + "\n\n"
                last = encoded
            else:
                yield ": keepalive\n\n"
            if current["status"] not in {"queued", "running"}:
                return
            time.sleep(0.2)
        yield "event: reconnect\ndata: {}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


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
    query = select(AIRun).where(
        AIRun.workspace_id == context.workspace_id,
        AIRun.prompt_version.not_in(ai_runs.OTHER_PROMPTS),
    )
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


@router.post("/business-runs", status_code=202)
def start_business(body: business_ai.AdviceRequest, context: WorkspaceDep, session: SessionDep):
    return commit(
        session, lambda: business_ai.enqueue(session, context.workspace_id, context.user_id, body)
    )


@router.get("/business-runs")
def business_history(context: WorkspaceDep, session: SessionDep):
    return [
        business_ai.public(run)
        for run in session.scalars(
            select(AIRun)
            .where(
                AIRun.workspace_id == context.workspace_id,
                AIRun.prompt_version.in_(business_ai.PROMPTS),
            )
            .order_by(AIRun.created_at.desc(), AIRun.id)
            .limit(20)
        )
    ]


@router.get("/business-runs/{run_id}")
def business_detail(run_id: UUID, context: WorkspaceDep, session: SessionDep):
    return business_ai.public(business_ai.get_run(session, context.workspace_id, run_id))


@router.get("/job-metrics")
def job_metrics(context: WorkspaceDep, session: SessionDep, hours: int = Query(24, ge=1, le=168)):
    from app.models.embedding import EmbeddingRun
    from app.models.search import SearchRun
    from app.models.v0 import Job

    since = datetime.now(UTC) - timedelta(hours=hours)
    queues = {}
    for name, model in (
        ("chat", AIRun),
        ("documents", Job),
        ("embeddings", EmbeddingRun),
        ("search", SearchRun),
        ("recruitment", RecruitmentRefresh),
    ):
        counts = session.execute(
            select(model.status, func.count())
            .where(model.workspace_id == context.workspace_id, model.created_at >= since)
            .group_by(model.status)
        )
        queues[name] = dict(counts.all())
    wait_ms = func.extract("epoch", AIRun.started_at - AIRun.created_at) * 1000
    wait, elapsed, tokens = session.execute(
        select(
            func.percentile_cont(0.95).within_group(wait_ms),
            func.percentile_cont(0.95).within_group(AIRun.elapsed_ms),
            func.coalesce(func.sum(AIRun.usage["total_tokens"].as_integer()), 0),
        ).where(AIRun.workspace_id == context.workspace_id, AIRun.created_at >= since)
    ).one()
    return {
        "hours": hours,
        "queues": queues,
        "chat_wait_p95_ms": wait,
        "chat_elapsed_p95_ms": elapsed,
        "chat_reported_tokens": tokens,
    }


@router.post("/business-runs/{run_id}/confirm-review")
def confirm_business_review(run_id: UUID, context: WorkspaceDep, session: SessionDep):
    return commit(
        session, lambda: business_ai.confirm_review(session, context.workspace_id, run_id)
    )


@router.get("/usage/history")
def usage_history(context: WorkspaceDep, session: SessionDep, days: int = Query(7, ge=7, le=90)):
    from zoneinfo import ZoneInfo

    timezone = ZoneInfo("Asia/Shanghai")
    today = datetime.now(timezone).date()
    start = today - timedelta(days=days - 1)
    since = datetime.combine(start, datetime.min.time(), timezone)
    day = func.date(func.timezone("Asia/Shanghai", AIRun.created_at))
    currency = AIRun.pricing["currency"].as_string()
    amount = cast(func.nullif(AIRun.estimated_cost, ""), Numeric)
    rows = session.execute(
        select(
            day,
            AIRun.model,
            currency,
            func.sum(func.coalesce(AIRun.input["completed_calls"].as_integer(), 1)),
            func.sum(AIRun.charged_tokens),
            func.sum(AIRun.usage["prompt_tokens"].as_integer()),
            func.sum(AIRun.usage["completion_tokens"].as_integer()),
            func.sum(amount),
            func.count().filter((AIRun.estimated_cost.is_(None)) | (currency.is_(None))),
        )
        .where(
            AIRun.workspace_id == context.workspace_id,
            AIRun.created_at >= since,
            AIRun.status.not_in(("queued", "running", "cancelled")),
        )
        .group_by(day, AIRun.model, currency)
        .order_by(day, AIRun.model)
    )
    return {
        "start": start.isoformat(),
        "end": today.isoformat(),
        "timezone": "Asia/Shanghai",
        "items": [
            {
                "day": date.isoformat(),
                "model": model,
                "currency": code,
                "calls": calls or 0,
                "tokens": tokens or 0,
                "input_tokens": inputs,
                "output_tokens": outputs,
                "estimated_cost": str(cost) if cost is not None and code else None,
                "unpriced_runs": unpriced,
            }
            for date, model, code, calls, tokens, inputs, outputs, cost, unpriced in rows
        ],
    }


@router.get("/usage")
def usage(context: WorkspaceDep, session: SessionDep):
    from pydantic import ValidationError

    from app.services.ai_breakdown import AISettings
    from app.services.model_config import resolve

    result = ai_runs.usage_today(session, context.workspace_id)
    try:
        settings = resolve(context.workspace_id, AISettings)
    except ValidationError:
        return {**result, "configured": False}
    costs = session.execute(
        select(AIRun.estimated_cost, AIRun.pricing).where(
            AIRun.workspace_id == context.workspace_id,
            AIRun.budget_day == datetime.now(UTC).date(),
            AIRun.status != "cancelled",
        )
    ).all()
    amounts = [
        estimate or pricing.get("reserved_cost")
        if pricing.get("currency") == settings.ai_price_currency
        else None
        for estimate, pricing in costs
    ]
    used = sum((Decimal(amount) for amount in amounts if amount is not None), Decimal(0))
    cost_limit = settings.ai_daily_cost_limit
    remaining = (
        max(Decimal(0), cost_limit - used)
        if (cost_limit is not None and all(amount is not None for amount in amounts))
        else None
    )
    return {
        **result,
        "configured": True,
        "call_limit": settings.ai_daily_call_limit,
        "token_limit": settings.ai_daily_token_limit,
        "cost_limit": str(settings.ai_daily_cost_limit)
        if settings.ai_daily_cost_limit is not None
        else None,
        "currency": settings.ai_price_currency,
        "estimated_cost_used": str(used),
        "estimated_cost_remaining": str(remaining) if remaining is not None else None,
        "unpriced_runs": amounts.count(None),
    }


@router.get("/runs/{run_id}")
def detail(run_id: UUID, context: WorkspaceDep, session: SessionDep):
    return ai_runs.public_run(ai_runs.breakdown_run(session, context.workspace_id, run_id))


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
        lambda: ai_runs.public_run(
            ai_runs.cancel_queued(session, context.workspace_id, run_id, context.user_id)
        ),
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
