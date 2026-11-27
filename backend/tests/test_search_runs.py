from contextlib import contextmanager
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import SecretStr

from app.errors import AppError
from app.models.search import SearchRun
from app.services import search_runs


@pytest.mark.parametrize("mode", ["ready", "timeout", "bad_dimension", "http401"])
def test_query_run_lifecycle(api, monkeypatch, mode):
    _, session, first, second = api
    config = {"base_url": "https://example.test/v1", "model": "test", "dimensions": 2}
    settings = type(
        "Settings",
        (),
        {
            "snapshot": lambda self: config,
            "embedding_daily_call_limit": 20,
            "embedding_query_daily_token_limit": 50000,
            "embedding_api_key": SecretStr("test"),
        },
    )()
    monkeypatch.setattr(search_runs, "EmbeddingSettings", lambda: settings)
    request = uuid4()
    with pytest.raises(AppError):
        search_runs.enqueue(session, first.workspace_id, first.user_id, request, "hello", False)
    run = search_runs.enqueue(session, first.workspace_id, first.user_id, request, "hello", True)
    assert (
        search_runs.enqueue(session, first.workspace_id, first.user_id, request, "hello", True)[
            "id"
        ]
        == run["id"]
    )
    with pytest.raises(AppError):
        search_runs.enqueue(session, first.workspace_id, first.user_id, request, "changed", True)
    with pytest.raises(AppError):
        search_runs.detail(session, second.workspace_id, UUID(run["id"]))

    class Factory:
        @contextmanager
        def begin(self):
            with session.begin_nested():
                yield session

    calls = []

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, url, **kwargs):
            calls.append(kwargs["json"])
            assert kwargs["json"]["input"] == ["hello"]
            if mode == "timeout":
                raise httpx.ReadTimeout("private")
            return httpx.Response(
                401 if mode == "http401" else 200,
                request=httpx.Request("POST", url),
                json={
                    "data": [{"index": 0, "embedding": [1] if mode == "bad_dimension" else [1, 0]}],
                    "usage": {"total_tokens": 2},
                },
            )

    monkeypatch.setattr(search_runs.httpx, "Client", Client)
    assert search_runs.worker_once(Factory())
    record = session.get(SearchRun, UUID(run["id"]))
    assert record.status == {"ready": "ready", "timeout": "unknown"}.get(mode, "failed")
    assert len(calls) == 1
    assert not search_runs.worker_once(Factory())
    assert len(calls) == 1
    result = search_runs.detail(session, first.workspace_id, record.id)
    assert "query_vector" not in result
    if mode == "ready":
        assert record.charged_tokens == 2
        assert result["retrieval"]["items"] == []
    if mode == "timeout":
        assert record.charged_tokens > 2
    settings.embedding_daily_call_limit = 1
    with pytest.raises(AppError):
        search_runs.enqueue(session, first.workspace_id, first.user_id, uuid4(), "new", True)
