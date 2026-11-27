import pytest

from app.services.embeddings import validate_response


def test_reorders_vectors():
    assert validate_response(
        {
            "data": [
                {"index": 1, "embedding": [0, 1]},
                {"index": 0, "embedding": [1, 0]},
            ]
        },
        2,
        2,
    ) == [[1, 0], [0, 1]]


@pytest.mark.parametrize(
    "data",
    [
        [],
        [{"index": 0, "embedding": [1]}],
        [{"index": 0, "embedding": [0, 0]}],
        [{"index": 0, "embedding": [True, 1]}],
        [{"index": 0, "embedding": [float("nan"), 1]}],
        [{"index": 2, "embedding": [1, 1]}],
    ],
)
def test_rejects_invalid_vectors(data):
    with pytest.raises(ValueError):
        validate_response({"data": data}, 1, 2)


def test_duplicate_index_rejected():
    with pytest.raises(ValueError):
        validate_response(
            {"data": [{"index": 0, "embedding": [1]}, {"index": 0, "embedding": [2]}]}, 2, 1
        )


def test_enqueue_scope_dedup_and_delete(api, monkeypatch):
    from app.errors import AppError
    from app.models.embedding import EmbeddingRun
    from app.models.v0 import Chunk, Document
    from app.services import embeddings, knowledge

    _, session, first, second = api
    monkeypatch.setattr(
        embeddings,
        "EmbeddingSettings",
        lambda: type(
            "Settings",
            (),
            {
                "snapshot": lambda self: {
                    "base_url": "https://example.test/v1",
                    "model": "test",
                    "dimensions": 2,
                    "revision": "1",
                },
                "embedding_daily_call_limit": 20,
            },
        )(),
    )
    document = Document(
        workspace_id=first.workspace_id,
        title="test",
        sha256="e" * 64,
        status="ready",
        active_version=1,
    )
    session.add(document)
    session.flush()
    session.add(
        Chunk(
            workspace_id=first.workspace_id,
            document_id=document.id,
            index_version=1,
            position=0,
            content="hello",
            locator={},
        )
    )
    session.flush()
    with pytest.raises(AppError):
        embeddings.enqueue(session, first.workspace_id, document.id, False)
    with pytest.raises(AppError):
        embeddings.enqueue(session, second.workspace_id, document.id, True)
    result = embeddings.enqueue(session, first.workspace_id, document.id, True)
    assert embeddings.enqueue(session, first.workspace_id, document.id, True)["id"] == result["id"]
    from uuid import UUID

    run = session.get(EmbeddingRun, UUID(result["id"]))
    run.vectors = [{"chunk_id": "test", "vector": [1, 0]}]
    knowledge.delete_document(session, first.workspace_id, document.id)
    assert run.status == "deleted"
    assert run.vectors == []


