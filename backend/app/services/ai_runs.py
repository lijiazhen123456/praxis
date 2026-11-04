"""数据库为生成历史、预算预留、草稿及确认状态的权威来源。"""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from time import perf_counter
from uuid import uuid4

import httpx
from pydantic import ValidationError
from sqlalchemy import func, select

from app.models.ai import AIRun
from app.schemas.ai import EditDraftRequest, GenerateRunRequest, GenerationInput
from app.services import ai_breakdown as provider
from app.services.common import fail, row, scoped, space_lock


def settings_for_ai():
    try:
        return provider.AISettings()
    except ValidationError:
        fail("AI_NOT_CONFIGURED", "模型配置不完整，基础业务仍可使用", 503)


def public_run(run):
    data = row(run)
    for key in ("prompt_text", "lease_token", "provider_url"):
        data.pop(key, None)
    return data


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def usage_today(session, workspace_id):
    day = datetime.now(UTC).date()
    count, tokens = session.execute(
        select(func.count(AIRun.id), func.coalesce(func.sum(AIRun.charged_tokens), 0)).where(
            AIRun.workspace_id == workspace_id, AIRun.budget_day == day
        )
    ).one()
    return {"day": day.isoformat(), "calls": count, "tokens_charged_or_reserved": tokens}


def enqueue(session, workspace_id, actor_id, request: GenerateRunRequest):
    if not request.allow_external:
        fail("AI_CONSENT_REQUIRED", "请先同意将本次输入发送给模型服务")
    data = GenerationInput.model_validate(
        request.model_dump(exclude={"request_id", "allow_external"})
    )
    payload_hash = digest(data.model_dump())
    space_lock(session, workspace_id)
    previous = session.scalar(
        select(AIRun).where(
            AIRun.workspace_id == workspace_id, AIRun.request_id == request.request_id
        )
    )
    if previous:
        if previous.payload_hash != payload_hash:
            fail("AI_REQUEST_CONFLICT", "请求标识已用于其他输入", 409)
        return previous
    settings = settings_for_ai()
    # 没有供应商tokenizer时使用UTF-8字节数+协议余量作保守预留，并非供应商计费值。
    reserve = len(json.dumps(provider.messages_for(data), ensure_ascii=False).encode("utf-8"))
    reserve += 2048 + settings.ai_max_output_tokens
    usage = usage_today(session, workspace_id)
    if usage["calls"] >= settings.ai_daily_call_limit:
        fail("AI_CALL_BUDGET", "今日生成次数已达上限（UTC日），请明日再试", 429)
    if usage["tokens_charged_or_reserved"] + reserve > settings.ai_daily_token_limit:
        fail("AI_TOKEN_BUDGET", "今日Token预算不足，未调用模型", 429)
    prices = {
        "input": str(settings.ai_input_price_per_million)
        if settings.ai_input_price_per_million is not None
        else None,
        "output": str(settings.ai_output_price_per_million)
        if settings.ai_output_price_per_million is not None
        else None,
        "currency": settings.ai_price_currency,
    }
    reserved_cost = None
    if prices["input"] is not None and prices["output"] is not None:
        reserved_cost = (
            Decimal(max(Decimal(prices["input"]), Decimal(prices["output"]))) * reserve / 1000000
        )
    prices["reserved_cost"] = str(reserved_cost) if reserved_cost is not None else None
    if settings.ai_daily_cost_limit is not None:
        if reserved_cost is None:
            fail("AI_PRICE_REQUIRED", "启用费用限额前必须配置输入和输出单价", 503)
        consumed = Decimal(0)
        previous_runs = session.scalars(
            select(AIRun).where(
                AIRun.workspace_id == workspace_id, AIRun.budget_day == datetime.now(UTC).date()
            )
        )
        for previous_run in previous_runs:
            if previous_run.status == "cancelled":
                continue
            amount = previous_run.estimated_cost or previous_run.pricing.get("reserved_cost")
            if amount is None or previous_run.pricing["currency"] != settings.ai_price_currency:
                fail("AI_COST_UNKNOWN", "今日已有未定价或不同币种调用，无法执行费用限额", 429)
            consumed += Decimal(amount)
        if consumed + reserved_cost > settings.ai_daily_cost_limit:
            fail("AI_COST_BUDGET", "今日估算费用预算不足，未调用模型", 429)
    run = AIRun(
        workspace_id=workspace_id,
        actor_id=actor_id,
        request_id=request.request_id,
        payload_hash=payload_hash,
        input=data.model_dump(),
        model=settings.ai_model,
        provider_url=settings.ai_base_url,
        prompt_version=provider.PROMPT_VERSION,
        prompt_hash=provider.PROMPT_HASH,
        prompt_text=provider.SYSTEM_PROMPT,
        budget_day=datetime.now(UTC).date(),
        reserved_tokens=reserve,
        charged_tokens=reserve,
        max_output_tokens=settings.ai_max_output_tokens,
        pricing=prices,
        status="queued",
    )
    session.add(run)
    session.flush()
    return run


