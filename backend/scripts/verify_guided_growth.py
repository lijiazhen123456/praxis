"""One explicit local smoke test; creates a labeled plan and calls paid models."""

import json
import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx

from app.config import get_settings


def main():
    settings = get_settings()
    headers = {"Authorization": "Bearer " + settings.local_access_token.get_secret_value()}
    with httpx.Client(
        base_url="http://127.0.0.1:8000/api/v1", headers=headers, timeout=60
    ) as client:
        me = client.get("/me")
        me.raise_for_status()
        workspace = me.json()["workspaces"][0]["id"]
        base = f"/workspaces/{workspace}"
        response = client.post(
            base + "/learning-plans",
            json={
                "kind": "career",
                "title": "[验收示例] PostgreSQL 查询分析能力",
                "weekly_hours": 3,
                "target_date": str((datetime.now(UTC) + timedelta(days=60)).date()),
                "profile": {
                    "goal": "能解释连接查询和索引取舍，完成可复现的查询实验。",
                    "baseline": "了解基本 SELECT。",
                    "wizard_step": 3,
                },
            },
        )
        response.raise_for_status()
        plan = response.json()
        content = (
            "培养计划：先学习 SQL 连接查询，再使用 EXPLAIN 比较索引，记录实验条件和结果。".encode()
        )
        response = client.post(
            base + f"/learning-plans/{plan['id']}/sources",
            data={"expected_version": plan["version"]},
            files={"file": ("training-plan.txt", content, "text/plain")},
        )
        response.raise_for_status()
        plan = response.json()
        source = plan["sources"][0]
        original = client.get(
            base + f"/learning-plans/{plan['id']}/sources/{source['id']}/download"
        )
        original.raise_for_status()
        assert original.content == content
        response = client.post(
            base + f"/learning-plans/{plan['id']}/generate",
            json={
                "request_id": str(uuid4()),
                "expected_version": plan["version"],
                "allow_external": True,
            },
        )
        response.raise_for_status()
        run = response.json()
        for _ in range(120):
            result = client.get(base + f"/learning-plans/{plan['id']}/runs")
            result.raise_for_status()
            run = result.json()[0]
            if run["status"] not in {"queued", "running"}:
                break
            time.sleep(1)
        print(
            json.dumps(
                {"plan_id": plan["id"], "original_verified": True, "generation": run["status"]}
            )
        )
        assert run["status"] == "ready", run.get("error_message")
        response = client.post(
            base + f"/learning-plans/{plan['id']}/confirm",
            json={
                "expected_version": plan["version"],
                "run_id": run["id"],
                "curriculum": run["result"],
            },
        )
        response.raise_for_status()
        plan = response.json()
        response = client.put(
            base + f"/learning-plans/{plan['id']}/progress",
            json={
                "expected_version": plan["version"],
                "done": ["0-0"],
                "notes": {"stage-0": "验收示例：原件、生成与保存链路已核对。"},
                "ratings": {},
            },
        )
        response.raise_for_status()
        conversation_id = str(uuid4())
        history = []
        statuses = []
        questions = [
            "请先调用只读工具查看我的成长计划，找到 PostgreSQL 查询分析能力计划，"
            "简短说明下一步学习什么。",
            "结合刚才的回答，这一步应该怎样验收？简短回答，不必重复读工具。",
        ]
        for question in questions:
            response = client.post(
                base + "/ai/chat",
                json={
                    "request_id": str(uuid4()),
                    "conversation_id": conversation_id,
                    "mode": "agent",
                    "allow_external": True,
                    "messages": [*history, {"role": "user", "content": question}],
                },
            )
            response.raise_for_status()
            chat = response.json()
            for _ in range(120):
                result = client.get(base + f"/ai/chat/{chat['id']}")
                result.raise_for_status()
                chat = result.json()
                if chat["status"] not in {"queued", "running"}:
                    break
                time.sleep(1)
            assert chat["status"] == "ready", chat.get("error_message")
            statuses.append(
                {"status": chat["status"], "tool_steps": len(chat["result"].get("steps", []))}
            )
            history.extend(
                [
                    {"role": "user", "content": question},
                    {"role": "assistant", "content": chat["result"]["content"][:6000]},
                ]
            )
        restored = client.get(base + f"/ai/chat-conversations/{conversation_id}")
        restored.raise_for_status()
        assert len(restored.json()["history"]) == 2
        print(
            json.dumps(
                {
                    "plan_status": "active",
                    "progress_saved": True,
                    "agent_turns": statuses,
                    "conversation_restored": True,
                },
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
