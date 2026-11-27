import json
from contextlib import contextmanager
from uuid import UUID, uuid4

import pytest

from app.models.search import SearchRun
from app.models.v0 import Chunk, Document
from app.services import ai_breakdown, ai_runs, knowledge_ai, retrieval, retrieval_evaluation
from app.services.embeddings import vector_statement
from app.services.search_runs import retrieval_query
from scripts.benchmark_vector_search import Explain


def test_followup_search_keeps_topic_for_references_and_drops_it_for_new_topics():
    context = "上轮问题：如何处理后台任务\n上轮回答摘要：可使用队列。\n追问："
    assert retrieval_query(context + "它有什么用？", uuid4()) == "如何处理后台任务\n它有什么用？"
    assert (
        retrieval_query(context + "PostgreSQL 怎么建立索引？", uuid4())
        == "PostgreSQL 怎么建立索引？"
    )
    assert retrieval_query(context + "它有什么用？", None) == context + "它有什么用？"


def test_adjacent_context_is_scoped_and_uses_serialized_byte_budget(api):
    _, session, owner, _ = api
    document = Document(
        workspace_id=owner.workspace_id,
        title="表格资料",
        sha256="1" * 64,
        status="ready",
        active_version=2,
    )
    session.add(document)
    session.flush()

    def chunk(version, position, content, headers=None):
        entity = Chunk(
            workspace_id=owner.workspace_id,
            document_id=document.id,
            index_version=version,
            position=position,
            content=content,
            locator={"word_lines": [{"table_headers": headers or []}]},
        )
        session.add(entity)
        session.flush()
        return entity

    seed = chunk(2, 0, """有效数据\n"字符" """ * 500, ["指标", "单位"])
    neighbor = chunk(2, 1, "计算规则。" * 1000)
    chunk(1, 1, "过期数据")
    matches = knowledge_ai.adjacent_candidates(
        session,
        owner.workspace_id,
        [
            {
                "chunk_id": str(seed.id),
                "content": seed.content,
                "locator": seed.locator,
                "ranks": {},
            }
        ],
    )
    refs = knowledge_ai.answer_refs(matches, "如何计算？", True)
    payload = knowledge_ai.material(
        session, owner.workspace_id, {"query": "如何计算？", "sources": refs}
    )
    assert [source["chunk_id"] for source in payload["sources"]] == [str(seed.id), str(neighbor.id)]
    assert payload["sources"][0]["table_headers"] == ["指标", "单位"]
    assert payload["sources"][1]["origin"] == "同文档同版本相邻片段"
    assert (
        knowledge_ai.wire_bytes(knowledge_ai.model_payload(payload))
        <= knowledge_ai.WORKFLOW_CONTEXT_BYTES
    )


def test_indexed_fulltext_and_alias_paths(api):
    from sqlalchemy import text

    _, session, owner, _ = api
    document = Document(
        workspace_id=owner.workspace_id,
        title="检索术语",
        sha256="2" * 64,
        status="ready",
        active_version=1,
    )
    session.add(document)
    session.flush()
    item = Chunk(
        workspace_id=owner.workspace_id,
        document_id=document.id,
        index_version=1,
        position=0,
        content="倒数排名融合用于混合检索。 PostgreSQL supports full text search.",
        locator={},
    )
    session.add(item)
    session.flush()
    assert retrieval.keyword_search(session, owner.workspace_id, "RRF", segment=False) == []
    assert retrieval.keyword_search(session, owner.workspace_id, "RRF")[0]["chunk_id"] == str(
        item.id
    )
    matches = retrieval.keyword_search(session, owner.workspace_id, "PostgreSQL", full_text=True)
    assert matches[0]["chunk_id"] == str(item.id)
    definition = session.scalar(
        text(
            "SELECT indexdef FROM pg_indexes WHERE schemaname = 'app' "
            "AND indexname = 'ix_chunks_content_fts'"
        )
    )
    assert "USING gin" in definition and "to_tsvector('simple'::regconfig, content)" in definition


