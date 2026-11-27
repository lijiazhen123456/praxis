"""Query embedding queue: consent, idempotency, budget, no paid retries."""

import re
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import func, select

from app.models.embedding import EmbeddingRun
from app.models.search import SearchRun
from app.services import retrieval
from app.services.common import fail, row, scoped, space_lock
from app.services.embeddings import EmbeddingSettings, validate_response
from app.telemetry import JOB_OUTCOMES, job_stage


def retrieval_query(query, previous_answer_id):
    if previous_answer_id is None:
        return query
    context, separator, question = query.rpartition("\n追问：")
    if not separator:
        return query
    prior = context.split("\n上轮回答摘要：", 1)[0].removeprefix("上轮问题：").strip()
    dependent = re.search(
        r"^(?:那[么麽]?|所以)?(?:它们?|上述|这个|这种|这些|该(?:方案|方式|技术|机制))"
        r"|\b(?:it|they|this approach|that method|those results)\b",
        question.strip(),
        re.IGNORECASE,
    )
    return f"{prior}\n{question}" if dependent and prior else question


def enqueue(session, workspace_id, actor_id, request_id, query, consent, previous_answer_id=None):
    if not consent:
        fail("CONSENT_REQUIRED", "请同意将查询文字发送至Embedding供应商")
    query = query.strip()
    if not query:
        fail("QUERY_EMPTY", "请输入查询内容")
    # 与资料向量化共用空间锁，使去重、预算检查和入队串行执行。
    space_lock(session, workspace_id)
    previous = session.scalar(
        select(SearchRun).where(
            SearchRun.workspace_id == workspace_id, SearchRun.request_id == request_id
        )
    )
    if previous:
        if previous.actor_id != actor_id:
            fail("NOT_ACCESSIBLE", "记录不存在或不可访问", 404)
        if previous.query != query or previous.previous_answer_id != previous_answer_id:
            fail("REQUEST_CONFLICT", "请求标识已用于其他查询", 409)
        return public(previous)
    try:
        settings = EmbeddingSettings()
        config = settings.snapshot()
    except ValueError:
        fail("EMBEDDING_CONFIG", "Embedding配置未就绪", 503)
    start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    calls = session.scalar(
        select(func.count())
        .select_from(EmbeddingRun)
        .where(EmbeddingRun.workspace_id == workspace_id, EmbeddingRun.created_at >= start)
    )
    calls += session.scalar(
        select(func.count())
        .select_from(SearchRun)
        .where(SearchRun.workspace_id == workspace_id, SearchRun.created_at >= start)
    )
    if calls >= settings.embedding_daily_call_limit:
        fail("EMBEDDING_BUDGET", "今日Embedding作业次数已达上限（含资料与查询）", 429)
    # 入队时保守预留。供应商返回实际 Token 数后再结算。
    effective_query = retrieval_query(query, previous_answer_id)
    reserve = len(effective_query.encode("utf-8")) + 256
    used = session.scalar(
        select(func.coalesce(func.sum(SearchRun.charged_tokens), 0)).where(
            SearchRun.workspace_id == workspace_id, SearchRun.created_at >= start
        )
    )
    if used + reserve > settings.embedding_query_daily_token_limit:
        fail("QUERY_TOKEN_BUDGET", "今日查询向量Token预算不足", 429)
    run = SearchRun(
        workspace_id=workspace_id,
        actor_id=actor_id,
        request_id=request_id,
        previous_answer_id=previous_answer_id,
        query=query,
        retrieval_text=effective_query if previous_answer_id else None,
        config=config,
        charged_tokens=reserve,
    )
    session.add(run)
    session.flush()
    return public(run)


def public(run):
    value = row(run)
    value.pop("query_vector")
    return value


def detail(session, workspace_id, run_id, *, threshold=retrieval.DEFAULT_SIMILARITY):
    run = scoped(session, SearchRun, workspace_id, run_id)
    value = public(run)
    effective_query = run.retrieval_text or run.query
    # Re-query current data, so deleted documents never survive via history.
    value["retrieval"] = (
        retrieval.search(
            session,
            workspace_id,
            effective_query,
            run.query_vector,
            run.config,
            threshold=threshold,
        )
        if run.status == "ready"
        else None
    )
    return value


def worker_once(factory):
    with job_stage("search", "claim"), factory.begin() as session:
        for expired in session.scalars(
            select(SearchRun)
            .where(
                SearchRun.status == "running",
                SearchRun.updated_at < datetime.now(UTC) - timedelta(minutes=5),
            )
            .with_for_update(skip_locked=True)
        ):
            expired.status, expired.error = "unknown", "调用中断，用量未知；不自动重试"
            JOB_OUTCOMES.labels("search", "unknown").inc()
        run = session.scalar(
            select(SearchRun)
            .where(SearchRun.status == "queued")
            .order_by(SearchRun.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if run is None:
            return False
        run.status = "running"
        run_id, config = run.id, run.config
        query = run.retrieval_text or run.query
    # 领取事务已提交，外部模型调用期间不持有数据库行锁。
    status, error, vector, usage = "failed", "查询向量配置或响应无效", None, None
    try:
        settings = EmbeddingSettings()
        if settings.snapshot() != config:
            raise ValueError("configuration changed")
        with (
            job_stage("search", "provider"),
            httpx.Client(timeout=60, follow_redirects=False) as client,
        ):
            response = client.post(
                config["base_url"] + "/embeddings",
                headers={
                    "Authorization": "Bearer " + settings.embedding_api_key.get_secret_value()
                },
                json={"model": config["model"], "input": [query], "encoding_format": "float"},
            )
            response.raise_for_status()
            payload = response.json()
        if isinstance(payload, dict) and isinstance(payload.get("usage"), dict):
            usage = payload["usage"]
        with job_stage("search", "validate"):
            vector = validate_response(payload, 1, config["dimensions"])[0]
        status, error = "ready", None
    except httpx.TransportError:
        status, error = "unknown", "网络中断或超时，用量未知；请核对供应商账单"
    except httpx.HTTPStatusError as exc:
        error = f"供应商HTTP {exc.response.status_code}，请检查模型、权限或限额"
    except ValueError:
        pass
    with job_stage("search", "persist"), factory.begin() as session:
        run = session.scalar(select(SearchRun).where(SearchRun.id == run_id).with_for_update())
        # 作业可能已被标记为超时未知，迟到的结果不得覆盖该状态。
        if run.status != "running":
            return True
        run.status, run.error, run.query_vector, run.usage = status, error, vector, usage
        tokens = usage.get("total_tokens") if usage else None
        if type(tokens) is int and tokens >= 0:
            run.charged_tokens = tokens
    JOB_OUTCOMES.labels("search", status).inc()
    return True
