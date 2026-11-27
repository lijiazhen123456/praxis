"""数据库为生成历史、预算预留、草稿及确认状态的权威来源。"""

import hashlib
import json
import logging
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Event, Thread
from time import perf_counter
from uuid import uuid4

import httpx
from pydantic import ValidationError
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import SQLAlchemyError

from app.errors import AppError
from app.llm_observability import capture_context, job_context
from app.models.ai import AIRun
from app.schemas.ai import EditDraftRequest, GenerateRunRequest, GenerationInput
from app.services import (
    agent_workflow,
    business_ai,
    chat,
    chat_agent,
    exam_agent,
    knowledge_ai,
    knowledge_workflow,
    learning_plans,
    model_config,
    module_builder,
    recruitment,
    travel_learning,
)
from app.services import ai_breakdown as provider
from app.services.common import fail, row, scoped, space_lock
from app.telemetry import JOB_OUTCOMES, job_stage

logger = logging.getLogger(__name__)
OTHER_PROMPTS = {
    *knowledge_ai.PROMPTS,
    *business_ai.PROMPTS,
    chat.PROMPT_VERSION,
    module_builder.PROMPT_VERSION,
    learning_plans.PROMPT_VERSION,
    recruitment.PROMPT_VERSION,
    travel_learning.PROMPT_VERSION,
}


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


