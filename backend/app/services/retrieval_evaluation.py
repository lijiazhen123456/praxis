"""用当前空间的真实查询向量和人工标签评估三种召回方式。"""

from statistics import mean
from time import perf_counter

from sqlalchemy import select

from app.models.search import SearchRun
from app.models.v0 import Chunk, Document, Evaluation
from app.services import knowledge_ai, retrieval
from app.services.common import fail, row, scoped


def active_chunks(session, workspace_id, document_id, offset=0):
    document = scoped(session, Document, workspace_id, document_id)
    if document.deleted_at or document.active_version is None:
        return []
    return list(
        session.scalars(
            select(Chunk)
            .where(
                Chunk.workspace_id == workspace_id,
                Chunk.document_id == document_id,
                Chunk.index_version == document.active_version,
            )
            .order_by(Chunk.position)
            .offset(offset)
            .limit(101)
        )
    )


def metrics(items, relevant, k):
    ids = list(dict.fromkeys(item["chunk_id"] for item in items))[:k]
    rank = next((i for i, key in enumerate(ids, 1) if key in relevant), None)
    return {
        "chunk_ids": ids,
        "recall": len(set(ids) & relevant) / len(relevant) if relevant else None,
        "reciprocal_rank": 1 / rank if rank else (0 if relevant else None),
        "false_recall": bool(ids) if not relevant else None,
    }


def summarize(reports):
    if not reports or any(
        (report["k"], report["threshold"], report["embedding_config"])
        != (reports[0]["k"], reports[0]["threshold"], reports[0]["embedding_config"])
        for report in reports
    ):
        raise ValueError("所有报告必须使用相同的 K、阈值和 Embedding 配置")
    methods = set.intersection(*(set(report["metrics"]) for report in reports))
    fields = {
        "mean_recall": "recall",
        "mrr": "reciprocal_rank",
        "false_recall_rate": "false_recall",
    }
    summary = {}
    for method in sorted(methods):
        summary[method] = {}
        for metric, field in fields.items():
            values = [
                report["metrics"][method][field]
                for report in reports
                if report["metrics"][method][field] is not None
            ]
            summary[method][metric] = {
                "value": mean(values) if values else None,
                "count": len(values),
            }
    return {"cases": len(reports), "k": reports[0]["k"], "methods": summary}