@pytest.mark.parametrize("mode, valid", [("rerank", True), ("answer", True), ("answer", False)])
def test_knowledge_workflow(api, monkeypatch, mode, valid):
    _, session, first, _ = api
    doc = Document(
        workspace_id=first.workspace_id,
        title="学习笔记",
        sha256="8" * 64,
        status="ready",
        active_version=1,
    )
    session.add(doc)
    session.flush()
    chunk = Chunk(
        workspace_id=first.workspace_id,
        document_id=doc.id,
        index_version=1,
        position=0,
        content="使用队列处理后台任务。",
        locator={"line_start": 1, "line_end": 1},
    )
    search = SearchRun(
        workspace_id=first.workspace_id,
        actor_id=first.user_id,
        request_id=uuid4(),
        query="如何处理后台任务",
        status="ready",
        query_vector=[1.0, 0.0],
        config={"dimensions": 2},
        charged_tokens=10,
    )
    session.add_all([chunk, search])
    session.flush()
    evaluation = retrieval_evaluation.evaluate(
        session,
        first.workspace_id,
        search.id,
        [chunk.id],
        False,
        5,
        0.35,
    )
    assert evaluation["report"]["metrics"]["hybrid"]["recall"] == 1
    assert (
        evaluation["report"]["threshold_sweep"]["0.35"]["hybrid"]
        == evaluation["report"]["metrics"]["hybrid"]
    )
    assert evaluation["report"]["metrics"]["baseline_hybrid"]["recall"] == 0
    plan = session.scalar(
        Explain(vector_statement(first.workspace_id, [1.0, 0.0], search.config, 5))
    )
    assert plan[0]["Plan"]["Actual Rows"] == 0

    settings = ai_breakdown.AISettings(
        ai_base_url="https://example.test/v1",
        ai_model="mock",
        ai_api_key="mock",
        ai_daily_cost_limit=None,
    )
    monkeypatch.setattr(ai_runs, "settings_for_ai", lambda: settings)
    request_id = uuid4()
    args = (session, first.workspace_id, first.user_id, search.id, request_id, mode, 0.35, True)
    run = knowledge_ai.enqueue(*args)
    assert run["status"] == "queued"
    assert knowledge_ai.enqueue(*args)["id"] == run["id"]

    class Factory:
        @contextmanager
        def begin(self):
            with session.begin_nested():
                yield session

    def provider(settings, data, *, prompt):
        assert data["sources"][0]["content"] == chunk.content
        result = (
            {"order": [1]}
            if mode == "rerank"
            else {
                "claims": [
                    {
                        "text": "可使用队列。",
                        "source": 1,
                        "quote": chunk.content if valid else "伪造引文",
                    }
                ]
            }
        )
        return ai_breakdown.ProviderReply(json.dumps(result), None, None)

    monkeypatch.setattr(ai_breakdown, "call_provider", provider)
    assert ai_runs.worker_once(Factory(), UUID(run["id"]))
    result = knowledge_ai.detail(session, first.workspace_id, UUID(run["id"]))
    assert result["status"] == ("ready" if valid else "failed")
    if valid:
        comparison = retrieval_evaluation.evaluate(
            session,
            first.workspace_id,
            search.id,
            [chunk.id],
            False,
            5,
            0.35,
            rerank_id=UUID(run["id"]) if mode == "rerank" else None,
            answer_id=UUID(run["id"]) if mode == "answer" else None,
            citation_support=[True] if mode == "answer" else [],
        )["report"]
        assert comparison["label_versions"][0]["version"] == 1
        if mode == "rerank":
            assert comparison["metrics"]["rerank"]["recall"] == 1
            assert comparison["metrics"]["hybrid_top10"]["recall"] == 1
        else:
            assert comparison["answer_review"]["claims"][0]["supported"]
            history = knowledge_ai.answer_history(session, first.workspace_id, first.user_id)
            assert history[0]["id"] == run["id"]
            assert history[0]["previous_answer_id"] is None
            assert knowledge_ai.answer_history(session, first.workspace_id, api[3].user_id) == []
        if mode == "answer":
            followup = knowledge_ai.followup_query(
                session, first.workspace_id, UUID(run["id"]), "它有什么用？"
            )
            assert "上轮问题：如何处理后台任务" in followup
            assert "上轮回答摘要：可使用队列。" in followup
            assert followup.endswith("追问：它有什么用？")
            followup_search = SearchRun(
                workspace_id=first.workspace_id,
                actor_id=first.user_id,
                request_id=uuid4(),
                query=followup,
                status="ready",
                query_vector=[1.0, 0.0],
                config={"dimensions": 2},
                charged_tokens=10,
                previous_answer_id=UUID(run["id"]),
            )
            session.add(followup_search)
            session.flush()
            child = knowledge_ai.enqueue(
                session,
                first.workspace_id,
                first.user_id,
                followup_search.id,
                uuid4(),
                "answer",
                0.35,
                True,
            )
            url = f"/v1/workspaces/{first.workspace_id}/search/answers/{child['id']}/thread"
            headers = {"Authorization": "Bearer test-token"}
            thread = api[0].get(url, headers=headers).json()
            assert [item["id"] for item in thread["items"]] == [run["id"], child["id"]]
            assert thread["items"][0]["answer"]["claims"]
            assert thread["items"][1]["question"] == "它有什么用？"
            latest = api[0].get(url, headers=headers, params={"limit": 1}).json()
            assert latest["older_offset"] == 1
            earlier = api[0].get(url, headers=headers, params={"limit": 1, "offset": 1}).json()
            assert earlier["items"][0]["id"] == run["id"] and earlier["older_offset"] is None
            from app.errors import AppError

            with pytest.raises(AppError) as denied:
                knowledge_ai.answer_thread(
                    session, first.workspace_id, api[3].user_id, UUID(child["id"]), 0, 10
                )
            assert denied.value.status_code == 404
        doc.active_version = 2
        session.flush()
        assert (
            knowledge_ai.detail(session, first.workspace_id, UUID(run["id"]))["status"] == "stale"
        )
        if mode == "answer":
            assert (
                api[0].get(url, headers=headers).json()["items"][0]["answer"]["status"] == "stale"
            )
            assert ai_runs.worker_once(Factory(), UUID(child["id"]))
            failed = knowledge_ai.detail(session, first.workspace_id, UUID(child["id"]))
            assert failed["error_code"] == "AI_SOURCE_CHANGED"
