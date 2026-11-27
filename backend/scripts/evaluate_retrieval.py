"""Offline fixed ranking smoke evaluation; does not measure real model recall."""

import json

from app.services.retrieval import fuse

CASES = [
    {"id": "overlap", "keyword": ["a", "b"], "vector": ["b", "c"], "relevant": ["b"]},
    {"id": "semantic_only", "keyword": [], "vector": ["c", "d"], "relevant": ["c"]},
    {"id": "keyword_only", "keyword": ["a"], "vector": [], "relevant": ["a"]},
    {"id": "no_evidence", "keyword": [], "vector": [], "relevant": []},
]


def main():
    report = []
    for case in CASES:
        rows = fuse(
            [{"chunk_id": key} for key in case["keyword"]],
            [{"chunk_id": key} for key in case["vector"]],
            limit=5,
        )
        ids = [row["chunk_id"] for row in rows]
        relevant = set(case["relevant"])
        recall = len(set(ids) & relevant) / len(relevant) if relevant else None
        rank = next((i for i, key in enumerate(ids, 1) if key in relevant), None)
        report.append(
            {
                "case": case["id"],
                "ranking": ids,
                "recall_at_5": recall,
                "reciprocal_rank": 1 / rank if rank else 0,
                "empty_expected": not relevant,
                "empty_actual": not ids,
            }
        )
    print(
        json.dumps(
            {"scope": "synthetic_ranking_only", "cases": report}, ensure_ascii=False, indent=2
        )
    )


if __name__ == "__main__":
    main()
