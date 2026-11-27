import json
from contextlib import contextmanager
from datetime import date
from uuid import UUID, uuid4

import httpx
import pytest

from app.models import Goal
from app.models.v0 import GoalSkill, Review, WeeklyPlan
from app.services import agent_workflow, ai_breakdown, ai_runs, business_ai

HEADERS = {"Authorization": "Bearer test-token"}


@pytest.mark.parametrize("mode", ["plan", "review", "skill", "agent", "tool", "dynamic", "team"])
def test_business_ai_runs_with_workspace_sources(api, monkeypatch, mode):
    client, session, owner, other = api
    workspace = owner.workspace_id
    week = date(2026, 11, 9)
    goal = Goal(workspace_id=workspace, title="学习接口")
    session.add(goal)
    session.flush()
    review = Review(
        workspace_id=workspace,
        week_start=week,
        timezone="Asia/Shanghai",
        revision=1,
        snapshot={"actual_minutes": 30, "accepted_count": 1},
    )
    session.add_all(
        [
            review,
            WeeklyPlan(
                workspace_id=workspace,
                week_start=week,
                timezone="Asia/Shanghai",
                budget_minutes=120,
                capacity_minutes=90,
                draft={"used_minutes": 30},
            ),
            GoalSkill(workspace_id=workspace, goal_id=goal.id, skill_code="C04", target_level=2),
        ]
    )
    session.commit()
    settings = ai_breakdown.AISettings(
        _env_file=None,
        ai_base_url="https://model.example/v1",
        ai_model="mock",
        ai_api_key="mock",
        ai_daily_cost_limit=None,
    )
    monkeypatch.setattr(ai_runs, "settings_for_ai", lambda: settings)
    url = f"/v1/workspaces/{workspace}/ai/business-runs"
    body = {"mode": mode, "request_id": str(uuid4()), "allow_external": False}
    if mode == "skill":
        body["goal_id"] = str(goal.id)
    assert client.post(url, headers=HEADERS, json=body).status_code == 422
    body["allow_external"] = True
    response = client.post(url, headers=HEADERS, json=body)
    assert response.status_code == 202, response.text
    queued = response.json()
    assert client.post(url, headers=HEADERS, json=body).json()["id"] == queued["id"]
    assert queued["status"] == "queued"
    assert len(queued["tools"]) == (
        0 if mode in agent_workflow.MAX_CALLS else 2 if mode == "agent" else 1
    )
    if mode in agent_workflow.MAX_CALLS:
        assert ai_runs.usage_today(session, workspace)["calls"] == agent_workflow.MAX_CALLS[mode]

    class Factory:
        @contextmanager
        def begin(self):
            with session.begin_nested():
                yield session

    def provider(settings, payload, *, prompt=None, messages=None, tools=None, tool_choice=None):
        usage = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
        if mode in agent_workflow.MAX_CALLS:
            if tools and len(messages) == 2:
                return tool_reply("read_latest_plan", "first", usage)
            if tools and len(messages) == 4 and mode != "tool":
                assert json.loads(messages[-1]["content"])[0]["number"] == 1
                return tool_reply("read_latest_review", "second", usage)
            if tools:
                assert tool_choice == "none"
            if not tools and mode == "team" and "复核员" in messages[0]["content"]:
                return ai_breakdown.ProviderReply('{"notes":"确认计划与实际用时"}', usage, None)
        else:
            assert payload["sources"][0]["number"] == 1
            assert "id" not in payload["sources"][0]
        ratings = (
            [{"skill_code": "C04", "level": 0, "reason": "缺少证据", "sources": [1]}]
            if mode == "skill"
            else []
        )
        return ai_breakdown.ProviderReply(
            json.dumps(
                {
                    "summary": "学习进度",
                    "actions": [{"text": "记录验收结果", "sources": [1]}],
                    "ratings": ratings,
                }
            ),
            usage,
            None,
        )

    monkeypatch.setattr(ai_breakdown, "call_provider", provider)
    assert ai_runs.worker_once(Factory(), UUID(queued["id"]))
    detail_url = f"{url}/{queued['id']}"
    ready = client.get(detail_url, headers=HEADERS).json()
    assert ready["status"] == "ready", ready
    assert ready["result"]["actions"][0]["sources"] == [1]
    metrics = client.get(f"/v1/workspaces/{workspace}/ai/job-metrics", headers=HEADERS)
    assert metrics.status_code == 200, metrics.text
    assert metrics.json()["queues"]["chat"] == {"ready": 1}
    assert metrics.json()["chat_reported_tokens"] == agent_workflow.MAX_CALLS.get(mode, 1) * 15
    if mode in agent_workflow.MAX_CALLS:
        calls = agent_workflow.MAX_CALLS[mode]
        assert ready["usage"]["total_tokens"] == calls * 15
        assert ai_runs.usage_today(session, workspace)["calls"] == calls
        names = [step["name"] for step in ready["trace"]]
        assert names.count("read_latest_plan") == 1
        assert ("read_latest_review" in names) == (mode != "tool")
        if mode == "team":
            assert names[-2:] == ["reviewer", "editor"]
        loop = ready["loop"]
        assert loop["contract"] == "praxis-agent-loop-v1"
        assert loop["reason"] == ("team_handoff" if mode == "team" else "tool_steps_exhausted")
        assert (
            loop["model_calls"]
            == calls
            == len([step for step in ready["trace"] if step["type"] == "model"])
        )
        assert loop["tool_calls"] == agent_workflow.MAX_TOOL_STEPS[mode]
        assert loop["budget_model_calls"] == calls
        assert loop["truncated"] is False
    assert client.get(f"/v1/workspaces/{workspace}/ai/runs", headers=HEADERS).json()["total"] == 0
    assert (
        client.get(
            detail_url.replace(str(workspace), str(other.workspace_id)), headers=HEADERS
        ).status_code
        == 404
    )
    if mode == "review":
        assert review.status == "draft"
        assert client.post(detail_url + "/confirm-review", headers=HEADERS).status_code == 200
        assert client.post(detail_url + "/confirm-review", headers=HEADERS).status_code == 409
    else:
        assert client.post(detail_url + "/confirm-review", headers=HEADERS).status_code == 422


