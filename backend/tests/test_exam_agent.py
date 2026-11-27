import json

import pytest

from app.services import exam_agent
from app.services.ai_breakdown import AISettings, ProviderReply

SETTINGS = AISettings(
    _env_file=None,
    ai_base_url="https://model.example/v1",
    ai_model="test",
    ai_api_key="secret",
)


def snapshot(weekly_hours=5):
    return {
        "plan": {
            "ref": "plan",
            "title": "系统架构设计师",
            "target_date": "2027-03-31",
            "weekly_hours": weekly_hours,
            "goal": "通过考试并能在项目中解释质量属性取舍",
            "summary": "先补质量属性，再做案例",
            "skills": [],
            "stages": [],
            "completed_tasks": 0,
            "ratings": {},
        },
        "weak": [{"ref": "weak:1", "text": "质量属性 · 可用性与性能的取舍"}],
        "mock": [{"ref": "mock:1", "correct": 3, "total": 6, "weak": ["质量属性"], "by_topic": {}}],
        "chunks": [
            {
                "ref": "source:1",
                "filename": "架构教材.md",
                "text": "质量属性包括性能、可用性、安全性和可修改性。",
            }
        ],
    }


def plan_json(evidence=None, weekly_hours=5, day_minutes=None):
    evidence = evidence or ["weak:1"]
    minutes = day_minutes or min(30, weekly_hours * 60 // 7)
    days = [
        {
            "day": index,
            "focus": f"第 {index} 天：质量属性",
            "minutes": minutes,
            "tasks": [
                {
                    "title": "复述并举例",
                    "minutes": max(5, minutes - 10),
                    "acceptance": "不看资料说出三个属性及取舍",
                }
            ],
            "practice": "做一道案例题并自评",
            "evidence": evidence,
        }
        for index in range(1, 8)
    ]
    return json.dumps(
        {"summary": "先补质量属性", "days": days, "risks": ["时间紧"], "next_check": "第 7 天复测"},
        ensure_ascii=False,
    )


def reply(content="", calls=None, finish="stop"):
    return ProviderReply(
        content,
        {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        "req-1",
        finish,
        calls,
    )


def tool_call(name="read_weak_points", args="{}", call_id="call-1"):
    return [{"id": call_id, "type": "function", "function": {"name": name, "arguments": args}}]


def test_dynamic_agent_reads_one_tool_then_writes_seven_days(monkeypatch):
    replies = [
        reply("", tool_call(), "tool_calls"),
        reply(plan_json(), None, "stop"),
    ]

    def fake(*args, **kwargs):
        return replies.pop(0)

    monkeypatch.setattr(exam_agent.provider, "call_provider", fake)
    trace = []
    outcome = exam_agent.execute(
        SETTINGS,
        exam_agent.PROMPT,
        {"mode": "dynamic", "snapshot": snapshot(), "plan_id": "p1"},
        trace,
    )
    assert len(outcome.result.days) == 7
    assert outcome.loop["model_calls"] == 2
    assert outcome.loop["tool_calls"] == 1
    assert outcome.loop["reason"] == "model_finished"
    assert outcome.loop["visible_refs"] == ["plan", "weak:1"]
    assert any(step["type"] == "tool" and step["name"] == "read_weak_points" for step in trace)


def test_multi_agent_runs_review_and_planner(monkeypatch):
    replies = [
        reply("", tool_call(), "tool_calls"),
        reply(plan_json(), None, "stop"),
        reply('{"notes":"补充证据即可"}', None, "stop"),
        reply(plan_json(), None, "stop"),
    ]

    def fake(*args, **kwargs):
        return replies.pop(0)

    monkeypatch.setattr(exam_agent.provider, "call_provider", fake)
    trace = []
    outcome = exam_agent.execute(
        SETTINGS,
        exam_agent.PROMPT,
        {"mode": "team", "snapshot": snapshot(), "plan_id": "p1"},
        trace,
    )
    assert outcome.loop["reason"] == "team_handoff"
    assert outcome.loop["model_calls"] == 4
    roles = [step["name"] for step in trace if step["type"] == "model"]
    assert roles == ["analyst", "analyst", "reviewer", "planner"]


def test_unknown_evidence_is_rejected(monkeypatch):
    replies = [
        reply("", tool_call(), "tool_calls"),
        reply(plan_json(["source:9"]), None, "stop"),
    ]

    def fake(*args, **kwargs):
        return replies.pop(0)

    monkeypatch.setattr(exam_agent.provider, "call_provider", fake)
    with pytest.raises(ValueError, match="evidence"):
        exam_agent.execute(
            SETTINGS,
            exam_agent.PROMPT,
            {"mode": "dynamic", "snapshot": snapshot(), "plan_id": "p1"},
            [],
        )


def test_weekly_budget_is_rejected(monkeypatch):
    replies = [
        reply("", tool_call(), "tool_calls"),
        reply(plan_json(weekly_hours=1, day_minutes=30), None, "stop"),
    ]

    def fake(*args, **kwargs):
        return replies.pop(0)

    monkeypatch.setattr(exam_agent.provider, "call_provider", fake)
    with pytest.raises(ValueError, match="weekly"):
        exam_agent.execute(
            SETTINGS,
            exam_agent.PROMPT,
            {"mode": "dynamic", "snapshot": snapshot(weekly_hours=1), "plan_id": "p1"},
            [],
        )


def test_tool_arguments_are_validated(monkeypatch):
    replies = [
        reply("", tool_call("read_exam_plan", '{"workspace_id":"other"}'), "tool_calls"),
    ]

    def fake(*args, **kwargs):
        return replies.pop(0)

    monkeypatch.setattr(exam_agent.provider, "call_provider", fake)
    with pytest.raises(ValueError, match="arguments"):
        exam_agent.execute(
            SETTINGS,
            exam_agent.PROMPT,
            {"mode": "single", "snapshot": snapshot(), "plan_id": "p1"},
            [],
        )