@pytest.mark.parametrize(
    "failure",
    [
        None,
        "missing_config",
        "http401",
        "dimension",
        "json",
        "multi_batch",
        "batch_failure",
        "batch_timeout",
    ],
)
def test_worker_persists_validated_vectors(api, monkeypatch, failure):
    from contextlib import contextmanager
    from uuid import UUID

    from pydantic import SecretStr
    from sqlalchemy import func, select

    from app.models.embedding import ChunkEmbedding, EmbeddingRun
    from app.models.v0 import Chunk, Document
    from app.services import embeddings

    _, session, first, _ = api
    config = {
        "base_url": "https://example.test/v1",
        "model": "test",
        "dimensions": 2,
        "revision": "1",
    }
    monkeypatch.setattr(
        embeddings,
        "EmbeddingSettings",
        lambda: type(
            "Settings",
            (),
            {
                "snapshot": lambda self: config,
                "embedding_daily_call_limit": 20,
                "embedding_api_key": SecretStr("test"),
            },
        )(),
    )
    document = Document(
        workspace_id=first.workspace_id,
        title="test",
        sha256="f" * 64,
        status="ready",
        active_version=1,
    )
    session.add(document)
    session.flush()
    session.add(
        Chunk(
            workspace_id=first.workspace_id,
            document_id=document.id,
            index_version=1,
            position=0,
            content="hello",
            locator={},
        )
    )
    session.flush()
    if failure in {"multi_batch", "batch_failure", "batch_timeout"}:
        for index in range(1, 71 if failure == "multi_batch" else 31):
            session.add(
                Chunk(
                    workspace_id=first.workspace_id,
                    document_id=document.id,
                    index_version=1,
                    position=index,
                    content="hello",
                    locator={},
                )
            )
        session.flush()
    run = embeddings.enqueue(session, first.workspace_id, document.id, True)

    class Factory:
        @contextmanager
        def begin(self):
            with session.begin_nested():
                yield session

    batch_sizes = []

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, url, **kwargs):
            import httpx

            batch = kwargs["json"]["input"]
            batch_sizes.append(len(batch))
            assert 1 <= len(batch) <= 10
            assert all(item == "hello" for item in batch)
            if failure == "batch_failure" and len(batch_sizes) == 2:
                return httpx.Response(400, request=httpx.Request("POST", url))
            if failure == "batch_timeout" and len(batch_sizes) == 2:
                raise httpx.ReadTimeout("test provider timeout")
            if failure == "http401":
                return httpx.Response(
                    401,
                    request=httpx.Request("POST", url),
                    json={"error": "private supplier error"},
                )
            if failure == "json":
                return httpx.Response(200, request=httpx.Request("POST", url), text="not json")
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                json={
                    "data": [
                        {"index": i, "embedding": [1] if failure == "dimension" else [1, 0]}
                        for i in range(len(batch))
                    ],
                    "usage": {"total_tokens": 1},
                },
            )

    monkeypatch.setattr(embeddings.httpx, "Client", Client)
    if failure == "missing_config":

        def missing_settings():
            raise ValueError("private configuration")

        monkeypatch.setattr(embeddings, "EmbeddingSettings", missing_settings)
    assert embeddings.worker_once(Factory())
    result = session.get(EmbeddingRun, UUID(run["id"]))
    if failure in {"batch_failure", "batch_timeout"}:
        assert result.status == ("failed" if failure == "batch_failure" else "unknown")
        assert embeddings.public(result)["vector_count"] == 10
        assert not embeddings.vector_search(session, first.workspace_id, [1.0, 0.0], config)
        resume_args = (session, first.workspace_id, document.id, result.id, True)
        if failure == "batch_timeout":
            from app.errors import AppError

            with pytest.raises(AppError) as blocked:
                embeddings.resume(*resume_args, False)
            assert blocked.value.code == "EMBEDDING_OUTCOME_UNKNOWN"
        assert embeddings.resume(*resume_args, failure == "batch_timeout")["status"] == "queued"
        assert embeddings.worker_once(Factory())
        assert result.status == "ready" and embeddings.public(result)["vector_count"] == 31
        assert batch_sizes == [10, 10, 10, 10, 1]
        return
    if failure and failure != "multi_batch":
        assert result.status == "failed"
        expected = {
            "missing_config": "worker缺少",
            "http401": "HTTP 401",
            "dimension": "维度不匹配",
            "json": "不是有效JSON",
        }
        assert expected[failure] in result.error
        assert "private" not in result.error
        assert result.vectors == []
        return
    if failure == "multi_batch":
        assert result.status == "ready"
        assert batch_sizes == [10] * 7 + [1]
        assert embeddings.public(result)["vector_count"] == 71
        assert (
            session.scalar(
                select(func.count())
                .select_from(ChunkEmbedding)
                .where(ChunkEmbedding.run_id == result.id)
            )
            == 71
        )
        assert result.usage["complete"]
        return
    assert result.status == "ready"
    assert list(
        session.scalar(select(ChunkEmbedding.embedding).where(ChunkEmbedding.run_id == result.id))
    ) == [1, 0]
    assert result.usage == {"total_tokens": 1}

    from app.services import knowledge

    assert (
        session.scalar(
            select(func.count())
            .select_from(ChunkEmbedding)
            .where(
                ChunkEmbedding.run_id == result.id,
            )
        )
        == 1
    )
    from app.services import retrieval

    hybrid = retrieval.search(session, first.workspace_id, "hello", [1.0, 0.0], config)
    assert len(hybrid["items"]) == 1
    assert hybrid["items"][0]["ranks"] == {"keyword": 1, "vector": 1}
    matches = embeddings.vector_search(session, first.workspace_id, [1.0, 0.0], config)
    assert len(matches) == 1
    assert matches[0]["distance"] == pytest.approx(0.0)
    assert matches[0]["content"] == "hello"
    from scripts.benchmark_vector_search import compare_hnsw

    comparison = compare_hnsw(session, first.workspace_id, [1.0, 0.0], config, samples=2)
    assert comparison["candidates"] == 1
    assert comparison["recall_at_k_vs_exact"] == 1
    assert comparison["hnsw_plan"]["Plan"]["Plans"][0]["Index Name"] == "praxis_ann_hnsw"
    assert (
        embeddings.vector_search(
            session, first.workspace_id, [1.0, 0.0], dict(config, model="other")
        )
        == []
    )
    assert (
        embeddings.vector_search(
            session, first.workspace_id, [1.0, 0.0, 0.0], dict(config, dimensions=3)
        )
        == []
    )
    assert embeddings.vector_search(session, document.id, [1.0, 0.0], config) == []
    knowledge.delete_document(session, first.workspace_id, document.id)
    assert embeddings.vector_search(session, first.workspace_id, [1.0, 0.0], config) == []
    assert (
        session.scalar(
            select(func.count())
            .select_from(ChunkEmbedding)
            .where(
                ChunkEmbedding.run_id == result.id,
            )
        )
        == 0
    )
