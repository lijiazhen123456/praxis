import json
from io import BytesIO
from zipfile import ZipFile

from app.services import document_text, knowledge_ai, retrieval_evaluation
from scripts.evaluate_knowledge import answer_checks


def test_cross_chunk_requires_both_facts_in_the_matching_claims():
    payload = {"sources": [{"content": "检查 /ready。"}, {"content": "成功返回 HTTP 200。"}]}
    claims = [
        {"source": 1, "quote": "检查 /ready。", "text": "检查 /ready。"},
        {"source": 2, "quote": "成功返回 HTTP 200。", "text": "成功返回 HTTP 500。"},
    ]
    answer = knowledge_ai.decode(knowledge_ai.ANSWER, json.dumps({"claims": claims}), payload)
    report = answer_checks("cross_chunk", True, answer.claims)
    assert report["answer_presence_passed"]
    assert not report["passed"]
    assert report["missing_facts"] == [{"source": 2, "fact": "200"}]

    claims[1]["text"] = "成功返回 HTTP 200。"
    answer = knowledge_ai.decode(knowledge_ai.ANSWER, json.dumps({"claims": claims}), payload)
    assert answer_checks("cross_chunk", True, answer.claims)["passed"]


def test_summary_compares_common_methods_and_separates_unanswerable_questions():
    common = {"k": 5, "threshold": 0.35, "embedding_config": {"dimensions": 2}}
    answerable = retrieval_evaluation.metrics([{"chunk_id": "a"}], {"a"}, 5)
    unanswerable = retrieval_evaluation.metrics([{"chunk_id": "a"}], set(), 5)
    summary = retrieval_evaluation.summarize(
        [
            {**common, "metrics": {"hybrid": answerable, "rerank": answerable}},
            {**common, "metrics": {"hybrid": unanswerable}},
        ]
    )
    assert summary["methods"] == {
        "hybrid": {
            "mean_recall": {"value": 1, "count": 1},
            "mrr": {"value": 1, "count": 1},
            "false_recall_rate": {"value": 1, "count": 1},
        }
    }


def test_answer_candidates_drop_single_generic_keyword_but_keep_exact_match():
    generic = {
        "content": "后台备份",
        "ranks": {"keyword": 1},
        "keyword_score": 1,
        "document_id": "a",
    }
    exact = {
        "content": "后台任务如何重试",
        "ranks": {"keyword": 2},
        "keyword_score": 1,
        "document_id": "b",
    }
    semantic = {"content": "失败后重新排队", "ranks": {"vector": 1}, "document_id": "c"}
    assert knowledge_ai.answer_candidates([generic, exact, semantic], "后台任务如何重试") == [
        exact,
        semantic,
    ]


def test_word_nested_table_and_grid_span_keep_distinct_locations():
    archive = BytesIO()
    with ZipFile(archive, "w") as file:
        file.writestr(
            "word/document.xml",
            """
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
              <w:body><w:tbl><w:tr>
                <w:tc><w:tcPr><w:gridSpan w:val="2"/></w:tcPr>
                  <w:tbl><w:tr><w:tc><w:p><w:r><w:t>nested</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
                </w:tc>
                <w:tc><w:p><w:r><w:t>third column</w:t></w:r></w:p></w:tc>
              </w:tr></w:tbl></w:body>
            </w:document>
        """,
        )
    text, locations = document_text.docx_structure(archive.getvalue())
    assert text.splitlines() == ["nested", "third column"]
    assert locations[0]["table"] == 2
    assert locations[0]["parent_cells"] == [{"table": 1, "row": 1, "column": 1}]
    assert locations[1]["column"] == 3
