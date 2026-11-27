"""Explicit consent, bounded requests, no automatic paid retries."""

import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import case, delete, func, select

from app.models.embedding import ChunkEmbedding, EmbeddingRun
from app.models.v0 import Chunk, Document
from app.services.common import fail, row, scoped, space_lock
from app.telemetry import JOB_OUTCOMES, job_stage

MAX_CHUNKS = 256
MAX_CHARS = 1_024_000
BATCH_SIZE = 10
MAX_RESUMES = 3


class EmbeddingSettings(BaseSettings):
    embedding_base_url: str
    embedding_api_key: SecretStr
    embedding_model: str = Field(min_length=1, max_length=100)
    embedding_dimensions: int = Field(ge=1, le=8192)
    embedding_query_daily_token_limit: int = Field(default=50000, ge=0)
    embedding_daily_call_limit: int = Field(default=20, ge=0, le=1000)
    embedding_revision: str = Field(default="1", min_length=1, max_length=40)
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        extra="ignore",
        env_ignore_empty=True,
    )

    @field_validator("embedding_api_key")
    @classmethod
    def valid_key(cls, value):
        if not value.get_secret_value().strip():
            raise ValueError("Embedding密钥不能为空")
        return value

    def snapshot(self):
        from app.services.ai_breakdown import AISettings

        return {
            "base_url": AISettings.valid_url(self.embedding_base_url),
            "model": self.embedding_model,
            "dimensions": self.embedding_dimensions,
            # "revision": self.embedding_revision,
        }


def chunks_for(session, document):
    return list(
        session.scalars(
            select(Chunk)
            .where(
                Chunk.workspace_id == document.workspace_id,
                Chunk.document_id == document.id,
                Chunk.index_version == document.active_version,
            )
            .order_by(Chunk.position)
            .limit(MAX_CHUNKS + 1)
        )
    )


def enqueue(session, workspace_id, document_id, consent):
    if not consent:
        fail("CONSENT_REQUIRED", "请确认将资料正文发送到Embedding供应商")
    try:
        settings = EmbeddingSettings()
        config = settings.snapshot()
    except ValueError:
        fail("EMBEDDING_CONFIG", "请先配置有效的Embedding供应商、模型和维度", 503)
    space_lock(session, workspace_id)
    document = scoped(session, Document, workspace_id, document_id)
    if document.deleted_at or document.status != "ready":
        fail("DOCUMENT_NOT_READY", "资料尚不可向量化")
    chunks = chunks_for(session, document)
    if not chunks or len(chunks) > MAX_CHUNKS or sum(len(c.content) for c in chunks) > MAX_CHARS:
        fail("EMBEDDING_SIZE", f"支持 1 至 {MAX_CHUNKS} 个片段，总计最多 {MAX_CHARS:,} 字符")
    existing = session.scalar(
        select(EmbeddingRun).where(
            EmbeddingRun.workspace_id == workspace_id,
            EmbeddingRun.document_id == document_id,
            EmbeddingRun.document_version == document.active_version,
            EmbeddingRun.config == config,
            EmbeddingRun.status.in_(["queued", "running", "ready"]),
        )
    )
    if existing:
        return public(existing)
    resumable = session.scalar(
        select(EmbeddingRun)
        .where(
            EmbeddingRun.workspace_id == workspace_id,
            EmbeddingRun.document_id == document_id,
            EmbeddingRun.document_version == document.active_version,
            EmbeddingRun.config == config,
            EmbeddingRun.status.in_(("failed", "unknown")),
            EmbeddingRun.checkpoint.is_not(None),
        )
        .order_by(EmbeddingRun.created_at.desc(), EmbeddingRun.id)
        .limit(1)
    )
    if resumable and public(resumable)["can_resume"]:
        return public(resumable)
    day_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    calls = session.scalar(
        select(func.count())
        .select_from(EmbeddingRun)
        .where(
            EmbeddingRun.workspace_id == workspace_id,
            EmbeddingRun.created_at >= day_start,
        )
    )
    from app.models.search import SearchRun

    calls += session.scalar(
        select(func.count())
        .select_from(SearchRun)
        .where(
            SearchRun.workspace_id == workspace_id,
            SearchRun.created_at >= day_start,
        )
    )
    if calls >= settings.embedding_daily_call_limit:
        fail("EMBEDDING_BUDGET", "今日Embedding作业次数已达上限", 429)
    run = EmbeddingRun(
        workspace_id=workspace_id,
        document_id=document_id,
        document_version=document.active_version,
        config=config,
    )
    session.add(run)
    session.flush()
    return public(run)


