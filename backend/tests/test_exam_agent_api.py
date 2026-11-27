import json
from uuid import UUID, uuid4

from test_learning_plans import CURRICULUM, Factory, create

from app.services import ai_runs, exam_agent
from app.services.ai_breakdown import AISettings, ProviderReply

HEADERS = {"Authorization": "Bearer test-token"}


def reply(content="", calls=None, finish="stop"):
    return ProviderReply(
        content,
        {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        "req-1",
        finish,
        calls,
    )


def test_sprint_agent_endpoint_runs_through_worker(api, monkeypatch):
    client, session, _, _ = api
    plans, plan = create(api, kind="exam", title="系统架构设计师")
    active = client.post(
        plans + f"/{plan['id']}/confirm",
        headers=HEADERS,
        json={"expected_version": plan["version"], "curriculum": CURRICULUM},
    ).json()
    settings = AISettings(
        _env_file=None,
        ai_base_url="https://model.example/v1",
        ai_model="test",
        ai_api_key="secret",
    )
    monkeypatch.setattr(ai_runs, "settings_for_ai", lambda: settings)
    days = [
        {
            "day": index,
            "focus": "需求澄清",
            "minutes": 30,
            "tasks": [{"title": "复述并举例", "minutes": 20, "acceptance": "能说出三个问题"}],
            "practice": "做一道练习",
            "evidence": ["plan"],
        }
        for index in range(1, 8)
    ]
    content = json.dumps(
        {"summary": "先补需求澄清", "days": days, "risks": [], "next_check": "第 7 天复测"},
        ensure_ascii=False,
    )
    replies = [
        reply(
            "",
            [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {
                        "name": "read_exam_plan",
                        "arguments": "{}",
                    },
                }
            ],
            "tool_calls",
        ),
        reply(content, None, "stop"),
    ]

    def fake(*args, **kwargs):
        return replies.pop(0)

    monkeypatch.setattr(exam_agent.provider, "call_provider", fake)
    started = client.post(
        plans + f"/{active['id']}/sprint-agent",
        headers=HEADERS,
        json={"mode": "dynamic", "request_id": str(uuid4()), "allow_external": True},
    )
    assert started.status_code == 202, started.text
    run_id = started.json()["id"]
    ai_runs.worker_once(Factory(session), UUID(run_id))
    result = client.get(plans + f"/{active['id']}/sprint-agent/{run_id}", headers=HEADERS)
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["status"] == "ready"
    history = client.get(plans + f"/{active['id']}/sprint-agent", headers=HEADERS)
    assert history.status_code == 200
    assert [item["id"] for item in history.json()] == [run_id]
    assert len(body["result"]["days"]) == 7
    assert body["loop"]["mode"] == "dynamic"
    assert body["loop"]["tool_calls"] == 1
    assert body["trace"][0]["type"] == "model"
