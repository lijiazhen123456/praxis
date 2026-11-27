"""Exact vector baseline with an optional HNSW comparison in a temporary table."""

import argparse
import json
from statistics import quantiles
from time import perf_counter
from uuid import UUID

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import column, func, insert, select, table, text
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.expression import ClauseElement, Executable

from app.config import get_settings
from app.db import BackgroundSession
from app.models import ChunkEmbedding, Membership
from app.models.search import SearchRun
from app.services.embeddings import eligible_vectors, vector_search, vector_statement


class Explain(Executable, ClauseElement):
    inherit_cache = False

    def __init__(self, statement):
        self.statement = statement


@compiles(Explain, "postgresql")
def compile_explain(element, compiler, **kwargs):
    return "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + compiler.process(
        element.statement, **kwargs
    )


def compare_hnsw(session, workspace_id, vector, config, limit=30, samples=20):
    dims = config["dimensions"]
    if type(dims) is not int or not 1 <= dims <= 2000:
        raise ValueError("本对照使用 vector HNSW，维度须为 1 到 2000")
    vector_statement(workspace_id, vector, config, limit)
    candidates = eligible_vectors(
        workspace_id, config, ChunkEmbedding.chunk_id, ChunkEmbedding.embedding
    ).where(func.vector_dims(ChunkEmbedding.embedding) == dims)
    with session.begin_nested():
        session.execute(
            text(f"""
            CREATE TEMP TABLE praxis_ann_sample(chunk_id uuid, embedding vector({dims}))
            ON COMMIT DROP
        """)
        )
        sample = table("praxis_ann_sample", column("chunk_id"), column("embedding", VECTOR(dims)))
        session.execute(
            insert(sample).from_select(["chunk_id", "embedding"], candidates.limit(25001))
        )
        count = session.scalar(select(func.count()).select_from(sample))
        if count > 25000:
            raise ValueError("对照超过 25,000 个候选，请在离线评估库选择较小范围")
        distance = sample.c.embedding.cosine_distance(vector)
        lookup = (
            select(sample.c.chunk_id, distance.label("distance")).order_by(distance).limit(limit)
        )

        def run():
            rows = session.execute(lookup).all()
            elapsed = []
            for _ in range(samples):
                started = perf_counter()
                session.execute(lookup).all()
                elapsed.append((perf_counter() - started) * 1000)
            return rows, round(quantiles(elapsed, n=100, method="inclusive")[94], 3)

        exact, exact_p95_ms = run()
        exact_plan = session.scalar(Explain(lookup))[0]
        started = perf_counter()
        session.execute(
            text(
                "CREATE INDEX praxis_ann_hnsw ON praxis_ann_sample "
                "USING hnsw (embedding vector_cosine_ops)"
            )
        )
        build_ms = round((perf_counter() - started) * 1000, 3)
        # Validate the HNSW path even when a small corpus favors a sequential scan.
        previous_scan = session.scalar(text("SHOW enable_seqscan"))
        previous_ef = session.scalar(text("SELECT current_setting('hnsw.ef_search', true)"))
        session.execute(text("SET LOCAL enable_seqscan = off"))
        session.execute(text("SET LOCAL hnsw.ef_search = 100"))
        approximate, hnsw_p95_ms = run()
        hnsw_plan = session.scalar(Explain(lookup))[0]
        session.execute(
            text("SELECT set_config('enable_seqscan', :prior, true)"), {"prior": previous_scan}
        )
        session.execute(
            text("SELECT set_config('hnsw.ef_search', :prior, true)"),
            {"prior": previous_ef or "40"},
        )
        session.execute(text("DROP TABLE praxis_ann_sample"))
    exact_ids = {item.chunk_id for item in exact}
    approximate_ids = {item.chunk_id for item in approximate}
    return {
        "candidates": count,
        "exact_results": len(exact),
        "hnsw_results": len(approximate),
        "recall_at_k_vs_exact": len(exact_ids & approximate_ids) / len(exact_ids)
        if exact_ids
        else None,
        "exact_p95_ms": exact_p95_ms,
        "hnsw_p95_ms": hnsw_p95_ms,
        "index_build_ms": build_ms,
        "exact_plan": exact_plan,
        "hnsw_plan": hnsw_plan,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("search_id", type=UUID)
    parser.add_argument("--samples", type=int, choices=range(2, 101), default=20, metavar="2-100")
    parser.add_argument("--compare-hnsw", action="store_true")
    args = parser.parse_args()
    with BackgroundSession() as session:
        run = session.scalar(
            select(SearchRun)
            .join(Membership, Membership.workspace_id == SearchRun.workspace_id)
            .where(
                SearchRun.id == args.search_id, Membership.user_id == get_settings().local_user_id
            )
        )
        if run is None or run.status != "ready":
            parser.error("需要当前本机用户可访问且已就绪的检索 ID")
        inputs = (run.workspace_id, run.query_vector, run.config, 30)
        vector_search(session, *inputs)
        samples = []
        for _ in range(args.samples):
            start = perf_counter()
            items = vector_search(session, *inputs)
            samples.append((perf_counter() - start) * 1000)
        plan = session.scalar(Explain(vector_statement(*inputs)))[0]
        report = {
            "samples": len(samples),
            "p95_ms": round(quantiles(samples, n=100, method="inclusive")[94], 2),
            "results": len(items),
            "threshold_counts": {
                str(threshold): sum(1 - item["distance"] >= threshold for item in items)
                for threshold in (0.2, 0.35, 0.5)
            },
            "plan": plan,
        }
        if args.compare_hnsw:
            report["hnsw_experiment"] = compare_hnsw(session, *inputs, samples=args.samples)
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