def public(run):
    value = row(run)
    legacy_count = len(value.pop("vectors"))
    checkpoint = value.pop("checkpoint") or {}
    value.update(
        vector_count=checkpoint.get("offset", legacy_count)
        if run.status not in {"deleted", "superseded"}
        else 0,
        total_chunks=checkpoint.get("total"),
        ambiguous_batch=checkpoint.get("inflight") is not None,
        can_resume=(
            run.status in {"failed", "unknown"}
            and bool(checkpoint)
            and checkpoint.get("resumes", 0) < MAX_RESUMES
        ),
    )
    return value


def resume(session, workspace_id, document_id, run_id, consent, acknowledge_unknown):
    if not consent:
        fail("CONSENT_REQUIRED", "请确认继续外发未完成片段")
    space_lock(session, workspace_id)
    run = scoped(session, EmbeddingRun, workspace_id, run_id)
    session.refresh(run, with_for_update=True)
    if run.document_id != document_id:
        fail("NOT_ACCESSIBLE", "记录不存在或不可访问", 404)
    if run.status in {"queued", "running", "ready"}:
        return public(run)
    if not public(run)["can_resume"]:
        fail("EMBEDDING_NOT_RESUMABLE", "此作业无法续跑，请重新发起向量化", 409)
    checkpoint = run.checkpoint
    if checkpoint.get("inflight") is not None and not acknowledge_unknown:
        fail("EMBEDDING_OUTCOME_UNKNOWN", "上一批可能已计费。核对供应商账单后再确认重发该批。", 409)
    document = scoped(session, Document, workspace_id, document_id)
    if document.deleted_at or document.active_version != run.document_version:
        fail("SOURCE_CHANGED", "资料版本已变化，请重新向量化", 409)
    replacement = session.scalar(
        select(EmbeddingRun.id)
        .where(
            EmbeddingRun.workspace_id == workspace_id,
            EmbeddingRun.document_id == document_id,
            EmbeddingRun.document_version == run.document_version,
            EmbeddingRun.config == run.config,
            EmbeddingRun.status.in_(("queued", "running", "ready")),
            EmbeddingRun.id != run_id,
        )
        .limit(1)
    )
    if replacement:
        fail("EMBEDDING_REPLACED", "该资料已有同配置的新作业，请查看最新状态", 409)
    run.checkpoint = {**checkpoint, "inflight": None, "resumes": checkpoint.get("resumes", 0) + 1}
    run.status, run.error = "queued", None
    run.version += 1
    session.flush()
    return public(run)


def validate_response(payload, count, dimensions):
    if not isinstance(payload, dict):
        raise ValueError("响应不是JSON对象")
    data = payload.get("data")
    if not isinstance(data, list) or len(data) != count:
        raise ValueError(f"返回片段数量不匹配，期望{count}个")
    indexed = {}
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("返回片段格式无效")
        index = item.get("index")
        vector = item.get("embedding")
        if type(index) is not int or index in indexed or not 0 <= index < count:
            raise ValueError("返回片段index重复或越界")
        if not isinstance(vector, list) or len(vector) != dimensions:
            actual = len(vector) if isinstance(vector, list) else "非数组"
            raise ValueError(f"向量维度不匹配：配置{dimensions}，返回{actual}")
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in vector):
            raise ValueError("向量包含非法数值")
        if not any(v != 0 for v in vector):
            raise ValueError("供应商返回全零向量")
        indexed[index] = vector
    return [indexed[i] for i in range(count)]


def _retire_old_runs(session, run):
    eligible = select(EmbeddingRun.id).where(
        EmbeddingRun.workspace_id == run.workspace_id,
        EmbeddingRun.document_id == run.document_id,
        EmbeddingRun.status == "ready",
        EmbeddingRun.id != run.id,
    )
    # Keep this complete generation and one predecessor for model rollback.
    retired = list(
        session.scalars(
            eligible.order_by(
                EmbeddingRun.document_version.desc(),
                EmbeddingRun.created_at.desc(),
                EmbeddingRun.id.desc(),
            ).offset(1)
        )
    )
    if not retired:
        return
    session.execute(delete(ChunkEmbedding).where(ChunkEmbedding.run_id.in_(retired)))
    for old in session.scalars(
        select(EmbeddingRun).where(EmbeddingRun.id.in_(retired)).with_for_update()
    ):
        old.status, old.vectors = "superseded", []
        old.version += 1


