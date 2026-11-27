from app.services.retrieval import fuse, keyword_search


def test_rrf_promotes_overlap_without_adding_distance():
    result = fuse(
        [{"chunk_id": "a"}, {"chunk_id": "b"}],
        [{"chunk_id": "b", "distance": 0.9}, {"chunk_id": "c", "distance": 0.0}],
    )
    assert [r["chunk_id"] for r in result] == ["b", "a", "c"]
    assert result[0]["ranks"] == {"keyword": 2, "vector": 1}
    assert result[0]["distance"] == 0.9


def test_rrf_deduplicates_and_limits():
    result = fuse([{"chunk_id": "a"}, {"chunk_id": "a"}], [], limit=1)
    assert len(result) == 1
    assert result[0]["rrf_score"] == 1 / 61
    assert fuse([], []) == []


def test_keywords_current_version_and_scope(api):
    from app.models.v0 import Chunk, Document

    _, session, first, second = api
    for owner, deleted in [(first, False), (second, False), (first, True)]:
        from datetime import UTC, datetime
        from uuid import uuid4

        doc = Document(
            workspace_id=owner.workspace_id,
            title="test",
            sha256=uuid4().hex * 2,
            status="ready",
            active_version=2,
            deleted_at=datetime.now(UTC) if deleted else None,
        )
        session.add(doc)
        session.flush()
        for version in [1, 2]:
            session.add(
                Chunk(
                    workspace_id=owner.workspace_id,
                    document_id=doc.id,
                    index_version=version,
                    position=0,
                    content="Python FastAPI 中文资料",
                    locator={},
                )
            )
    session.flush()
    result = keyword_search(session, first.workspace_id, "Python FastAPI")
    assert len(result) == 1
    assert result[0]["document_version"] == 2
    assert result[0]["keyword_score"] == 2
    assert keyword_search(session, first.workspace_id, "不存在") == []
    assert keyword_search(session, first.workspace_id, "%") == []


def test_threshold_only_filters_vector_candidates(monkeypatch):
    from app.services import retrieval

    keyword = [{"chunk_id": "keyword"}]
    monkeypatch.setattr(retrieval, "keyword_search", lambda *args, **kwargs: keyword)
    monkeypatch.setattr(
        retrieval,
        "vector_search",
        lambda *args: [
            {"chunk_id": "weak", "distance": 0.8},
            {"chunk_id": "strong", "distance": 0.2},
        ],
    )
    result = retrieval.search(None, None, "query", [1.0], {}, threshold=0.35)
    assert {item["chunk_id"] for item in result["items"]} == {"keyword", "strong"}
