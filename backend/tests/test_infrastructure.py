import asyncio
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from app.config import get_settings
from app.services import model_config, shared_cache
from app.services.ai_breakdown import AISettings
from app.services.objects import MinioObjectStore


def test_workspace_model_config_is_encrypted_and_resettable(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "object_root", tmp_path / "objects")
    monkeypatch.setattr(settings, "model_config_key", SecretStr(Fernet.generate_key().decode()))
    workspace = uuid4()
    original = AISettings(
        ai_base_url="https://example.com/v1", ai_model="baseline", ai_api_key="original"
    )
    model_config.save(
        workspace,
        {
            "ai_base_url": "https://example.com/v1",
            "ai_model": "override",
            "ai_api_key": "test-secret-value",
        },
    )
    assert b"test-secret-value" not in model_config.location(workspace).read_bytes()
    assert model_config.resolve(workspace, lambda: original).ai_model == "override"
    assert model_config.resolve(uuid4(), lambda: original).ai_model == "baseline"
    model_config.save(workspace, None)
    assert model_config.resolve(workspace, lambda: original).ai_model == "baseline"


@pytest.mark.skipif(
    not __import__("os").environ.get("INFRA_TEST"), reason="needs local MinIO/Redis"
)
def test_minio_integrity_and_shared_cache():
    store = MinioObjectStore()
    key, digest = store.put(uuid4(), b"financial technology sample")
    try:
        assert store.read(key, digest) == b"financial technology sample"
        from app.errors import AppError

        with pytest.raises(AppError):
            store.read(key, "invalid")
    finally:
        store.delete(key)

    async def cache():
        key = "test:" + uuid4().hex
        await shared_cache.write(key, {"value": 42}, 60)
        assert await shared_cache.read(key) == {"value": 42}

    asyncio.run(cache())


def test_financial_keyword_baseline_is_replayable(api):
    from sqlalchemy import select

    from app.models.v0 import Chunk
    from app.services import knowledge
    from app.services.retrieval import keyword_search

    client, session, owner, _ = api
    document = knowledge.ingest(
        session,
        owner.workspace_id,
        "金融工程基线",
        b"risk_limit risk_limit governs exposure.\nKYC controls verify customer identity.",
        "baseline.txt",
    )
    session.flush()
    job, token = knowledge.claim(session)
    knowledge.process(session, job, token)
    from uuid import UUID

    chunk = session.scalar(
        select(Chunk).where(Chunk.document_id == UUID(document["document"]["id"]))
    )
    for full_text in (False, True):
        results = keyword_search(session, owner.workspace_id, "risk_limit", full_text=full_text)
        assert results[0]["chunk_id"] == str(chunk.id)
        empty = keyword_search(session, owner.workspace_id, "zzzz_unrelated", full_text=full_text)
        assert empty == []


def test_reranker_preserves_locator_and_rejects_bad_indices(monkeypatch):
    import httpx

    from app.errors import AppError
    from app.services.reranking import rerank

    settings = get_settings()
    monkeypatch.setattr(settings, "rerank_base_url", "https://rerank.example/v1")
    monkeypatch.setattr(settings, "rerank_model", "test")
    monkeypatch.setattr(settings, "rerank_api_key", SecretStr("test-key"))
    items = [
        {"content": "first", "locator": {"page": 1}},
        {"content": "second", "locator": {"page": 2}},
    ]

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, url, **kwargs):
            return httpx.Response(
                200,
                request=httpx.Request("POST", "https://rerank.example/v1/rerank"),
                json={"results": [{"index": 1}, {"index": 0}]},
            )

    monkeypatch.setattr(httpx, "Client", Client)
    result = rerank("query", items)
    assert result == [items[1], items[0]]
    monkeypatch.setattr(
        Client,
        "post",
        lambda *a, **k: httpx.Response(
            200,
            request=httpx.Request("POST", "https://rerank.example/v1/rerank"),
            json={"results": [{"index": 0}, {"index": 0}]},
        ),
    )
    with pytest.raises(AppError):
        rerank("query", items)