def test_skill_rating_requires_evidence_and_known_source():
    stored = {"mode": "skill", "sources": [{"kind": "skill", "code": "C04"}]}
    content = {
        "summary": "评级",
        "actions": [],
        "ratings": [
            {"skill_code": "C04", "level": 2, "reason": "依据不足", "sources": [1]},
        ],
    }
    with pytest.raises(ValueError, match="accepted evidence"):
        business_ai.decode(json.dumps(content), stored)
    content["ratings"][0]["sources"] = [2]
    with pytest.raises(ValueError, match="unknown business source"):
        business_ai.decode(json.dumps(content), stored)


def tool_reply(name, call_id, usage=None, arguments="{}"):
    return ai_breakdown.ProviderReply(
        "",
        usage,
        None,
        tool_calls=[
            {
                "id": call_id,
                "type": "function",
                "function": {"name": name, "arguments": arguments},
            }
        ],
    )


def test_dynamic_workflow_can_stop_after_first_tool(monkeypatch):
    content = '{"summary":"容量足够","actions":[],"ratings":[]}'
    replies = iter(
        [tool_reply("read_latest_plan", "one"), ai_breakdown.ProviderReply(content, None, None)]
    )
    monkeypatch.setattr(ai_breakdown, "call_provider", lambda *args, **kwargs: next(replies))
    trace = []
    stored = {
        "mode": "dynamic",
        "payload": {
            "focus": "查计划",
            "sources": [{"kind": "plan", "number": 1}, {"kind": "review", "number": 2}],
        },
    }
    outcome = agent_workflow.execute(None, "test", stored, trace)
    assert outcome.reply.content == content and outcome.visible == {1}
    assert [step["name"] for step in trace] == ["analyst", "read_latest_plan", "analyst"]
    # 步数没用完就给出答复，属于模型提前结束，不与预算强制收尾混为一谈。
    assert outcome.termination == "model_finished"
    assert (outcome.model_calls, outcome.tool_calls) == (2, 1)
    assert [step["decision"] for step in trace if step["type"] == "model"] == [
        "tool_call",
        "answer",
    ]
    summary = agent_workflow.summary(outcome, "dynamic")
    assert summary["reason"] == "model_finished"
    assert summary["budget_model_calls"] == 3 and summary["budget_tool_steps"] == 2
    assert summary["truncated"] is False


def test_tool_mode_reports_budget_forced_termination(monkeypatch):
    content = '{"summary":"容量足够","actions":[],"ratings":[]}'
    replies = iter(
        [
            tool_reply("read_latest_plan", "one"),
            ai_breakdown.ProviderReply(content, None, None, finish_reason="stop"),
        ]
    )
    monkeypatch.setattr(ai_breakdown, "call_provider", lambda *args, **kwargs: next(replies))
    stored = {
        "mode": "tool",
        "payload": {
            "focus": "查计划",
            "sources": [{"kind": "plan", "number": 1}],
        },
    }
    outcome = agent_workflow.execute(None, "test", stored, [])
    assert outcome.termination == "tool_steps_exhausted"
    assert outcome.visible == {1}
    assert (
        agent_workflow.summary(outcome, "tool")["detail"]
        == agent_workflow.TERMINATIONS["tool_steps_exhausted"]
    )


def test_loop_budget_is_derived_from_tool_steps():
    assert agent_workflow.MAX_CALLS == {"tool": 2, "dynamic": 3, "team": 5}
    for mode, steps in agent_workflow.MAX_TOOL_STEPS.items():
        handoff = agent_workflow.HANDOFF_CALLS if mode == "team" else 0
        assert agent_workflow.MAX_CALLS[mode] == steps + 1 + handoff


