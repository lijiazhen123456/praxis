"""Explicit consent, bounded requests, no automatic paid retries."""

import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import case, func, select

from app.models.embedding import ChunkEmbedding, EmbeddingRun
from app.models.v0 import Chunk, Document
from app.services.common import fail, row, scoped, space_lock


class EmbeddingSettings(BaseSettings):
    embedding_base_url: str
    embedding_api_key: SecretStr
    embedding_model: str = Field(min_length=1, max_length=100)
    embedding_dimensions: int = Field(ge=1, le=8192)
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
    if not chunks or len(chunks) > 64 or sum(len(c.content) for c in chunks) > 60000:
        fail("EMBEDDING_SIZE", "当前支持1至64个片段且总计不超过60000字符")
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
    day_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    calls = session.scalar(
        select(func.count())
        .select_from(EmbeddingRun)
        .where(
            EmbeddingRun.workspace_id == workspace_id,
            EmbeddingRun.created_at >= day_start,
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
    value["vector_count"] = len(value.pop("vectors"))
    return value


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


def worker_once(factory):
    with factory.begin() as session:
        # Interrupted external calls are never retried automatically.
        expired = session.scalars(
            select(EmbeddingRun)
            .where(
                EmbeddingRun.status == "running",
                EmbeddingRun.updated_at < datetime.now(UTC) - timedelta(minutes=5),
            )
            .with_for_update(skip_locked=True)
        )
        for old in expired:
            old.status, old.error = "unknown", "调用中断，用量未知；请核对供应商账单"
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
            return True
        chunks = chunks_for(session, document)
        inputs = [c.content for c in chunks]
        ids = [str(c.id) for c in chunks]
        run.status = "running"
        run_id, config = run.id, run.config
    status, error, vectors, usage = "failed", "Embedding配置无效", [], None
    try:
        settings = EmbeddingSettings()
    except ValueError:
        settings = None
    try:
        if settings is None:
            raise ValueError("worker缺少有效Embedding配置，请检查密钥是否传入容器")
        try:
            current_config = settings.snapshot()
        except ValueError:
            raise ValueError("worker的Embedding基础地址配置无效") from None
        if current_config != config:
            raise ValueError("worker配置与提交时不一致，请统一API与worker配置后重新提交")
        batch_usage = []
        values = []
        # Ten rows is compatible with both Qwen flash (20) and v3/v4 (10).
        with httpx.Client(timeout=60, follow_redirects=False) as client:
            for offset in range(0, len(inputs), 10):
                # Refresh the lease heartbeat between paid calls and stop if
                # another transaction has deleted/expired the run.
                with factory.begin() as session:
                    active = session.scalar(
                        select(EmbeddingRun)
                        .where(
                            EmbeddingRun.id == run_id,
                        )
                        .with_for_update()
                    )
                    if active.status != "running":
                        return True
                    active.updated_at = datetime.now(UTC)
                batch = inputs[offset : offset + 10]
                response = client.post(
                    config["base_url"] + "/embeddings",
                    headers={
                        "Authorization": "Bearer " + settings.embedding_api_key.get_secret_value()
                    },
                    json={"model": config["model"], "input": batch, "encoding_format": "float"},
                )
                response.raise_for_status()
                payload = response.json()
                current_usage = payload.get("usage") if isinstance(payload, dict) else None
                batch_usage.append(current_usage if isinstance(current_usage, dict) else None)
                usage = (
                    batch_usage[0]
                    if len(batch_usage) == 1
                    else {
                        "batches": list(batch_usage),
                        "complete": all(item is not None for item in batch_usage),
                    }
                )
                values.extend(validate_response(payload, len(batch), config["dimensions"]))
        vectors = [{"chunk_id": key, "vector": vector} for key, vector in zip(ids, values)]
        status, error = "ready", None
    except httpx.TransportError:
        status, error = "unknown", "网络中断或超时，用量未知；请核对供应商账单"
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        hints = {
            400: "请求参数无效，请检查模型、输入长度和批次限制",
            401: "密钥无效或未授权",
            403: "账号无权访问该模型",
            404: "模型或接口路径不存在",
            429: "供应商限流或额度不足",
        }
        error = f"供应商HTTP {code}：{hints.get(code, '供应商服务异常')}"
    except ValueError as exc:
        # Only our own fixed validation messages are exposed, never provider
        # response bodies, URLs, input text or credentials.
        if isinstance(exc, json.JSONDecodeError):
            error = "供应商响应不是有效JSON，请检查兼容接口地址"
        else:
            error = str(exc)[:200]
    with factory.begin() as session:
        run = session.scalar(
            select(EmbeddingRun).where(EmbeddingRun.id == run_id).with_for_update()
        )
        if run.status != "running":
            return True
        document = session.scalar(
            select(Document)
            .where(
                Document.id == run.document_id,
                Document.workspace_id == run.workspace_id,
            )
            .with_for_update()
        )
        if document.deleted_at or document.active_version != run.document_version:
            status, error, vectors = "failed", "资料已删除或版本变化，结果已丢弃", []
        if status == "ready":
            from uuid import UUID

            for item in vectors:
                session.add(
                    ChunkEmbedding(
                        workspace_id=run.workspace_id,
                        document_id=run.document_id,
                        chunk_id=UUID(item["chunk_id"]),
                        run_id=run.id,
                        embedding=item["vector"],
                    )
                )
        run.status, run.error, run.vectors, run.usage = status, error, vectors, usage
    return True


def vector_search(session, workspace_id, vector, config, limit=20):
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
    records = session.execute(
        select(Chunk, Document, distance.label("distance"))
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
        .order_by(distance.asc().nulls_last(), Chunk.id)
        .limit(limit)
    ).all()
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