def edit_draft(session, workspace_id, run_id, data: EditDraftRequest):
    space_lock(session, workspace_id)
    run = scoped(session, AIRun, workspace_id, run_id)
    if run.version != data.expected_version:
        fail("AI_VERSION_CONFLICT", "草稿已被更新，请重新加载", 409)
    if run.status != "ready":
        fail("AI_DRAFT_NOT_EDITABLE", "仅生成成功且未确认的草稿可以编辑", 409)
    result = provider.BreakdownResult(summary=run.result["summary"], tasks=data.tasks)
    if not all(provider.quality_checks(result, GenerationInput(**run.input)).values()):
        fail("AI_DRAFT_RULE", "任务标题重复或总耗时超过明确的周期预算")
    if data.goal_id:
        from app.models import Goal

        goal = scoped(session, Goal, workspace_id, data.goal_id)
        if goal.deleted_at is not None or goal.status != "active":
            fail("GOAL_NOT_ACTIVE", "请选择当前空间中进行中的目标")
    run.draft = result.model_dump(mode="json")
    run.goal_id = data.goal_id
    run.version += 1
    session.flush()
    return run


def cancel_queued(session, workspace_id, run_id):
    space_lock(session, workspace_id)
    run = scoped(session, AIRun, workspace_id, run_id)
    session.refresh(run, with_for_update=True)
    if run.status == "cancelled":
        return run
    if run.status != "queued":
        fail("AI_CANNOT_CANCEL", "仅尚未领取的生成可以取消", 409)
    run.status = "cancelled"
    run.charged_tokens = 0
    run.finished_at = datetime.now(UTC)
    run.version += 1
    session.flush()
    return run


def classify_error(exc):
    if isinstance(exc, httpx.TimeoutException):
        return "AI_TIMEOUT_UNKNOWN", "模型请求超时，供应商是否计费未知；不会自动重试", "unknown"
    if isinstance(exc, httpx.RequestError):
        return "AI_NETWORK_UNKNOWN", "模型连接中断，结果未知；不会自动重试", "unknown"
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        code = {401: "AUTH", 403: "FORBIDDEN", 404: "MODEL_OR_URL", 429: "RATE_LIMIT"}.get(
            status, "UPSTREAM"
        )
        return "AI_" + code, f"模型服务返回HTTP {status}，请检查配置或额度", "failed"
    if isinstance(exc, (ValueError, ValidationError)):
        return "AI_OUTPUT_INVALID", "模型输出未通过结构、重复标题或时间预算校验", "failed"
    return "AI_INTERNAL", "生成处理失败，请检查运行配置；原始异常不会返回页面", "failed"