@pytest.mark.parametrize("mode", ["dynamic", "team"])
def test_loop_rejects_repeated_tool(monkeypatch, mode):
    replies = iter([tool_reply("read_latest_plan", "one"), tool_reply("read_latest_plan", "two")])
    monkeypatch.setattr(ai_breakdown, "call_provider", lambda *args, **kwargs: next(replies))
    stored = {
        "mode": mode,
        "payload": {
            "focus": "查计划",
            "sources": [{"kind": "plan", "number": 1}, {"kind": "review", "number": 2}],
        },
    }
    with pytest.raises(agent_workflow.WorkflowError, match="unknown or repeated tool"):
        agent_workflow.execute(None, "test", stored, [])


def test_forced_final_step_still_rejects_tool_call(monkeypatch):
    # tool_choice=none 只是请求；供应商仍返回工具调用时按步数上限拒绝，不进入第二次执行。
    replies = iter(
        [
            tool_reply("read_latest_plan", "one"),
            tool_reply("read_latest_review", "two"),
        ]
    )
    monkeypatch.setattr(ai_breakdown, "call_provider", lambda *args, **kwargs: next(replies))
    stored = {
        "mode": "tool",
        "payload": {
            "focus": "查计划",
            "sources": [{"kind": "plan", "number": 1}, {"kind": "review", "number": 2}],
        },
    }
    with pytest.raises(agent_workflow.WorkflowError, match="tool step limit"):
        agent_workflow.execute(None, "test", stored, [])


def test_team_mode_reports_handoff_and_aggregated_usage(monkeypatch):
    usage = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
    draft = '{"summary":"草稿","actions":[],"ratings":[]}'

    def respond(settings, data, *, prompt=None, messages=None, tools=None, tool_choice=None):
        if tools and len(messages) == 2:
            return tool_reply("read_latest_plan", "one", usage)
        if tools:
            return ai_breakdown.ProviderReply(draft, usage, None)
        if "复核员" in messages[0]["content"]:
            return ai_breakdown.ProviderReply('{"notes":"确认"}', usage, None)
        return ai_breakdown.ProviderReply(draft, usage, None)

    monkeypatch.setattr(ai_breakdown, "call_provider", respond)
    stored = {
        "mode": "team",
        "payload": {
            "focus": "对照计划与复盘",
            "sources": [{"kind": "plan", "number": 1}],
        },
    }
    trace = []
    outcome = agent_workflow.execute(None, "test", stored, trace)
    assert outcome.termination == "team_handoff"
    # 分析员只查一次就收尾，因此复用 4 次调用而不是 5 次；终止原因取最后一段移交。
    assert (outcome.model_calls, outcome.tool_calls) == (4, 1)
    assert outcome.reply.usage["total_tokens"] == 4 * 15
    assert [step["name"] for step in trace][-2:] == ["reviewer", "editor"]


def test_loop_rejects_input_over_byte_budget(monkeypatch):
    monkeypatch.setattr(
        ai_breakdown,
        "call_provider",
        lambda *args, **kwargs: pytest.fail("provider must not be called"),
    )
    stored = {"mode": "dynamic", "payload": {"focus": "查计划", "sources": []}}
    with pytest.raises(agent_workflow.WorkflowError, match="exceeds reserved limit"):
        agent_workflow.execute(None, "系" * agent_workflow.MAX_INPUT_BYTES, stored, [])


def test_unknown_agent_mode_is_rejected():
    with pytest.raises(agent_workflow.WorkflowError, match="unknown agent mode"):
        agent_workflow.execute(
            None, "test", {"mode": "plan", "payload": {"focus": "", "sources": []}}, []
        )


@pytest.mark.parametrize(
    ("name", "args"), [("delete_task", "{}"), ("read_latest_plan", '{"workspace_id":"other"}')]
)
def test_tool_contract_rejects_unknown_tools_and_arguments(name, args):
    with pytest.raises(agent_workflow.WorkflowError):
        agent_workflow.checked_tool_call(tool_reply(name, "one", arguments=args).tool_calls, set())


def test_provider_accepts_null_content_in_tool_call_response():
    settings = ai_breakdown.AISettings(
        _env_file=None,
        ai_base_url="https://model.example/v1",
        ai_model="mock",
        ai_api_key="mock",
    )

    def respond(request):
        payload = json.loads(request.content)
        assert payload["tools"] == agent_workflow.TOOLS
        assert payload["messages"] == [{"role": "user", "content": "检查周计划"}]
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "tool_calls",
                        "message": {
                            "content": None,
                            "tool_calls": tool_reply("read_latest_plan", "id").tool_calls,
                        },
                    }
                ]
            },
        )

    reply = ai_breakdown.call_provider(
        settings,
        None,
        messages=[{"role": "user", "content": "检查周计划"}],
        tools=agent_workflow.TOOLS,
        transport=httpx.MockTransport(respond),
    )
    assert agent_workflow.checked_tool_call(reply.tool_calls, set()) == ("id", "read_latest_plan")
