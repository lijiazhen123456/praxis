"""真实评估走应用账本与预算；CI使用Mock回归，不自动付费调用。"""

import argparse
import hashlib
import json
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import select

from app.config import get_settings
from app.db import BackgroundSession
from app.errors import AppError
from app.models import Membership
from app.models.ai import AIRun
from app.schemas.ai import GenerateRunRequest, GenerationInput
from app.services import ai_breakdown as provider
from app.services import ai_runs

ROOT = Path(__file__).resolve().parents[1]


def evaluate_case(workspace_id, user_id, case):
    report = {
        "case_id": case["id"],
        "status": "failed",
        "checks": {},
        "error": None,
        "result": None,
        "manual_review": {
            "matches_goal": None,
            "fits_background": None,
            "acceptance_is_verifiable": None,
            "notes": "",
        },
    }
    started = time.perf_counter()
    try:
        request = GenerateRunRequest(
            request_id=uuid4(),
            allow_external=True,
            **{key: value for key, value in case.items() if key != "id"},
        )
        with BackgroundSession.begin() as session:
            run = ai_runs.enqueue(session, workspace_id, user_id, request)
            run_id = run.id
        report["run_id"] = str(run_id)
        # 即使未启动常驻worker，CLI也只处理自己这一次运行。
        ai_runs.worker_once(BackgroundSession, run_id=run_id)
        deadline = time.monotonic() + 90
        while True:
            with BackgroundSession() as session:
                run = session.get(AIRun, run_id)
                state = ai_runs.public_run(run)
            if state["status"] not in {"queued", "running"} or time.monotonic() >= deadline:
                break
            time.sleep(1)
        report.update(
            {
                "usage": state["usage"],
                "model": state["model"],
                "pricing": state["pricing"],
                "estimated_cost": state["estimated_cost"],
                "prompt_version": state["prompt_version"],
                "prompt_sha256": state["prompt_hash"],
                "error": state["error_message"],
                "run_status": state["status"],
            }
        )
        if state["status"] == "ready":
            result = provider.BreakdownResult.model_validate(state["result"])
            data = GenerationInput(**state["input"])
            report["checks"] = {
                "generation_and_confirmation_schema_valid": True,
                **provider.quality_checks(result, data),
            }
            report["total_minutes"] = sum(item.estimate_minutes for item in result.tasks)
            report["budget_minutes"] = data.weekly_hours * 60 * data.weeks
            report["result"] = result.model_dump(mode="json")
            report["status"] = "passed" if all(report["checks"].values()) else "failed"
    except AppError as exc:
        report["error"] = exc.message
    report["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    return report


def summarize(reports):
    timings = sorted(report["elapsed_seconds"] for report in reports)
    groups = {}
    for report in reports:
        groups.setdefault(report["case_id"], []).append(report)
    return {
        "total": len(reports),
        "passed": sum(r["status"] == "passed" for r in reports),
        "automatic_pass_rate": sum(r["status"] == "passed" for r in reports) / len(reports),
        "latency_median_seconds": statistics.median(timings),
        "latency_max_seconds": max(timings),
        "per_case": {
            key: {
                "runs": len(items),
                "passed": sum(item["status"] == "passed" for item in items),
                "all_runs_passed": all(item["status"] == "passed" for item in items),
            }
            for key, items in groups.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description="真实评估将调用模型并消耗应用预算")
    parser.add_argument("--case", help="用例ID；省略则执行全部")
    parser.add_argument("--repeat", type=int, default=1, help="每个用例重复次数，1到5")
    parser.add_argument("--workspace", type=UUID, help="多个空间时必须指定")
    parser.add_argument("--compare", type=Path, help="与已有报告对比（相同用例集才可直接比较）")
    args = parser.parse_args()
    if not 1 <= args.repeat <= 5:
        parser.error("repeat必须在1到5之间")
    raw = (ROOT / "evaluations/goal_breakdown_cases.json").read_bytes()
    cases = json.loads(raw)
    if args.case:
        cases = [case for case in cases if case["id"] == args.case]
    if not cases:
        parser.error("没有匹配的用例")
    user_id = get_settings().local_user_id
    with BackgroundSession() as session:
        spaces = list(
            session.scalars(select(Membership.workspace_id).where(Membership.user_id == user_id))
        )
    workspace = args.workspace or (spaces[0] if len(spaces) == 1 else None)
    if workspace not in spaces:
        parser.error("请配置LOCAL_USER_ID，并通过--workspace选择该用户的空间")
    print(f"将真实调用模型 {len(cases) * args.repeat} 次，受当前空间每日预算约束。")
    reports = []
    for case in cases:
        for attempt in range(1, args.repeat + 1):
            print(f"正在评估：{case['id']} 第{attempt}次", flush=True)
            report = evaluate_case(workspace, user_id, case)
            report["attempt"] = attempt
            reports.append(report)
            print(f"结果：{report['status']}；{report['error'] or '自动检查通过'}", flush=True)
    now = datetime.now(UTC)
    result = {
        "created_at": now.isoformat(),
        "prompt_version": provider.PROMPT_VERSION,
        "prompt_sha256": provider.PROMPT_HASH,
        "cases_sha256": hashlib.sha256(raw).hexdigest(),
        "executed_case_ids": [case["id"] for case in cases],
        "repeat": args.repeat,
        **summarize(reports),
        "reports": reports,
    }
    if args.compare:
        baseline = json.loads(args.compare.read_text(encoding="utf-8"))
        comparable = (
            baseline.get("executed_case_ids") == result["executed_case_ids"]
            and baseline.get("cases_sha256") == result["cases_sha256"]
            and baseline.get("repeat", 1) == args.repeat
        )
        result["comparison"] = {
            "same_cases_and_repeat": comparable,
            "pass_rate_delta": result["automatic_pass_rate"] - baseline["automatic_pass_rate"]
            if comparable
            else None,
            "note": "仅比较自动规则通过率，不能替代人工语义评价",
        }
    folder = ROOT / "var/ai-evaluations"
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / (now.strftime("%Y%m%dT%H%M%S%fZ") + ".json")
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"通过 {result['passed']}/{result['total']}；报告：{output}")
    return 0 if result["passed"] == result["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
