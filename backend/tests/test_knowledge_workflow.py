import json
from contextlib import contextmanager
from copy import deepcopy
from uuid import UUID, uuid4

import httpx
import pytest

from app.models.search import SearchRun
from app.models.v0 import Chunk, Document
from app.services import ai_runs, knowledge_ai
from app.services import knowledge_workflow as workflow
from app.services.ai_breakdown import AISettings, ProviderReply


def execute(monkeypatch, replies, *, checkpoint=None, saved=None):
    document = str(uuid4())
    payload = {
        "query": "如何处理后台任务？",
        "sources": [
            {"number": 1, "document_id": document, "title": "笔记", "content": "用队列。"},
            {"number": 2, "document_id": document, "title": "笔记", "content": "用租约。"},
        ],
    }
    replies = iter(replies)

    def provider(settings, data, **kwargs):
        assert kwargs["messages"]
        value = next(replies)
        if isinstance(value, Exception):
            raise value
        return value

    monkeypatch.setattr(workflow.provider, "call_provider", provider)
    return workflow.execute(
        None,
        payload,
        [1, 2],
        checkpoint,
        (lambda state: saved.append(deepcopy(state))) if saved is not None else (lambda _: None),
    )


def tool(arguments):
    return ProviderReply(
        "",
        None,
        None,
        tool_calls=[
            {
                "type": "function",
                "function": {
                    "name": "semantic_search",
                    "arguments": json.dumps(arguments),
                },
            }
        ],
    )


def reply(value):
    return ProviderReply(value, None, None)


VALID = '{"claims":[{"text":"用队列。","source":1,"quote":"用队列。"}]}'
RANK = '{"order":[1,2]}'


def test_twenty_generation_attempts(monkeypatch):
    states = [execute(monkeypatch, [tool({}), reply(RANK), reply(VALID)]) for _ in range(16)]
    states.append(
        execute(
            monkeypatch,
            [
                tool({}),
                reply(RANK),
                reply("invalid"),
                reply(RANK),
                reply(VALID),
            ],
        )
    )
    states.append(
        execute(
            monkeypatch,
            [
                tool({}),
                reply(RANK),
                reply("invalid"),
                reply(RANK),
                reply("invalid"),
            ],
        )
    )
    assert sum(state["parse_attempts"] for state in states) == 20
    assert sum(state["parse_successes"] for state in states) == 17
    assert states[-1]["answer"] == workflow.StructuredAnswer().model_dump()
    assert states[0]["answer"]["citation_numbers"] == [1]
    assert states[0]["answer"]["confidence"] == 0


def test_tool_correction_and_resume_then_supplement(monkeypatch):
    saved = []
    with pytest.raises(httpx.ReadTimeout):
        execute(
            monkeypatch,
            [
                tool({"limit": 99}),
                tool({"limit": 1}),
                reply('{"order":[1]}'),
                httpx.ReadTimeout("interrupted"),
            ],
            saved=saved,
        )
    assert saved[-1]["next_node"] == "generate"
    final = execute(
        monkeypatch,
        [
            reply(VALID.replace("用队列。", "用租约。").replace('"source":1', '"source":2')),
            reply(RANK),
            reply(VALID.replace("用队列。", "用租约。").replace('"source":1', '"source":2')),
        ],
        checkpoint=saved[-1],
    )
    assert [step["node"] for step in final["trace"]] == [
        "intent",
        "correct_tool",
        "retrieve",
        "evidence_gate",
        "rerank",
        "generate",
        "compliance",
        "supplement",
        "evidence_gate",
        "rerank",
        "generate",
        "compliance",
        "answer",
    ]
    assert final["trace"][0]["status"] == "invalid_tool"
    assert (
        next(step for step in final["trace"] if step["node"] == "compliance")["status"] == "failed"
    )
    assert final["trace"][-2]["status"] == "passed"
    assert final["answer"]["citation_numbers"] == [2]


def test_worker_persists_checkpoint_and_requeues(api, monkeypatch):
    _, session, actor, _ = api
    document = Document(
        workspace_id=actor.workspace_id,
        title="笔记",
        sha256="a" * 64,
        status="ready",
        active_version=1,
    )
    search = SearchRun(
        workspace_id=actor.workspace_id,
        actor_id=actor.user_id,
        request_id=uuid4(),
        query="用队列",
        status="ready",
        query_vector=[1.0],
        config={},
        charged_tokens=0,
    )
    session.add_all([document, search])
    session.flush()
    chunk = Chunk(
        workspace_id=actor.workspace_id,
        document_id=document.id,
        index_version=1,
        position=0,
        content="用队列。",
        locator={"line_start": 1},
    )
    session.add(chunk)
    session.flush()
    candidate = {
        "chunk_id": str(chunk.id),
        "document_id": str(document.id),
        "content": chunk.content,
        "locator": chunk.locator,
        "ranks": {"vector": 1},
    }
    monkeypatch.setattr(knowledge_ai.retrieval, "search", lambda *a, **k: {"items": [candidate]})
    settings = AISettings(
        ai_base_url="https://example.test/v1",
        ai_model="mock",
        ai_api_key="mock",
        ai_daily_cost_limit=None,
    )
    monkeypatch.setattr(ai_runs, "settings_for_ai", lambda: settings)
    run = knowledge_ai.enqueue(
        session,
        actor.workspace_id,
        actor.user_id,
        search.id,
        uuid4(),
        "answer",
        0.35,
        True,
        workflow=True,
    )
    run_id = UUID(run["id"])
    selected = tool({"document_id": str(document.id)})
    selected.tool_calls[0]["function"]["name"] = "document_search"
    replies = iter(
        [selected, reply('{"order":[1]}'), httpx.ReadTimeout("interrupted"), reply(VALID)]
    )

    def provider(*args, **kwargs):
        value = next(replies)
        if isinstance(value, Exception):
            raise value
        return value

    monkeypatch.setattr(workflow.provider, "call_provider", provider)

    class Factory:
        @contextmanager
        def begin(self):
            with session.begin_nested():
                yield session

    assert ai_runs.worker_once(Factory(), run_id)
    interrupted = knowledge_ai.detail(session, actor.workspace_id, run_id)
    assert interrupted["resumable"]
    assert interrupted["workflow_steps"][0]["name"] == "document_search"
    assert interrupted["workflow_steps"][-1]["node"] == "rerank"
    resumed = knowledge_ai.resume(session, actor.workspace_id, actor.user_id, run_id, True)
    assert resumed["status"] == "queued"
    assert ai_runs.worker_once(Factory(), run_id)
    completed = knowledge_ai.detail(session, actor.workspace_id, run_id)
    assert completed["status"] == "ready"
    assert completed["claims"][0]["citation"]["chunk_id"] == str(chunk.id)
    assert completed["structured_output"]["successes"] == 1


def test_empty_evidence_gate_refuses_without_generation(monkeypatch):
    calls = []

    def provider(*args, **kwargs):
        calls.append(kwargs)
        return tool({})

    monkeypatch.setattr(workflow.provider, "call_provider", provider)
    state = workflow.execute(
        None,
        {
            "query": "question",
            "sources": [
                {"number": 1, "document_id": str(uuid4()), "title": "empty", "content": "   "}
            ],
        },
        [1],
        None,
        lambda _: None,
    )
    assert len(calls) == 1
    assert state["answer"]["claims"] == []
    assert [step["node"] for step in state["trace"]] == [
        "intent",
        "retrieve",
        "evidence_gate",
        "refuse",
    ]