def breakdown_input(stored_input):
    return GenerationInput(
        **{
            key: value
            for key, value in stored_input.items()
            if key not in {"_trace_context", "model_profile_id", "token_budget_warning"}
        }
    )


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def usage_today(session, workspace_id):
    day = datetime.now(UTC).date()
    calls = func.coalesce(
        AIRun.input["completed_calls"].as_integer(),
        AIRun.input["reserved_calls"].as_integer(),
        1,
    )
    count, tokens = session.execute(
        select(
            func.coalesce(func.sum(calls), 0), func.coalesce(func.sum(AIRun.charged_tokens), 0)
        ).where(AIRun.workspace_id == workspace_id, AIRun.budget_day == day)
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
        if previous.prompt_version in OTHER_PROMPTS or previous.payload_hash != payload_hash:
            fail("AI_REQUEST_CONFLICT", "请求标识已用于其他输入", 409)
        return previous
    return reserve_run(
        session,
        workspace_id,
        actor_id,
        request.request_id,
        payload_hash,
        data.model_dump(),
        provider.PROMPT_VERSION,
        provider.SYSTEM_PROMPT,
        data,
    )


def reserve_run(
    session,
    workspace_id,
    actor_id,
    request_id,
    payload_hash,
    stored_input,
    prompt_version,
    prompt_text,
    provider_input,
    *,
    settings=None,
    model_profile_id=None,
):
    """调用方持有空间锁，复用任务拆解的次数、Token与估算费用预算。"""
    if settings is None:
        settings, profile_id = model_config.select_settings(
            workspace_id, settings_for_ai, model_profile_id
        )
        stored_input = {**stored_input, "model_profile_id": profile_id}
    # 没有供应商tokenizer时使用UTF-8字节数+协议余量作保守预留，并非供应商计费值。
    reserve = len(
        json.dumps(provider.messages_for(provider_input, prompt_text), ensure_ascii=False).encode(
            "utf-8"
        )
    )
    estimated_output_tokens = settings.ai_max_output_tokens or 3000
    reserve += 2048 + estimated_output_tokens
    calls = stored_input.get("reserved_calls", 1)
    if calls > 1:
        max_input = (
            knowledge_workflow.MAX_INPUT_BYTES
            if stored_input.get("workflow")
            else agent_workflow.MAX_INPUT_BYTES
        )
        max_input = stored_input.get("max_input_bytes", max_input)
        reserve = calls * (max_input + 2048 + estimated_output_tokens)
    usage = usage_today(session, workspace_id)
    if usage["calls"] + calls > settings.ai_daily_call_limit:
        fail("AI_CALL_BUDGET", "今日生成次数已达上限（UTC日），请明日再试", 429)
    projected_tokens = usage["tokens_charged_or_reserved"] + reserve
    if projected_tokens > settings.ai_daily_token_limit:
        stored_input = {
            **stored_input,
            "token_budget_warning": "预计超过今日 Token 预算，本次请求仍会继续。",
        }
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
        created_at=datetime.now(UTC),
        workspace_id=workspace_id,
        actor_id=actor_id,
        request_id=request_id,
        payload_hash=payload_hash,
        input={**stored_input, "_trace_context": capture_context()},
        model=settings.ai_model,
        provider_url=settings.ai_base_url,
        prompt_version=prompt_version,
        prompt_hash=hashlib.sha256(prompt_text.encode()).hexdigest(),
        prompt_text=prompt_text,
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


def chat_settings(config):
    if not config:
        return None
    try:
        default = provider.AISettings()
    except ValidationError:
        default = None
    url = (config.base_url or (default.ai_base_url if default else "")).rstrip("/")
    if url not in {"https://api.openai.com/v1", default.ai_base_url if default else None}:
        fail("AI_CHAT_URL", "页面地址须使用 OpenAI 官方接口或后端已配置的模型地址")
    if (not default or url != default.ai_base_url) and not config.api_key:
        fail("AI_CHAT_KEY", "此模型地址需要填写对应的 API 密钥")
    overrides = {
        "ai_base_url": url,
        "ai_model": config.model or (default.ai_model if default else ""),
        "ai_api_key": config.api_key or (default.ai_api_key if default else ""),
    }
    try:
        return provider.AISettings(**overrides)
    except ValidationError:
        fail("AI_CHAT_CONFIG", "模型配置不完整，请核对模型名称、地址和密钥")


def discovery_analysis(session, workspace_id, actor_id, prompt, key=None):
    content = AIRun.input["messages"][0]["content"].as_string()
    saved_key = AIRun.input["discovery_key"].as_string()
    category = AIRun.input["category"].as_string()
    matches = content == prompt
    if key:
        matches = or_(saved_key == key, and_(saved_key.is_(None), matches))
    discovery = category == "discovery"
    if prompt.startswith(
        (
            "请用自然、连贯的中文解读这条消息",
            "请用自然、连贯的中文综合解读本栏消息",
            "请按以下结构分析 GitHub 项目：",
        )
    ):
        discovery = or_(discovery, and_(category.is_(None), content == prompt))
    return session.scalar(
        select(AIRun)
        .where(
            AIRun.workspace_id == workspace_id,
            AIRun.actor_id == actor_id,
            AIRun.prompt_version == chat.PROMPT_VERSION,
            discovery,
            matches,
            AIRun.input["messages"][1].as_string().is_(None),
            AIRun.status.in_(["queued", "running", "ready"]),
        )
        .order_by(AIRun.created_at.desc())
        .limit(1)
    )


def enqueue_chat(session, workspace_id, actor_id, request, settings=None):
    if not request.allow_external:
        fail("AI_CONSENT_REQUIRED", "请先同意将本次对话发送给模型服务")
    payload = {
        "messages": [message.model_dump() for message in request.messages],
        "mode": request.mode,
        "conversation_id": str(request.conversation_id or request.request_id),
        **({"category": request.category} if request.category else {}),
        **(
            {"discovery_key": request.discovery_key}
            if request.discovery_key and request.category == "discovery"
            else {}
        ),
        **({} if request.save_history else {"save_history": False}),
    }
    payload_hash = digest(
        {
            **payload,
            **({"model_profile_id": request.model_profile_id} if request.model_profile_id else {}),
            **({"group_chat": True} if request.group_chat else {}),
            "override": [settings.ai_base_url, settings.ai_model] if settings else None,
        }
    )
    space_lock(session, workspace_id)
    previous = session.scalar(
        select(AIRun).where(
            AIRun.workspace_id == workspace_id, AIRun.request_id == request.request_id
        )
    )
    if previous:
        if (
            previous.prompt_version != chat.PROMPT_VERSION
            or previous.actor_id != actor_id
            or previous.payload_hash != payload_hash
        ):
            fail("AI_REQUEST_CONFLICT", "请求标识已用于其他输入", 409)
        return previous
    if request.category == "discovery" and request.discovery_key and len(request.messages) == 1:
        saved = discovery_analysis(
            session, workspace_id, actor_id, request.messages[0].content, request.discovery_key
        )
        if saved is not None:
            return saved
    return reserve_run(
        session,
        workspace_id,
        actor_id,
        request.request_id,
        payload_hash,
        {
            **payload,
            **({"group_chat": True} if request.group_chat else {}),
            "inline_chat": bool(settings),
            "stream": request.stream,
            **(
                {
                    "reserved_calls": chat_agent.MAX_CALLS,
                    "max_input_bytes": chat_agent.MAX_INPUT_BYTES,
                }
                if request.mode == "agent"
                else {}
            ),
        },
        chat.PROMPT_VERSION,
        chat.SYSTEM_PROMPT,
        payload,
        settings=settings,
        model_profile_id=request.model_profile_id,
    )


def public_chat(run):
    return {
        "id": run.id,
        "status": run.status,
        "model": run.model,
        "result": run.result,
        "error_message": run.error_message,
        "token_budget_warning": run.input.get("token_budget_warning"),
        **(
            {"conversation_id": run.input["conversation_id"]}
            if run.input.get("category") == "discovery"
            else {}
        ),
    }


def breakdown_run(session, workspace_id, run_id):
    run = scoped(session, AIRun, workspace_id, run_id)
    if run.prompt_version in OTHER_PROMPTS:
        fail("NOT_ACCESSIBLE", "记录不存在或不可访问", 404)
    return run


def edit_draft(session, workspace_id, run_id, data: EditDraftRequest):
    space_lock(session, workspace_id)
    run = breakdown_run(session, workspace_id, run_id)
    if run.version != data.expected_version:
        fail("AI_VERSION_CONFLICT", "草稿已被更新，请重新加载", 409)
    if run.status != "ready":
        fail("AI_DRAFT_NOT_EDITABLE", "仅生成成功且未确认的草稿可以编辑", 409)
    result = provider.BreakdownResult(summary=run.result["summary"], tasks=data.tasks)
    if not all(provider.quality_checks(result, breakdown_input(run.input)).values()):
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


def cancel_chat(session, workspace_id, actor_id, run_id):
    space_lock(session, workspace_id)
    run = session.scalar(select(AIRun).where(
        AIRun.id == run_id,
        AIRun.workspace_id == workspace_id,
        AIRun.actor_id == actor_id,
        AIRun.prompt_version == chat.PROMPT_VERSION,
    ).with_for_update())
    if run is None:
        fail("NOT_ACCESSIBLE", "对话请求不存在或不可访问", 404)
    if run.status in ("queued", "running"):
        if run.status == "queued":
            run.charged_tokens = 0
        run.status = "cancelled"
        run.lease_token = None
        run.finished_at = datetime.now(UTC)
        run.version += 1
    return public_chat(run)


def cancel_queued(session, workspace_id, run_id, actor_id=None):
    space_lock(session, workspace_id)
    run = scoped(session, AIRun, workspace_id, run_id)
    session.refresh(run, with_for_update=True)
    if (
        run.prompt_version
        in {
            chat.PROMPT_VERSION,
            learning_plans.PROMPT_VERSION,
            recruitment.PROMPT_VERSION,
            travel_learning.PROMPT_VERSION,
        }
        and run.actor_id != actor_id
    ):
        fail("NOT_ACCESSIBLE", "运行不可访问", 404)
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
    if isinstance(exc, AppError):
        return exc.code, exc.message, "failed"
    if isinstance(exc, httpx.ConnectError):
        return "AI_CONNECT_FAILED", "无法建立模型连接，请检查模型地址或网络后重新生成", "failed"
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


def renew_lease(session, run_id, token):
    return (
        session.execute(
            update(AIRun)
            .where(AIRun.id == run_id, AIRun.status == "running", AIRun.lease_token == token)
            .values(heartbeat_at=datetime.now(UTC))
        ).rowcount
        == 1
    )


@contextmanager
def heartbeat(factory, run_id, token):
    stop = Event()

    def pulse():
        while not stop.wait(30):
            try:
                with factory.begin() as session:
                    if not renew_lease(session, run_id, token):
                        return
            except SQLAlchemyError:
                logger.warning("AI lease heartbeat did not persist run_id=%s", run_id)

    thread = Thread(target=pulse, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=1)


def worker_once(factory, run_id=None, *, chat_override=None):
    now = datetime.now(UTC)
    lease_deadline = now - timedelta(minutes=5)
    inline = AIRun.input["inline_chat"].as_boolean().is_(True)
    with job_stage("chat", "claim"), factory.begin() as session:
        # 不自动重新调用超时运行，防止进程崩溃后重复付费。
        expired = session.scalars(
            select(AIRun)
            .where(
                or_(
                    and_(
                        AIRun.status == "running",
                        func.coalesce(AIRun.heartbeat_at, AIRun.started_at) < lease_deadline,
                    ),
                    and_(AIRun.status == "queued", inline, AIRun.created_at < lease_deadline),
                )
            )
            .with_for_update(skip_locked=True)
        )
        for run in expired:
            logger.warning("AI run lease expired run_id=%s started_at=%s", run.id, run.started_at)
            run.status = "unknown"
            run.error_code = "AI_WORKER_INTERRUPTED"
            run.error_message = "执行中断或长时间无结果；预算预留保留，请先核对供应商记录"
            run.lease_token = None
            run.finished_at = now
            run.version += 1
            JOB_OUTCOMES.labels("chat", "unknown").inc()
        query = select(AIRun).where(AIRun.status == "queued")
        if chat_override is None:
            query = query.where(~inline)
        else:
            query = query.where(inline, AIRun.prompt_version == chat.PROMPT_VERSION)
        if run_id is not None:
            query = query.where(AIRun.id == run_id)
        run = session.scalar(
            query.order_by(AIRun.created_at).with_for_update(skip_locked=True).limit(1)
        )
        if run is None:
            return False
        run.status, run.started_at, run.lease_token = "running", now, uuid4()
        run.heartbeat_at = now
        run.version += 1
        run_id, token = run.id, run.lease_token
        stored_input, prompt_version, workspace_id = run.input, run.prompt_version, run.workspace_id
        actor_id = run.actor_id
        model, url, prompt = run.model, run.provider_url, run.prompt_text
        max_output = run.max_output_tokens
        queue_ms = max(0, round((now - run.created_at).total_seconds() * 1000))

    with (
        job_context(stored_input.get("_trace_context", {}), run_id, prompt_version),
        heartbeat(factory, run_id, token),
    ):

        def save_checkpoint(state):
            with factory.begin() as session:
                active = session.get(AIRun, run_id, with_for_update=True)
                if active.status != "running" or active.lease_token != token:
                    raise ValueError("workflow lease expired")
                active.input = {**active.input, "checkpoint": state}

        last_delta_at = 0.0

        def check_chat_active():
            with factory.begin() as session:
                active = session.get(AIRun, run_id)
                if active.status != "running" or active.lease_token != token:
                    raise ValueError("chat lease expired")

        def save_delta(content):
            nonlocal last_delta_at
            if perf_counter() - last_delta_at < 0.1:
                return
            last_delta_at = perf_counter()
            with factory.begin() as session:
                active = session.get(AIRun, run_id, with_for_update=True)
                if active.status != "running" or active.lease_token != token:
                    raise ValueError("chat lease expired")
                active.result = {"content": content, "truncated": False}

        start = perf_counter()
        reply, result, error = None, None, None
        stage = "settings"
        diagnostics = {}
        trace = []
        loop = None
        provider_ms = None
        logger.info(
            "AI run started run_id=%s prompt_version=%s model=%s queue_ms=%d",
            run_id,
            prompt_version,
            model,
            queue_ms,
        )
        try:
            configured = (
                chat_override
                or model_config.select_settings(
                    workspace_id, settings_for_ai, stored_input.get("model_profile_id")
                )[0]
            )
            if configured.ai_base_url != url:
                diagnostics["reason"] = "provider_configuration_changed"
                raise ValueError("provider configuration changed")
            settings = configured.model_copy(
                update={"ai_model": model, "ai_base_url": url, "ai_max_output_tokens": max_output}
            )
            if prompt_version == chat.PROMPT_VERSION:
                stage = "provider_call"
                provider_start = perf_counter()
                check_chat_active()
                messages = [{"role": "system", "content": prompt}, *stored_input["messages"]]
                if stored_input.get("mode") == "agent":
                    reply = chat_agent.execute(
                        settings,
                        messages,
                        factory,
                        workspace_id,
                        actor_id,
                        trace,
                        save_delta if stored_input.get("stream") else None,
                        check_active=check_chat_active,
                    )
                elif stored_input.get("stream"):
                    reply = provider.stream_provider(settings, messages, save_delta)
                else:
                    reply = provider.call_provider(settings, None, messages=messages)
                provider_ms = round((perf_counter() - provider_start) * 1000)
                result = chat.ChatReply(
                    content=provider.answer_only(reply.content),
                    truncated=reply.finish_reason == "length",
                    steps=[step for step in trace if step.get("type") == "tool"],
                )
            elif prompt_version == module_builder.PROMPT_VERSION:
                stage = "module_builder"
                result, reply = module_builder.execute(
                    settings, stored_input, trace, save_checkpoint
                )
            elif prompt_version == exam_agent.PROMPT_VERSION:
                stage = "exam_sprint_agent"
                provider_start = perf_counter()
                outcome = exam_agent.execute(settings, prompt, stored_input, trace)
                reply = outcome.reply
                result = outcome.result
                loop = outcome.loop
                provider_ms = round((perf_counter() - provider_start) * 1000)
            elif prompt_version == travel_learning.PROMPT_VERSION:
                stage = "travel_expression"
                provider_start = perf_counter()
                reply = provider.call_provider(settings, stored_input["payload"], prompt=prompt)
                provider_ms = round((perf_counter() - provider_start) * 1000)
                result = travel_learning.Correction.model_validate_json(reply.content)
            elif prompt_version == recruitment.PROMPT_VERSION:
                stage = "recruitment_analysis"
                provider_start = perf_counter()
                reply = provider.call_provider(settings, stored_input["payload"], prompt=prompt)
                provider_ms = round((perf_counter() - provider_start) * 1000)
                result = recruitment.decode(reply.content, stored_input["payload"])
            elif prompt_version == learning_plans.PROMPT_VERSION:
                stage = "provider_call"
                provider_start = perf_counter()
                reply = provider.call_provider(settings, stored_input["payload"], prompt=prompt)
                provider_ms = round((perf_counter() - provider_start) * 1000)
                stage = "validate_learning_plan"
                try:
                    result = learning_plans.decode(reply.content, stored_input["payload"])
                except ValueError as exc:
                    if str(exc) == "learning plan exceeds time budget":
                        diagnostics["learning_budget_minutes"] = stored_input["payload"][
                            "budget_minutes"
                        ]
                    raise
            elif prompt_version in knowledge_ai.PROMPTS:
                stage = "load_source"
                # 读取时再次校验空间、有效版本和预算对应的内容摘要。
                with factory.begin() as session:
                    data = knowledge_ai.material(session, workspace_id, stored_input)
                if digest(data) != stored_input["payload_digest"]:
                    raise ValueError("source changed")
                stage = "provider_call"
                provider_start = perf_counter()
                if stored_input.get("workflow"):
                    result_state = knowledge_workflow.execute(
                        settings,
                        data,
                        stored_input["semantic_order"],
                        stored_input.get("checkpoint"),
                        save_checkpoint,
                    )
                    result = knowledge_workflow.StructuredAnswer.model_validate(
                        result_state["answer"]
                    )
                else:
                    reply = provider.call_provider(
                        settings, knowledge_ai.model_payload(data), prompt=prompt
                    )
                    stage = "validate_output"
                    result = knowledge_ai.decode(prompt_version, reply.content, data)
                provider_ms = round((perf_counter() - provider_start) * 1000)
            elif prompt_version in business_ai.PROMPTS:
                stage = "provider_call"
                provider_start = perf_counter()
                visible = None
                if stored_input["mode"] in agent_workflow.MAX_CALLS:
                    stage = "agent_workflow"
                    outcome = agent_workflow.execute(settings, prompt, stored_input, trace)
                    reply, visible = outcome.reply, outcome.visible
                    loop = agent_workflow.summary(outcome, stored_input["mode"])
                else:
                    reply = provider.call_provider(settings, stored_input["payload"], prompt=prompt)
                provider_ms = round((perf_counter() - provider_start) * 1000)
                stage = "validate_output"
                result = business_ai.decode(reply.content, stored_input, visible)
            else:
                stage = "validate_input"
                data = breakdown_input(stored_input)
                stage = "provider_call"
                provider_start = perf_counter()
                reply = provider.call_provider(settings, data, prompt=prompt)
                provider_ms = round((perf_counter() - provider_start) * 1000)
                stage = "validate_output"
                result = provider.BreakdownResult.model_validate_json(reply.content)
                stage = "check_quality"
                checks = provider.quality_checks(result, data)
                if not all(checks.values()):
                    diagnostics.update(
                        failed_checks=[name for name, passed in checks.items() if not passed],
                        task_count=len(result.tasks),
                        estimated_minutes=sum(task.estimate_minutes for task in result.tasks),
                        budget_minutes=data.weekly_hours * 60 * data.weeks,
                    )
                    raise ValueError("quality")
        except Exception as exc:
            error = classify_error(exc)
            if "learning_budget_minutes" in diagnostics:
                error = (
                    "AI_PLAN_OVER_BUDGET",
                    "模型生成的任务总时长超出本次 "
                    f"{diagnostics['learning_budget_minutes']} 分钟预算，"
                    "请缩小目标范围后重新生成，或在编辑计划后调整可用时间",
                    "failed",
                )
            if stage == "settings" and error[0] in {
                "AI_NOT_CONFIGURED",
                "MODEL_PROFILE_MISSING",
                "MODEL_CONFIG_UNREADABLE",
                "MODEL_KEY_REQUIRED",
                "AI_OUTPUT_INVALID",
            }:
                error = (
                    "AI_CONFIGURATION_CHANGED",
                    "排队使用的模型配置已变化或不可用。请检查模型设置后重新提交。",
                    "failed",
                )
            if stage == "load_source" and isinstance(exc, ValueError):
                error = (
                    "AI_SOURCE_CHANGED",
                    "排队期间引用资料已更新或删除。请重新检索后生成回答。",
                    "failed",
                )
            if reply is not None and reply.finish_reason == "length":
                error = (
                    (
                        "AI_PLAN_OUTPUT_TRUNCATED",
                        "模型输出达到长度上限，计划草稿未生成。可选快速生成，或按阶段补充题目。",
                        "failed",
                    )
                    if prompt_version == learning_plans.PROMPT_VERSION
                    else (
                        "AI_OUTPUT_TRUNCATED",
                        "模型输出被截断。请缩小请求范围，或提高模型设置里的最大输出 Token 后重试。",
                        "failed",
                    )
                )
            if prompt_version == module_builder.PROMPT_VERSION and error[0] == "AI_OUTPUT_INVALID":
                error = (
                    "MODULE_QUALITY_FAILED",
                    "构建未通过质量检查，请查看轨迹和验收条件",
                    "failed",
                )
            if prompt_version == recruitment.PROMPT_VERSION and error[0] == "AI_OUTPUT_INVALID":
                error = (
                    "AI_OUTPUT_INVALID",
                    "岗位分析结构或原文引用未通过校验，未采纳结果",
                    "failed",
                )
            if prompt_version == travel_learning.PROMPT_VERSION and error[0] == "AI_OUTPUT_INVALID":
                error = (
                    "AI_OUTPUT_INVALID",
                    "英语表达校对未通过结构检查，请重查输入和模型配置",
                    "failed",
                )
            if prompt_version in knowledge_ai.PROMPTS and error[0] == "AI_OUTPUT_INVALID":
                error = ("AI_OUTPUT_INVALID", "模型重排或引用未通过结构校验，请重新生成", "failed")
            if prompt_version == exam_agent.PROMPT_VERSION and error[0] == "AI_OUTPUT_INVALID":
                error = (
                    "AI_OUTPUT_INVALID",
                    "冲刺计划的结构、证据引用或 7 天时间预算未通过校验",
                    "failed",
                )
            if prompt_version in business_ai.PROMPTS and error[0] == "AI_OUTPUT_INVALID":
                error = ("AI_OUTPUT_INVALID", "业务建议的结构、来源或评级未通过校验", "failed")
            if "within_time_budget" in diagnostics.get("failed_checks", []):
                estimated = diagnostics["estimated_minutes"]
                budget = diagnostics["budget_minutes"]
                error = (
                    "AI_OUTPUT_INVALID",
                    f"模型生成的任务共 {estimated} 分钟，本次预算为 {budget} 分钟，"
                    f"超出 {estimated - budget} 分钟。可缩小学习目标，"
                    "或按实际可用时间调整每周小时数和周期后重新提交。",
                    "failed",
                )
            # Validation errors can contain input values and messages derived from model output.
            if isinstance(exc, ValidationError):
                diagnostics["validation_errors"] = [
                    (
                        item["type"],
                        item["loc"] if item["type"] != "extra_forbidden" else item["loc"][:-1],
                    )
                    for item in exc.errors(
                        include_input=False, include_context=False, include_url=False
                    )
                ]
            if isinstance(exc, httpx.HTTPStatusError):
                diagnostics["http_status"] = exc.response.status_code
            if isinstance(exc, (provider.ProviderResponseError, agent_workflow.WorkflowError)):
                diagnostics["reason"] = str(exc)
            if trace:
                diagnostics["workflow_steps"] = (
                    [
                        {key: step[key] for key in ("type", "name", "status") if key in step}
                        for step in trace
                    ]
                    if prompt_version == module_builder.PROMPT_VERSION
                    else trace
                )
            if reply is not None:
                diagnostics.update(
                    output_chars=len(reply.content),
                    usage=reply.usage,
                    finish_reason=reply.finish_reason,
                    max_output_tokens=max_output,
                )
            logger.warning(
                "AI run failed run_id=%s stage=%s code=%s status=%s "
                "exception=%s elapsed_ms=%d details=%s",
                run_id,
                stage,
                error[0],
                error[2],
                type(exc).__name__,
                round((perf_counter() - start) * 1000),
                diagnostics,
            )
        with job_stage("chat", "persist"), factory.begin() as session:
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
            if stored_input.get("workflow") and not error and not stored_input.get("resumed"):
                calls = result_state["calls"]
                run.input = {**run.input, "completed_calls": len(calls)}
                if calls and all(call["usage"] is not None for call in calls):
                    usage = {
                        key: sum(call["usage"][key] for call in calls)
                        for key in ("prompt_tokens", "completion_tokens", "total_tokens")
                    }
                    reply = provider.ProviderReply("", usage, calls[-1]["request_id"])
            elif stored_input.get("reserved_calls") and not stored_input.get("workflow"):
                run.input = {**stored_input, "trace": trace}
                if loop is not None:
                    run.input = {**run.input, "loop": loop}
                if reply is not None:
                    run.input = {
                        **run.input,
                        "completed_calls": sum(step["type"] == "model" for step in trace),
                    }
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
                serialized = result.model_dump(mode="json")
                if prompt_version == chat.PROMPT_VERSION and not serialized.get("steps"):
                    serialized.pop("steps", None)
                run.result = serialized
                if prompt_version not in OTHER_PROMPTS:
                    run.draft = run.result
                run.status = "ready"
            final_status, elapsed_ms, charged_tokens = (
                run.status,
                run.elapsed_ms,
                run.charged_tokens,
            )
        JOB_OUTCOMES.labels("chat", final_status).inc()
        from opentelemetry import trace as otel_trace

        span = otel_trace.get_current_span()
        span.set_attribute("praxis.run.status", final_status)
        span.set_attribute("praxis.queue_ms", queue_ms)
        span.set_attribute("praxis.elapsed_ms", elapsed_ms)
        if error:
            from opentelemetry.trace import Status, StatusCode

            span.set_attribute("error.type", error[0])
            span.set_status(Status(StatusCode.ERROR))
        logger.info(
            "AI run finished run_id=%s status=%s elapsed_ms=%d provider_ms=%s charged_tokens=%d",
            run_id,
            final_status,
            elapsed_ms,
            provider_ms,
            charged_tokens,
        )
        return True


def reconcile_usage(session, workspace_id, run_id, actor_id, data):
    """用户先核对供应商账单，再登记未知用量；不重新执行生成。"""
    space_lock(session, workspace_id)
    run = scoped(session, AIRun, workspace_id, run_id)
    if (
        run.prompt_version
        in {
            chat.PROMPT_VERSION,
            learning_plans.PROMPT_VERSION,
            recruitment.PROMPT_VERSION,
            travel_learning.PROMPT_VERSION,
        }
        and run.actor_id != actor_id
    ):
        fail("NOT_ACCESSIBLE", "对话请求不存在或不可访问", 404)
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