def evaluate(
    session,
    workspace_id,
    run_id,
    labels,
    no_answer,
    k,
    threshold,
    rerank_id=None,
    *,
    category=None,
    answer_id=None,
    citation_support=(),
):
    run = scoped(session, SearchRun, workspace_id, run_id)
    if run.status != "ready":
        fail("SEARCH_NOT_READY", "请先完成一次自然语言检索")
    if bool(labels) == no_answer:
        fail("LABELS_REQUIRED", "请选择相关片段，或标记该查询无答案")
    relevant = {str(key) for key in labels}
    label_versions = []
    # 人工标签可来自未召回的片段，也必须属于当前空间和有效版本。
    if labels:
        found = session.execute(
            select(Chunk.id, Chunk.document_id, Chunk.index_version)
            .join(
                Document,
                (Document.id == Chunk.document_id) & (Document.workspace_id == Chunk.workspace_id),
            )
            .where(
                Chunk.id.in_(labels),
                Chunk.workspace_id == workspace_id,
                Document.deleted_at.is_(None),
                Chunk.index_version == Document.active_version,
            )
        ).all()
        if {str(key) for key, _, _ in found} != relevant:
            fail("LABEL_INVALID", "标注包含已删除、旧版本或不可访问的片段")
        label_versions = [
            {"chunk_id": str(key), "document_id": str(document), "version": version}
            for key, document, version in found
        ]
    effective_query = run.retrieval_text or run.query
    raw_keyword, raw_vector = retrieval.candidates(
        session,
        workspace_id,
        effective_query,
        run.query_vector,
        run.config,
        threshold=None,
        segment=False,
    )
    start = perf_counter()
    keyword, vector = retrieval.candidates(
        session,
        workspace_id,
        effective_query,
        run.query_vector,
        run.config,
        threshold=None,
        depth=60,
    )
    retrieval_ms = round((perf_counter() - start) * 1000)
    depth_sweep = {}
    for depth in (10, 30, 60):
        for value in sorted({0.2, 0.35, 0.5, threshold}):
            eligible = [item for item in vector[:depth] if 1 - item["distance"] >= value]
            depth_sweep[f"{depth}/{value}"] = {
                "vector_count": len(eligible),
                **metrics(retrieval.fuse(keyword[:depth], eligible), relevant, k),
            }
    keyword, vector = keyword[:30], vector[:30]
    thresholds = sorted({0.2, 0.35, 0.5, threshold})
    sweep = {}
    for value in thresholds:
        filtered = [item for item in vector if 1 - item["distance"] >= value]
        sweep[str(value)] = {
            "vector": metrics(filtered, relevant, k),
            "hybrid": metrics(retrieval.fuse(keyword, filtered), relevant, k),
            "vector_count": len(filtered),
        }
    vector = [item for item in vector if 1 - item["distance"] >= threshold]
    hybrid = retrieval.fuse(keyword, vector)
    full_text = retrieval.keyword_search(session, workspace_id, effective_query, full_text=True)
    report = {
        name: metrics(items, relevant, k)
        for name, items in {
            "keyword": keyword,
            "vector": vector,
            "baseline_hybrid": retrieval.fuse(raw_keyword, raw_vector),
            "hybrid": hybrid,
            "full_text_simple": full_text,
        }.items()
    }
    rerank = None
    if rerank_id is not None:
        ranking = knowledge_ai.detail(session, workspace_id, rerank_id)
        if (
            ranking["mode"] != "rerank"
            or ranking["status"] != "ready"
            or ranking["search_id"] != str(run_id)
            or ranking["threshold"] != threshold
            or {item["chunk_id"] for item in ranking["items"]}
            != {item["chunk_id"] for item in hybrid[:10]}
        ):
            fail("RERANK_NOT_READY", "重排结果与当前候选集不一致，请重新重排", 409)
        report["rerank"] = metrics(ranking["items"], relevant, k)
        report["hybrid_top10"] = metrics(hybrid[:10], relevant, k)
        rerank = {key: ranking[key] for key in ("id", "usage", "elapsed_ms")}
    answer_review = None
    if answer_id is not None:
        answer = knowledge_ai.detail(session, workspace_id, answer_id)
        if (
            answer["mode"] != "answer"
            or answer["status"] != "ready"
            or answer["search_id"] != str(run_id)
            or answer["threshold"] != threshold
            or len(citation_support) != len(answer["claims"])
        ):
            fail("ANSWER_REVIEW_INVALID", "回答已失效或引用评分不完整", 409)
        answer_review = {
            "id": str(answer_id),
            "claims": [
                {
                    "chunk_id": claim["citation"]["chunk_id"],
                    "text": claim["text"],
                    "quote": claim["quote"],
                    "supported": supported,
                }
                for claim, supported in zip(answer["claims"], citation_support)
            ],
        }
    elif citation_support:
        fail("ANSWER_REVIEW_INVALID", "引用评分需要关联本次回答")
    evaluation = Evaluation(
        workspace_id=workspace_id,
        title="真实资料检索评估",
        dataset_version="retrieval-v2",
        cases=[
            {
                "search_run_id": str(run_id),
                "query": run.query,
                "retrieval_text": effective_query,
                "relevant_chunk_ids": sorted(relevant),
                "no_answer": no_answer,
                "category": category,
            }
        ],
        report={
            "k": k,
            "threshold": threshold,
            "embedding_config": run.config,
            "metrics": report,
            "retrieval_ms": retrieval_ms,
            "rerank": rerank,
            "label_versions": label_versions,
            "answer_review": answer_review,
            "threshold_sweep": sweep,
            "depth_sweep": depth_sweep,
        },
    )
    session.add(evaluation)
    session.flush()
    return row(evaluation)
