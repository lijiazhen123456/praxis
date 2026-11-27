"""Small, fixed acceptance suite for citation QA and retrieval ranking."""

import argparse
import json
from time import perf_counter
from uuid import UUID

from app.services import ai_breakdown, knowledge_ai
from app.services.retrieval import fuse
from app.services.retrieval_evaluation import metrics, summarize

# 文本由验收套件编写。独立于用户知识库，可重复发送给真实模型。
CASES = [
    ("supported", "测试站点的健康检查路径是什么？", ["测试站点的健康检查路径为 /healthz。"], True),
    ("unsupported", "测试站点的管理员密码是什么？", ["测试站点的健康检查路径为 /healthz。"], False),
    (
        "conflicting",
        "两份记录分别给出了什么服务端口？请指出冲突。",
        ["记录甲写明服务端口为 8080。", "记录乙写明服务端口为 8090。"],
        True,
    ),
    (
        "cross_chunk",
        "启动后应检查哪个路径，期望返回什么状态码？",
        ["启动后检查 /ready。", "就绪检查成功时返回 HTTP 200。"],
        True,
    ),
]
# 固定候选排名用于查找融合回归。语义召回质量仍由真实资料人工标注评估。
RANKING_CASES = [
    ("exact_identifier", ["exact", "other"], ["other", "exact"], {"exact"}),
    ("chinese_paraphrase", [], ["related", "other"], {"related"}),
    ("cross_chunk", ["first", "second"], ["second", "first"], {"first", "second"}),
    ("no_answer", [], [], set()),
    ("stale_filtered", ["current"], ["current"], {"current"}),
]

EXPECTED_FACTS = {
    "supported": [(1, "/healthz")],
    "conflicting": [(1, "8080"), (2, "8090")],
    "cross_chunk": [(1, "/ready"), (2, "200")],
}


def answer_checks(name, expected, claims):
    # 只评估固定用例中的已知事实。逐字引文已由 decode 校验出处。
    missing = [
        {"source": source, "fact": fact}
        for source, fact in EXPECTED_FACTS.get(name, [])
        if not any(
            claim.source == source and fact in claim.text and fact in claim.quote
            for claim in claims
        )
    ]
    answer_presence = bool(claims) == expected
    return {
        "answer_presence_passed": answer_presence,
        "missing_facts": missing,
        "passed": answer_presence and not missing,
    }


def ranking_report():
    rows = []
    for name, keyword, vector, labels in RANKING_CASES:
        keyword = [{"chunk_id": key} for key in keyword]
        vector = [{"chunk_id": key} for key in vector]
        rows.append(
            {
                "case": name,
                "keyword": metrics(keyword, labels, 5),
                "vector": metrics(vector, labels, 5),
                "hybrid": metrics(fuse(keyword, vector), labels, 5),
            }
        )
    return rows


def live_report(case=None):
    settings = ai_breakdown.AISettings()
    settings = settings.model_copy(update={"ai_max_output_tokens": 384})
    # 单次验收固定最多四个短请求。已有更低次数配置时按该配置执行。
    if settings.ai_daily_cost_limit is not None:
        raise SystemExit("已启用应用费用预算。请通过页面在正常账本中执行验收用例。")
    report = []
    used = 0
    cases = [item for item in CASES if case is None or item[0] == case]
    for name, question, texts, expected in cases[: settings.ai_daily_call_limit]:
        payload = {
            "query": question,
            "sources": [{"number": index, "content": text} for index, text in enumerate(texts, 1)],
        }
        prompt = knowledge_ai.PROMPTS[knowledge_ai.ANSWER]
        reserved = len(json.dumps(payload, ensure_ascii=False).encode()) + 2048 + 384
        if used + reserved > settings.ai_daily_token_limit:
            break
        used += reserved
        start = perf_counter()
        entry = {"case": name, "expected_answer": expected}
        try:
            reply = ai_breakdown.call_provider(settings, payload, prompt=prompt)
            entry["usage"] = reply.usage
            answer = knowledge_ai.decode(knowledge_ai.ANSWER, reply.content, payload)
            cited = sorted({claim.source for claim in answer.claims})
            entry.update(
                cited=cited,
                claims=[claim.model_dump() for claim in answer.claims],
                **answer_checks(name, expected, answer.claims),
            )
        except Exception as exc:
            # 只保存错误类型/状态，不记录响应正文、请求凭据或地址。
            entry.update(passed=False, error=type(exc).__name__)
            response = getattr(exc, "response", None)
            if response is not None:
                entry["http_status"] = response.status_code
        entry["elapsed_ms"] = round((perf_counter() - start) * 1000)
        report.append(entry)
        if "error" in entry:
            break
    return {"model": settings.ai_model, "cases": report}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="向已配置模型发送固定测试资料")
    parser.add_argument("--case", choices=[item[0] for item in CASES])
    parser.add_argument("--reports", nargs="+", type=UUID, help="汇总本机工作空间内已保存的评估 ID")
    args = parser.parse_args()
    output = {"ranking_fixture": ranking_report()}
    if args.live:
        output["live"] = live_report(args.case)
    if args.reports:
        from sqlalchemy import select

        from app.config import get_settings
        from app.db import BackgroundSession
        from app.models import Membership
        from app.models.v0 import Evaluation

        with BackgroundSession() as session:
            rows = list(
                session.scalars(
                    select(Evaluation)
                    .join(Membership, Membership.workspace_id == Evaluation.workspace_id)
                    .where(
                        Membership.user_id == get_settings().local_user_id,
                        Evaluation.id.in_(args.reports),
                    )
                )
            )
        if len(rows) != len(args.reports) or any("metrics" not in row.report for row in rows):
            parser.error("请选择互不重复且可访问的检索评估报告")
        keys = {(row.workspace_id, row.cases[0]["search_run_id"]) for row in rows}
        if len(keys) != len(rows) or len({row.workspace_id for row in rows}) != 1:
            parser.error("请选择同一工作空间中不同查询的报告")
        try:
            output["summary"] = summarize([row.report for row in rows])
        except ValueError as exc:
            parser.error(str(exc))
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