def _batch_run(session, run_id, version):
    active = session.get(EmbeddingRun, run_id, with_for_update=True)
    return (
        active
        if active is not None and active.status == "running" and active.version == version
        else None
    )


def worker_once(factory):
    with job_stage("embeddings", "claim"), factory.begin() as session:
        expired = session.scalars(
            select(EmbeddingRun)
            .where(
                EmbeddingRun.status == "running",
                EmbeddingRun.updated_at < datetime.now(UTC) - timedelta(minutes=5),
            )
            .with_for_update(skip_locked=True)
        )
        for old in expired:
            old.version += 1
            if old.checkpoint is not None and old.checkpoint.get("inflight") is None:
                old.status, old.error = "queued", None
            else:
                old.status, old.error = "unknown", "调用中断，用量未知；请核对供应商账单"
                JOB_OUTCOMES.labels("embeddings", "unknown").inc()
        session.flush()
        run = session.scalar(
            select(EmbeddingRun)
            .where(EmbeddingRun.status == "queued")
            .order_by(EmbeddingRun.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if run is None:
            return False
        document = scoped(session, Document, run.workspace_id, run.document_id)
        if document.deleted_at or document.active_version != run.document_version:
            run.status, run.error = "failed", "资料已删除或版本变化"
            JOB_OUTCOMES.labels("embeddings", "failed").inc()
            return True
        chunks = [(chunk.id, chunk.content) for chunk in chunks_for(session, document)]
        checkpoint = run.checkpoint or {
            "offset": 0,
            "total": len(chunks),
            "inflight": None,
            "resumes": 0,
        }
        run.status, run.checkpoint = "running", checkpoint
        run.version += 1
        run_id, version, config = run.id, run.version, run.config
        workspace_id, document_id = run.workspace_id, run.document_id
        stored_usage = run.usage
    status, error = "failed", "Embedding 配置无效"
    refused = False
    offset = checkpoint["offset"]
    batch_usage = (
        stored_usage.get("batches", [stored_usage])
        if stored_usage
        else [None] * ((offset + 9) // 10)
    )
    try:
        try:
            settings = EmbeddingSettings()
        except ValueError:
            raise ValueError("worker缺少有效Embedding配置，请检查密钥是否传入容器") from None
        if settings.snapshot() != config:
            raise ValueError("worker配置与提交时不一致，请统一API与worker配置后继续")
        if checkpoint["total"] != len(chunks) or not chunks:
            raise ValueError("资料片段已变化，请重新向量化")
        with httpx.Client(timeout=60, follow_redirects=False) as client:
            for offset in range(offset, len(chunks), BATCH_SIZE):
                batch = chunks[offset : offset + BATCH_SIZE]
                with factory.begin() as session:
                    active = _batch_run(session, run_id, version)
                    if active is None:
                        return True
                    document = scoped(session, Document, workspace_id, document_id)
                    if document.deleted_at or document.active_version != active.document_version:
                        raise ValueError("资料已删除或版本变化")
                    active.checkpoint = {**active.checkpoint, "inflight": offset}
                with job_stage("embeddings", "provider"):
                    response = client.post(
                        config["base_url"] + "/embeddings",
                        headers={
                            "Authorization": "Bearer "
                            + settings.embedding_api_key.get_secret_value()
                        },
                        json={
                            "model": config["model"],
                            "input": [content for _, content in batch],
                            "encoding_format": "float",
                        },
                    )
                    response.raise_for_status()
                    payload = response.json()
                with job_stage("embeddings", "validate"):
                    vectors = validate_response(payload, len(batch), config["dimensions"])
                usage = payload.get("usage")
                batch_usage.append(usage if isinstance(usage, dict) else None)
                with job_stage("embeddings", "persist_batch"), factory.begin() as session:
                    active = _batch_run(session, run_id, version)
                    if active is None:
                        return True
                    session.add_all(
                        ChunkEmbedding(
                            workspace_id=workspace_id,
                            document_id=document_id,
                            run_id=run_id,
                            chunk_id=chunk_id,
                            embedding=vector,
                        )
                        for (chunk_id, _), vector in zip(batch, vectors, strict=True)
                    )
                    active.usage = (
                        batch_usage[0]
                        if len(batch_usage) == 1
                        else {
                            "batches": list(batch_usage),
                            "complete": all(item is not None for item in batch_usage),
                        }
                    )
                    active.checkpoint = {
                        **active.checkpoint,
                        "offset": offset + len(batch),
                        "inflight": None,
                    }
        status, error = "ready", None
    except httpx.TransportError:
        status, error = "unknown", "网络中断或超时，用量未知；请核对供应商账单"
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        refused = 400 <= code < 500 and code != 408
        hints = {
            400: "请求参数无效，请检查模型、输入长度和批次限制",
            401: "密钥无效或未授权",
            403: "账号无权访问该模型",
            404: "模型或接口路径不存在",
            429: "供应商限流或额度不足",
        }
        error = f"供应商HTTP {code}：{hints.get(code, '供应商服务异常')}"
    except ValueError as exc:
        error = (
            "供应商响应不是有效JSON，请检查兼容接口地址"
            if isinstance(exc, json.JSONDecodeError)
            else str(exc)[:200]
        )
    with job_stage("embeddings", "activate"), factory.begin() as session:
        run = _batch_run(session, run_id, version)
        if run is None:
            return True
        document = session.get(Document, document_id, with_for_update=True)
        if (
            document is None
            or document.deleted_at
            or document.active_version != run.document_version
        ):
            status, error = "failed", "资料已删除或版本变化，结果已丢弃"
            session.execute(delete(ChunkEmbedding).where(ChunkEmbedding.run_id == run_id))
            run.checkpoint = None
        elif status == "ready":
            _retire_old_runs(session, run)
        elif refused:
            run.checkpoint = {**run.checkpoint, "inflight": None}
        run.status, run.error = status, error
        run.version += 1
    JOB_OUTCOMES.labels("embeddings", status).inc()
    return True


def eligible_vectors(workspace_id, config, *fields):
    return (
        select(*fields)
        .select_from(ChunkEmbedding)
        .join(
            EmbeddingRun,
            (EmbeddingRun.id == ChunkEmbedding.run_id)
            & (EmbeddingRun.workspace_id == ChunkEmbedding.workspace_id)
            & (EmbeddingRun.document_id == ChunkEmbedding.document_id),
        )
        .join(
            Chunk,
            (Chunk.id == ChunkEmbedding.chunk_id)
            & (Chunk.workspace_id == ChunkEmbedding.workspace_id)
            & (Chunk.document_id == ChunkEmbedding.document_id),
        )
        .join(
            Document,
            (Document.id == Chunk.document_id) & (Document.workspace_id == Chunk.workspace_id),
        )
        .where(
            ChunkEmbedding.workspace_id == workspace_id,
            EmbeddingRun.status == "ready",
            EmbeddingRun.config == config,
            Document.deleted_at.is_(None),
            Chunk.index_version == Document.active_version,
            EmbeddingRun.document_version == Document.active_version,
        )
    )


def vector_statement(workspace_id, vector, config, limit):
    # CASE prevents dimension mismatch even if the planner evaluates distance
    # before the other predicates. Configuration equality also isolates models.
    validate_response({"data": [{"index": 0, "embedding": vector}]}, 1, config["dimensions"])
    distance = case(
        (
            func.vector_dims(ChunkEmbedding.embedding) == len(vector),
            ChunkEmbedding.embedding.cosine_distance(vector),
        ),
        else_=None,
    )
    return (
        eligible_vectors(workspace_id, config, Chunk, Document, distance.label("distance"))
        .order_by(distance.asc().nulls_last(), Chunk.id)
        .limit(limit)
    )


def vector_search(session, workspace_id, vector, config, limit=20):
    records = session.execute(vector_statement(workspace_id, vector, config, limit)).all()
    return [
        {
            "chunk_id": str(c.id),
            "document_id": str(d.id),
            "title": d.title,
            "document_version": c.index_version,
            "locator": c.locator,
            "content": c.content,
            "distance": float(dist),
        }
        for c, d, dist in records
        if dist is not None
    ]
