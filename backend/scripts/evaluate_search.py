"""Replay labelled JSONL queries against the real workspace keyword retriever."""

import argparse
import json
from statistics import mean, quantiles
from time import perf_counter
from uuid import UUID

from sqlalchemy import select

from app.db import BackgroundSession
from app.models.search import SearchRun
from app.services.retrieval import keyword_search, search


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset")
    parser.add_argument("--workspace", required=True, type=UUID)
    parser.add_argument("--k", type=int, default=10)
    parser.add_argument("--hybrid", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.k <= 100:
        parser.error("k must be between 1 and 100")
    cases = [json.loads(line) for line in open(args.dataset, encoding="utf-8") if line.strip()]
    reports = {}
    for mode in ("keyword", "full_text", "hybrid") if args.hybrid else ("keyword", "full_text"):
        rows, times = [], []
        with BackgroundSession() as session:
            for case in cases:
                start = perf_counter()
                if mode == "hybrid":
                    saved = session.scalar(
                        select(SearchRun).where(
                            SearchRun.id == UUID(case["search_run_id"]),
                            SearchRun.workspace_id == args.workspace,
                            SearchRun.status == "ready",
                        )
                    )
                    if saved is None or saved.query != case["query"]:
                        raise ValueError("Stored query unavailable or differs from dataset")
                    results = search(
                        session,
                        args.workspace,
                        saved.query,
                        saved.query_vector,
                        saved.config,
                        args.k,
                    )["items"]
                else:
                    results = keyword_search(
                        session,
                        args.workspace,
                        case["query"],
                        args.k,
                        full_text=mode == "full_text",
                    )
                times.append((perf_counter() - start) * 1000)
                relevant = set(case["relevant_chunk_ids"])
                ids = [result["chunk_id"] for result in results]
                rank = next((n for n, key in enumerate(ids, 1) if key in relevant), None)
                rows.append(
                    {
                        "id": case["id"],
                        "results": ids,
                        "recall": len(set(ids) & relevant) / len(relevant) if relevant else None,
                        "rr": 1 / rank if rank else 0,
                        "empty_correct": not ids if not relevant else None,
                    }
                )
        recalls = [row["recall"] for row in rows if row["recall"] is not None]
        reports[mode] = {
            "recall_at_k": mean(recalls) if recalls else None,
            "mrr": mean(row["rr"] for row in rows) if rows else None,
            "p95_ms": quantiles(times, n=100, method="inclusive")[94]
            if len(times) > 1
            else (times[0] if times else None),
            "cases": rows,
        }
    print(json.dumps({"k": args.k, "reports": reports}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
