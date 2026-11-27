"""Run two paid-model rounds against a disposable, labeled local plan."""

import json
import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx

from app.config import get_settings


def main():
    settings = get_settings()
    headers = {"Authorization": f"Bearer {settings.local_access_token.get_secret_value()}"}
    with httpx.Client(
        base_url="http://127.0.0.1:8000/api/v1", headers=headers, timeout=60
    ) as client:

        def call(method, path, body=None):
            response = client.request(method, path, json=body)
            if response.is_error:
                raise RuntimeError(f"{method} {path}: {response.status_code} {response.text[:300]}")
            return response.json() if response.content else None

        workspace = call("GET", "/me")["workspaces"][0]["id"]
        base = f"/workspaces/{workspace}/learning-plans"
        plan = call(
            "POST",
            base,
            {
                "kind": "exam",
                "title": "[验收] 数据库事务滚动训练",
                "target_date": str(datetime.now(UTC).date() + timedelta(days=60)),
                "weekly_hours": 4,
                "profile": {"goal": "分辨脏读、不可重复读和幻读"},
            },
        )
        path = f"{base}/{plan['id']}"
        questions = [
            {
                "knowledge_point": name,
                "module": "事务隔离",
                "question": title,
                "reference": answer,
                "study_material": answer,
            }
            for name, title, answer in [
                ("脏读", "读取另一事务尚未提交的数据是什么？", "脏读：读取未提交数据。"),
                (
                    "不可重复读",
                    "重复读取同一行得到不同结果是什么？",
                    "不可重复读：同一行的值发生变化。",
                ),
                (
                    "幻读",
                    "重查一个范围出现新的符合条件行是什么？",
                    "幻读：结果集合出现新增或消失的行。",
                ),
            ]
        ]
        plan = call(
            "POST",
            path + "/confirm",
            {
                "expected_version": plan["version"],
                "curriculum": {
                    "summary": "事务隔离复测",
                    "skills": [{"name": "事务隔离", "criterion": "解释读异常"}],
                    "stages": [
                        {
                            "title": "隔离级别",
                            "objective": "识别事务读异常",
                            "tasks": [
                                {"title": "识别读异常", "minutes": 30, "acceptance": "辨认读异常"}
                            ],
                            "questions": questions,
                        }
                    ],
                },
            },
        )
        seen = {question["question"] for question in questions}
        for round_no in (1, 2):
            started = call("POST", path + "/exam", {"mode": "mock", "minutes": 5})
            attempt = started["attempt"]
            assert all("correct" not in item for item in attempt["items"])
            stored = call("PUT", f"{path}/exam/{attempt['id']}", {"item": 0, "option": 0})
            assert stored["attempt"]["answers"] == {"0": 0}
            assert call("GET", path + "/exam")["attempt"]["answers"] == {"0": 0}
            result = call("POST", f"{path}/exam/{attempt['id']}/submit")
            weak = set(result["history"][0]["weak"])
            assert weak
            run = call(
                "POST",
                path + "/generate",
                {
                    "request_id": str(uuid4()),
                    "expected_version": plan["version"],
                    "allow_external": True,
                    "stage_index": 0,
                    "instruction": "只输出一个阶段，围绕最近模考的薄弱考点出至少3道短的新题，至"
                    "少两个不同参考答案。"
                    "每题填写 knowledge_point 并严格沿用对应弱项的名称，写一个具体例子。不要复"
                    "用相同题干。",
                },
            )
            for _ in range(240):
                run = next(item for item in call("GET", path + "/runs") if item["id"] == run["id"])
                if run["status"] not in {"queued", "running"}:
                    break
                time.sleep(1)
            assert run["status"] == "ready", run.get("error_message")
            items = run["result"]["stages"][0]["questions"]
            new_questions = {item["question"] for item in items}
            coverage = sorted(weak & {item.get("knowledge_point") for item in items})
            repeats = sorted(seen & new_questions)
            print(
                json.dumps(
                    {
                        "round": round_no,
                        "model": run["model"],
                        "weak": sorted(weak),
                        "covered": coverage,
                        "questions": len(items),
                        "exact_repeats": repeats,
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )
            assert coverage and not repeats and all(item["study_material"] for item in items)
            seen |= new_questions
            plan = call(
                "POST",
                path + "/stages/0/confirm",
                {
                    "expected_version": plan["version"],
                    "run_id": run["id"],
                    "curriculum": run["result"],
                },
            )
        assert len(call("GET", path + "/exam")["history"]) == 2
        assert call("GET", base + "/study-library?q=脏读")
        call("DELETE", path + f"?expected_version={plan['version']}")
        print("two rounds saved; retired the verification plan", flush=True)


if __name__ == "__main__":
    main()
