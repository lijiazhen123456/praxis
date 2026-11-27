"""Deterministic hybrid retrieval; no model calls or writes."""

import re

import jieba
from sqlalchemy import case, func, literal_column, or_, select

from app.models.v0 import Chunk, Document
from app.services.embeddings import vector_search
from app.services.reranking import rerank
from app.telemetry import job_stage

TERM_ALIASES = (
    ("postgres", "postgresql", "pg数据库"),
    ("embedding", "嵌入向量", "文本向量化"),
    ("hnsw", "近似最近邻"),
    ("rrf", "倒数排名融合", "互惠排序融合"),
    ("ssr", "服务端渲染"),
    ("redis", "redis缓存"),
    ("ohlc", "开高低收"),
    ("kyc", "了解你的客户", "客户身份识别"),
    ("aml", "反洗钱"),
    ("限流", "rate limit", "http 429"),
)
IDENTIFIERS = re.compile(r"(?<!\w)/?[a-z0-9_]+(?:[./-][a-z0-9_]+)+")


def keyword_search(session, workspace_id, query, limit=30, *, segment=True, full_text=False):
    # 保留英文标识符。只对含中文的词项分词，并保留原词以支持完整短语。
    words = re.findall(r"[\w]+", query.lower())
    candidates = []
    if segment:
        # Keep identifiers such as app.worker and vector-cosine intact as well.
        candidates.extend(IDENTIFIERS.findall(query.lower()))
    for word in words:
        candidates.append(word)
        if segment and re.search(r"[\u3400-\u9fff]", word):
            candidates.extend(
                token for token in jieba.cut_for_search(word, HMM=False) if len(token) > 1
            )
    if segment:
        text = query.lower().strip()
        for group in TERM_ALIASES:
            if any(
                re.search(rf"(?<![a-z0-9_]){re.escape(term)}(?![a-z0-9_])", text) for term in group
            ):
                candidates.extend(group)
    terms = list(dict.fromkeys(candidates))[:16]
    if not terms:
        return []
    matches = [Chunk.content.icontains(term, autoescape=True) for term in terms]
    score = sum(case((match, 1), else_=0) for match in matches)
    # 标题只提升正文已命中的片段，避免同一资料的无关片段被整批召回。
    order_score = score
    if segment:
        order_score += sum(
            case((Document.title.icontains(term, autoescape=True), 1), else_=0) for term in terms
        )
    predicate = or_(*matches)
    if full_text:
        config = literal_column("'simple'::regconfig")
        query_terms = [func.plainto_tsquery(config, term) for term in terms]
        tsquery = query_terms[0]
        for term in query_terms[1:]:
            tsquery = tsquery.op("||")(term)
        document = func.to_tsvector(config, Chunk.content)
        predicate = document.bool_op("@@")(tsquery)
        order_score = func.ts_rank(document, tsquery) + 0.5 * func.ts_rank(
            func.to_tsvector(config, Document.title), tsquery
        )
    rows = session.execute(
        select(Chunk, Document, score.label("score"))
        .join(
            Document,
            (Document.id == Chunk.document_id) & (Document.workspace_id == Chunk.workspace_id),
        )
        .where(
            Chunk.workspace_id == workspace_id,
            Document.deleted_at.is_(None),
            Chunk.index_version == Document.active_version,
            predicate,
        )
        .order_by(order_score.desc(), Document.id, Chunk.position)
        .limit(limit)
    ).all()
    return [
        {
            "chunk_id": str(c.id),
            "document_id": str(d.id),
            "title": d.title,
            "content": c.content,
            "locator": c.locator,
            "document_version": c.index_version,
            "keyword_score": int(value),
        }
        for c, d, value in rows
    ]


def fuse(keyword, semantic, limit=20, k=60):
    """RRF ranks, not incompatible raw similarity scores; deduplicate each list."""
    # 只累加各路排名的倒数。同一片段同时命中两路时获得两份贡献。
    merged = {}
    for source, records in [("keyword", keyword), ("vector", semantic)]:
        seen = set()
        for rank, item in enumerate(records, 1):
            key = item["chunk_id"]
            if key in seen:
                continue
            seen.add(key)
            target = merged.setdefault(key, {**item, "rrf_score": 0.0, "ranks": {}})
            target["rrf_score"] += 1 / (k + rank)
            target["ranks"][source] = rank
            if "distance" in item:
                target["distance"] = item["distance"]
    return sorted(merged.values(), key=lambda r: (-r["rrf_score"], r["chunk_id"]))[:limit]


DEFAULT_SIMILARITY = 0.35


def candidates(
    session,
    workspace_id,
    query,
    vector,
    config,
    *,
    threshold=DEFAULT_SIMILARITY,
    segment=True,
    depth=30,
):
    with job_stage("search", "keyword"):
        keyword = keyword_search(session, workspace_id, query, limit=depth, segment=segment)
    with job_stage("search", "vector"):
        semantic = vector_search(session, workspace_id, vector, config, depth)
    # 余弦相似度 = 1 - 距离。只过滤向量路，保留关键词精确命中。
    if threshold is not None:
        semantic = [item for item in semantic if 1 - item["distance"] >= threshold]
    return keyword, semantic


def search(session, workspace_id, query, vector, config, limit=20, *, threshold=DEFAULT_SIMILARITY):
    # 两路分别召回候选，再根据片段 ID 合并并截取最终结果。
    keyword, semantic = candidates(
        session, workspace_id, query, vector, config, threshold=threshold
    )
    with job_stage("search", "rank"):
        items = rerank(query, fuse(keyword, semantic, limit))
    return {
        "items": items,
        "candidates": {"keyword": len(keyword), "vector": len(semantic)},
        "method": "rrf",
        "rrf_k": 60,
        "min_similarity": threshold,
        "config": config,
    }