def worker_once(factory, run_id=None):
    now = datetime.now(UTC)
    with factory.begin() as session:
        # 不自动重新调用超时运行，防止进程崩溃后重复付费。
        expired = session.scalars(
            select(AIRun)
            .where(AIRun.status == "running", AIRun.started_at < now - timedelta(minutes=5))
            .with_for_update(skip_locked=True)
        )
        for run in expired:
            run.status = "unknown"
            run.error_code = "AI_WORKER_INTERRUPTED"
            run.error_message = "执行中断或长时间无结果；预算预留保留，请先核对供应商记录"
            run.lease_token = None
            run.finished_at = now
            run.version += 1
        query = select(AIRun).where(AIRun.status == "queued")
        if run_id is not None:
            query = query.where(AIRun.id == run_id)
        run = session.scalar(
            query.order_by(AIRun.created_at).with_for_update(skip_locked=True).limit(1)
        )
        if run is None:
            return False
        run.status, run.started_at, run.lease_token = "running", now, uuid4()
        run.version += 1
        run_id, token = run.id, run.lease_token
        data = GenerationInput(**run.input)
        model, url, prompt = run.model, run.provider_url, run.prompt_text
        max_output = run.max_output_tokens
    start = perf_counter()
    reply, result, error = None, None, None
    try:
        configured = settings_for_ai()
        if configured.ai_base_url != url:
            raise ValueError("provider configuration changed")
        settings = configured.model_copy(
            update={"ai_model": model, "ai_base_url": url, "ai_max_output_tokens": max_output}
        )
        reply = provider.call_provider(settings, data, prompt=prompt)
        result = provider.BreakdownResult.model_validate_json(reply.content)
        if not all(provider.quality_checks(result, data).values()):
            raise ValueError("quality")
    except Exception as exc:
        error = classify_error(exc)
    with factory.begin() as session:
        # 同空间结算、入队预算预留串行化；过期worker不能覆盖新状态。
        run = session.get(AIRun, run_id)
        workspace_id = run.workspace_id
        space_lock(session, workspace_id)
        session.refresh(run, with_for_update=True)
        if run.status != "running" or run.lease_token != token:
            return True
        run.elapsed_ms = round((perf_counter() - start) * 1000)
        run.finished_at = datetime.now(UTC)
        run.lease_token = None
        run.version += 1
        if reply and reply.usage:
            run.usage = {**reply.usage, "provider_request_id": reply.request_id}
            run.charged_tokens = reply.usage["total_tokens"]
            prices = run.pricing
            if prices["input"] is not None and prices["output"] is not None:
                cost = (
                    Decimal(prices["input"]) * reply.usage["prompt_tokens"]
                    + Decimal(prices["output"]) * reply.usage["completion_tokens"]
                ) / 1000000
                run.estimated_cost = str(cost)
        if error:
            run.error_code, run.error_message, run.status = error
        else:
            run.result = result.model_dump(mode="json")
            run.draft = run.result
            run.status = "ready"
    return True


def reconcile_usage(session, workspace_id, run_id, actor_id, data):
    """用户先核对供应商账单，再登记未知用量；不重新执行生成。"""
    space_lock(session, workspace_id)
    run = scoped(session, AIRun, workspace_id, run_id)
    if run.version != data.expected_version:
        fail("AI_VERSION_CONFLICT", "运行已变化，请重新加载", 409)
    if run.status not in {"failed", "unknown"} or run.usage is not None:
        fail("AI_USAGE_NOT_RECONCILABLE", "仅无用量的失败或未知运行可人工核对", 409)
    run.usage = {
        "prompt_tokens": data.prompt_tokens,
        "completion_tokens": data.completion_tokens,
        "total_tokens": data.prompt_tokens + data.completion_tokens,
        "source": "manual",
        "note": data.note,
        "actor_id": str(actor_id),
        "recorded_at": datetime.now(UTC).isoformat(),
    }
    run.charged_tokens = run.usage["total_tokens"]
    prices = run.pricing
    if prices["input"] is not None and prices["output"] is not None:
        run.estimated_cost = str(
            (
                Decimal(prices["input"]) * data.prompt_tokens
                + Decimal(prices["output"]) * data.completion_tokens
            )
            / 1000000
        )
    run.status = "failed"
    run.error_code = "AI_USAGE_RECONCILED"
    run.error_message = "已人工核对用量；原生成未恢复，可明确创建新一轮生成"
    run.version += 1
    session.flush()
    return run
