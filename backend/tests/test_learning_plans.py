import json
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from app.models.ai import AIRun
from app.services import ai_runs, chat_agent, learning_plans
from app.services.ai_breakdown import AISettings, ProviderReply

HEADERS = {"Authorization": "Bearer test-token"}
CURRICULUM = {
    "summary": "按起点分阶段学习",
    "assumptions": ["正式报名规则需用户确认"],
    "skills": [{"name": "SQL 查询", "criterion": "解释并实现连接查询"}],
    "stages": [
        {
            "title": "基础诊断",
            "objective": "理解查询基础",
            "tasks": [{"title": "练习连接查询", "minutes": 30, "acceptance": "能够解释执行结果"}],
            "questions": [
                {"question": "连接查询解决什么问题？", "reference": "关联不同表的数据。"}
            ],
        }
    ],
}


def payload(kind="career", title="数据分析师"):
    return {
        "kind": kind,
        "title": title,
        "target_date": str((datetime.now(UTC) + timedelta(days=90)).date()),
        "weekly_hours": 4,
        "profile": {"goal": "能独立分析数据", "baseline": "刚开始学习"},
    }


def create(api, kind="career", title="数据分析师"):
    client, session, owner, other = api
    base = f"/v1/workspaces/{owner.workspace_id}/learning-plans"
    response = client.post(base, headers=HEADERS, json=payload(kind, title))
    assert response.status_code == 201, response.text
    return base, response.json()


@pytest.fixture
def settings(monkeypatch):
    settings = AISettings(
        _env_file=None,
        ai_base_url="https://model.example/v1",
        ai_model="test",
        ai_api_key="secret",
        ai_daily_call_limit=100,
        ai_daily_token_limit=2000000,
    )
    monkeypatch.setattr(ai_runs, "settings_for_ai", lambda: settings)
    return settings


class Factory:
    def __init__(self, session):
        self.session = session

    @contextmanager
    def begin(self):
        yield self.session
        self.session.flush()

    @contextmanager
    def __call__(self):
        yield self.session


def test_custom_targets_and_owner_isolation(api):
    client, session, owner, other = api
    base, first = create(api)
    _, second = create(api, "career", "产品经理")
    _, exam = create(api, "exam", "日语 N2")
    result = client.get(base, headers=HEADERS, params={"kind": "career"}).json()
    assert {p["title"] for p in result} == {"数据分析师", "产品经理"}
    assert exam["kind"] == "exam"
    assert (
        client.get(
            f"/v1/workspaces/{other.workspace_id}/learning-plans", headers=HEADERS
        ).status_code
        == 404
    )
    assert client.get(base + f"/{uuid4()}", headers=HEADERS).status_code == 404
    # Another member of the same workspace still cannot read this personal plan.
    monkey_context = type(
        "Context", (), {"workspace_id": owner.workspace_id, "user_id": other.user_id}
    )()
    with pytest.raises(Exception) as error:
        learning_plans.owned(session, monkey_context, UUID(first["id"]))
    assert error.value.status_code == 404


def test_import_original_and_deduplicate_then_remove(api):
    client, session, _, _ = api
    base, plan = create(api)
    url = base + f"/{plan['id']}/sources"
    material = ("# SQL 培养计划\n" + "练习分组与连接查询。\n" * 2500).encode()
    response = client.post(
        url,
        headers=HEADERS,
        data={"expected_version": plan["version"]},
        files={
            "file": (
                "培养计划.md",
                material,
                "text/markdown",
            )
        },
    )
    assert response.status_code == 200, response.text
    updated = response.json()
    source = updated["sources"][0]
    assert len(source["text"]) > 20000
    assert "SQL" in source["text"] and updated["version"] > plan["version"]
    original = client.get(url + f"/{source['id']}/download", headers=HEADERS)
    assert original.status_code == 200 and b"SQL" in original.content
    again = client.post(
        url,
        headers=HEADERS,
        data={"expected_version": updated["version"]},
        files={"file": ("培养计划.md", material)},
    )
    assert len(again.json()["sources"]) == 1 and again.json()["version"] == updated["version"]
    invalid = client.post(
        url,
        headers=HEADERS,
        data={"expected_version": updated["version"]},
        files={"file": ("fake.pdf", b"not a pdf")},
    )
    assert invalid.status_code == 422
    removed = client.delete(
        url + f"/{source['id']}?expected_version={updated['version']}", headers=HEADERS
    )
    assert removed.status_code == 200 and removed.json()["sources"] == []


def test_generation_uses_budget_and_requires_confirmation(api, settings, monkeypatch):
    client, session, _, _ = api
    base, plan = create(api, "exam", "数据库认证")
    endpoint = base + f"/{plan['id']}/generate"
    request = {
        "request_id": str(uuid4()),
        "expected_version": plan["version"],
        "allow_external": False,
    }
    assert client.post(endpoint, headers=HEADERS, json=request).status_code == 422
    request["allow_external"] = True
    settings.ai_daily_token_limit = 1
    request["quick"] = True
    response = client.post(endpoint, headers=HEADERS, json=request)
    assert response.status_code == 202, response.text
    assert response.json()["token_budget_warning"]
    assert response.json()["quick"] is True
    run_id = response.json()["id"]
    assert client.post(endpoint, headers=HEADERS, json=request).json()["id"] == run_id
    seen = []

    def provider(settings, data, **kwargs):
        seen.append(data)
        return ProviderReply(
            json.dumps(CURRICULUM),
            {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
            "one",
        )

    monkeypatch.setattr(ai_runs.provider, "call_provider", provider)
    assert ai_runs.worker_once(Factory(session), UUID(run_id))
    assert seen[0]["title"] == "数据库认证" and seen[0]["profile"]["baseline"] == "刚开始学习"
    assert seen[0]["quick"] is True
    assert client.get(base + f"/{plan['id']}", headers=HEADERS).json()["status"] == "draft"
    assert client.get(base + f"/{plan['id']}/runs", headers=HEADERS).json()[0]["status"] == "ready"
    confirmed = client.post(
        base + f"/{plan['id']}/confirm",
        headers=HEADERS,
        json={"expected_version": plan["version"], "run_id": run_id, "curriculum": CURRICULUM},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "active"
    assert session.get(AIRun, UUID(run_id)).charged_tokens == 30


def test_stale_draft_and_progress_conflicts(api, settings, monkeypatch):
    client, session, _, _ = api
    base, plan = create(api)
    url = base + f"/{plan['id']}"
    request = {
        "request_id": str(uuid4()),
        "expected_version": plan["version"],
        "allow_external": True,
    }
    run = client.post(url + "/generate", headers=HEADERS, json=request).json()
    monkeypatch.setattr(
        ai_runs.provider,
        "call_provider",
        lambda *a, **k: ProviderReply(json.dumps(CURRICULUM), None, None),
    )
    ai_runs.worker_once(Factory(session), UUID(run["id"]))
    edited = client.put(
        url, headers=HEADERS, json={**payload(), "expected_version": plan["version"]}
    ).json()
    assert (
        client.post(
            url + "/confirm",
            headers=HEADERS,
            json={
                "expected_version": edited["version"],
                "run_id": run["id"],
                "curriculum": CURRICULUM,
            },
        ).status_code
        == 409
    )
    active = client.post(
        url + "/confirm",
        headers=HEADERS,
        json={"expected_version": edited["version"], "curriculum": CURRICULUM},
    ).json()
    progress = {
        "expected_version": active["version"],
        "done": ["0-0"],
        "notes": {"stage-0": "理解了"},
        "ratings": {"SQL 查询": 2},
    }
    saved = client.put(url + "/progress", headers=HEADERS, json=progress)
    assert saved.status_code == 200, saved.text
    assert saved.json()["progress"]["notes"]["stage-0"] == "理解了"
    assert client.put(url + "/progress", headers=HEADERS, json=progress).status_code == 409
    assert (
        client.put(
            url + "/progress",
            headers=HEADERS,
            json={**progress, "expected_version": saved.json()["version"], "done": ["99-99"]},
        ).status_code
        == 422
    )


def test_agent_read_tools_and_conversation_restore(api, settings, monkeypatch):
    client, session, owner, other = api
    _, plan = create(api)
    base = f"/v1/workspaces/{owner.workspace_id}/ai"
    cid = str(uuid4())
    tool = ProviderReply(
        "",
        {"prompt_tokens": 4, "completion_tokens": 1, "total_tokens": 5},
        "t",
        tool_calls=[
            {
                "id": "call-1",
                "type": "function",
                "function": {"name": "read_my_learning_plans", "arguments": "{}"},
            }
        ],
    )
    replies = iter(
        [
            tool,
            ProviderReply(
                "先从 SQL 基础开始。",
                {"prompt_tokens": 8, "completion_tokens": 2, "total_tokens": 10},
                "a",
            ),
        ]
    )
    monkeypatch.setattr(ai_runs.provider, "call_provider", lambda *a, **k: next(replies))
    body = {
        "request_id": str(uuid4()),
        "conversation_id": cid,
        "mode": "agent",
        "allow_external": True,
        "messages": [{"role": "user", "content": "我的成长计划是什么？"}],
    }
    run = client.post(base + "/chat", headers=HEADERS, json=body).json()
    assert ai_runs.worker_once(Factory(session), UUID(run["id"]))
    status = client.get(base + f"/chat/{run['id']}", headers=HEADERS).json()
    assert status["status"] == "ready", status
    assert status["result"]["steps"][0]["name"] == "read_my_learning_plans"
    ledger = session.get(AIRun, UUID(run["id"]))
    assert ledger.usage["total_tokens"] == 15 and ledger.input["completed_calls"] == 2
    assert client.get(base + "/chat-conversations", headers=HEADERS).json()[0]["id"] == cid
    assert (
        client.get(base + f"/chat-conversations/{cid}", headers=HEADERS).json()["question"]
        == "我的成长计划是什么？"
    )
    assert (
        chat_agent.read_tool(
            Factory(session), owner.workspace_id, other.user_id, "read_my_learning_plans", {}
        )
        == []
    )


def test_agent_rejects_unknown_tool(monkeypatch):
    monkeypatch.setattr(
        ai_runs.provider,
        "call_provider",
        lambda *a, **k: ProviderReply(
            "",
            None,
            None,
            tool_calls=[{"id": "x", "function": {"name": "delete_everything", "arguments": "{}"}}],
        ),
    )
    with pytest.raises(ValueError, match="not allowed"):
        chat_agent.execute(None, [], None, uuid4(), uuid4(), [])


def test_agent_stops_after_two_tools_and_three_model_calls(monkeypatch):
    requests = []
    calls = [
        ProviderReply(
            "",
            None,
            None,
            tool_calls=[
                {
                    "id": "one",
                    "type": "function",
                    "function": {"name": "read_my_learning_plans", "arguments": "{}"},
                }
            ],
        ),
        ProviderReply(
            "",
            None,
            None,
            tool_calls=[
                {
                    "id": "two",
                    "type": "function",
                    "function": {
                        "name": "search_my_learning_sources",
                        "arguments": '{"query":"SQL"}',
                    },
                }
            ],
        ),
        ProviderReply("根据资料回答。", None, None),
    ]

    def provider(*args, **kwargs):
        requests.append(kwargs)
        return calls[len(requests) - 1]

    monkeypatch.setattr(ai_runs.provider, "call_provider", provider)
    monkeypatch.setattr(
        chat_agent, "read_tool", lambda *args: [{"filename": "培训.md", "excerpt": "SQL"}]
    )
    trace = []
    reply = chat_agent.execute(
        None, [{"role": "user", "content": "解释 SQL"}], None, uuid4(), uuid4(), trace
    )
    assert len(requests) == 3 and requests[-1]["tools"] is None
    assert len([s for s in trace if s["type"] == "tool"]) == 2
    assert reply.usage is None


def test_plan_source_search_is_personal_and_follow_up_restores_all_turns(
    api, settings, monkeypatch
):
    client, session, owner, other = api
    base, plan = create(api)
    client.post(
        base + f"/{plan['id']}/sources",
        headers=HEADERS,
        data={"expected_version": plan["version"]},
        files={"file": ("skills.txt", b"SQL joins and query analysis")},
    )
    found = chat_agent.read_tool(
        Factory(session),
        owner.workspace_id,
        owner.user_id,
        "search_my_learning_sources",
        {"query": "SQL"},
    )
    assert found and found[0]["filename"] == "skills.txt"
    assert (
        chat_agent.read_tool(
            Factory(session),
            owner.workspace_id,
            other.user_id,
            "search_my_learning_sources",
            {"query": "SQL"},
        )
        == []
    )
    api_base = f"/v1/workspaces/{owner.workspace_id}/ai"
    conversation_id = str(uuid4())
    monkeypatch.setattr(
        ai_runs.provider, "call_provider", lambda *args, **kwargs: ProviderReply("回答", None, None)
    )
    history = []
    for question in ["什么是连接？", "再给一个例子"]:
        body = {
            "request_id": str(uuid4()),
            "conversation_id": conversation_id,
            "allow_external": True,
            "messages": [*history, {"role": "user", "content": question}],
        }
        run = client.post(api_base + "/chat", headers=HEADERS, json=body).json()
        ai_runs.worker_once(Factory(session), UUID(run["id"]))
        history.extend(
            [{"role": "user", "content": question}, {"role": "assistant", "content": "回答"}]
        )
    restored = client.get(
        api_base + f"/chat-conversations/{conversation_id}", headers=HEADERS
    ).json()
    assert restored["history"] == history[:2] and restored["question"] == "再给一个例子"


def test_career_capability_adds_practice_without_resetting_progress(api, settings, monkeypatch):
    from copy import deepcopy

    client, session, _, _ = api
    base, plan = create(api)
    endpoint = f"{base}/{plan['id']}"
    plan = client.post(
        endpoint + "/confirm",
        headers=HEADERS,
        json={
            "expected_version": plan["version"],
            "curriculum": CURRICULUM,
        },
    ).json()
    plan = client.put(
        endpoint + "/progress",
        headers=HEADERS,
        json={
            "expected_version": plan["version"],
            "done": ["0-0"],
            "ratings": {},
            "notes": {"memory-0-0": "remembered"},
        },
    ).json()
    added = client.post(
        endpoint + "/career-skills",
        headers=HEADERS,
        json={
            "expected_version": plan["version"],
            "name": "检索评估",
            "criterion": "交付可复现实验",
        },
    )
    assert added.status_code == 200, added.text
    plan = added.json()
    assert plan["curriculum"]["skills"][-1]["name"] == "检索评估"
    run = client.post(
        endpoint + "/generate",
        headers=HEADERS,
        json={
            "request_id": str(uuid4()),
            "expected_version": plan["version"],
            "allow_external": True,
            "stage_index": 0,
            "career_skill": "检索评估",
            "instruction": "增加实践",
        },
    )
    assert run.status_code == 202, run.text
    draft = deepcopy(CURRICULUM)
    draft["stages"][0]["tasks"][0]["title"] = "搭建检索基准"
    draft["stages"][0]["questions"][0]["question"] = "怎样验证召回质量？"
    monkeypatch.setattr(
        ai_runs.provider,
        "call_provider",
        lambda *args, **kwargs: ProviderReply(json.dumps(draft), None, None),
    )
    assert ai_runs.worker_once(Factory(session), UUID(run.json()["id"]))
    confirmed = client.post(
        endpoint + "/stages/0/confirm",
        headers=HEADERS,
        json={
            "expected_version": plan["version"],
            "run_id": run.json()["id"],
            "curriculum": draft,
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    updated = confirmed.json()
    assert updated["progress"] == plan["progress"]
    assert len(updated["curriculum"]["stages"][0]["tasks"]) == 2
    assert len(updated["curriculum"]["stages"][0]["questions"]) == 2


def test_stage_tuning_preserves_other_stage(api, settings, monkeypatch):
    from copy import deepcopy

    client, session, _, _ = api
    base, plan = create(api)
    curriculum = deepcopy(CURRICULUM)
    curriculum["stages"].append(deepcopy(curriculum["stages"][0]))
    plan = client.post(
        base + f"/{plan['id']}/confirm",
        headers=HEADERS,
        json={
            "expected_version": plan["version"],
            "curriculum": curriculum,
        },
    ).json()
    plan = client.put(
        base + f"/{plan['id']}/progress",
        headers=HEADERS,
        json={
            "expected_version": plan["version"],
            "done": ["0-0", "1-0"],
            "ratings": {},
            "notes": {
                "question-0-0": "old",
                "question-1-0": "keep",
                "assessment-latest-0": "待补强：连接查询",
                "assessment-history-0": "自判正确 0/1",
            },
        },
    ).json()
    endpoint = base + f"/{plan['id']}"
    run = client.post(
        endpoint + "/generate",
        headers=HEADERS,
        json={
            "request_id": str(uuid4()),
            "expected_version": plan["version"],
            "allow_external": True,
            "stage_index": 0,
            "instruction": "增加基础讲解",
        },
    )
    assert run.status_code == 202, run.text
    changed = deepcopy(CURRICULUM)
    evidence = session.get(AIRun, UUID(run.json()["id"])).input["payload"]["learning_evidence"]
    assert evidence["assessments"] == ["待补强：连接查询"]
    assert "notes" not in evidence
    changed["stages"][0]["title"] = "微调后的阶段"
    monkeypatch.setattr(
        ai_runs.provider,
        "call_provider",
        lambda *a, **k: ProviderReply(
            json.dumps(changed, ensure_ascii=False),
            None,
            None,
        ),
    )
    assert ai_runs.worker_once(Factory(session), UUID(run.json()["id"]))
    body = {"expected_version": plan["version"], "run_id": run.json()["id"], "curriculum": changed}
    result = client.post(endpoint + "/stages/0/confirm", headers=HEADERS, json=body)
    assert result.status_code == 200, result.text
    updated = result.json()
    assert updated["curriculum"]["stages"][0]["title"] == "微调后的阶段"
    assert updated["curriculum"]["stages"][1]["title"] == curriculum["stages"][1]["title"]
    assert updated["progress"]["done"] == ["1-0"]
    assert updated["progress"]["notes"] == {
        "question-1-0": "keep",
        "assessment-latest-0": "待补强：连接查询",
        "assessment-history-0": "自判正确 0/1",
    }
    assert (
        client.post(endpoint + "/stages/0/confirm", headers=HEADERS, json=body).status_code == 409
    )
    appended = deepcopy(changed)
    appended["stages"][0]["questions"].append(
        {
            "question": "何时选择外连接？",
            "reference": "需要保留未匹配的行时。",
        }
    )
    monkeypatch.setattr(
        ai_runs.provider,
        "call_provider",
        lambda *a, **k: ProviderReply(
            json.dumps(appended, ensure_ascii=False),
            None,
            None,
        ),
    )
    run = client.post(
        endpoint + "/generate",
        headers=HEADERS,
        json={
            "request_id": str(uuid4()),
            "expected_version": updated["version"],
            "allow_external": True,
            "stage_index": 0,
            "append_count": 6,
            "instruction": "补充外连接练习",
        },
    )
    assert run.status_code == 202, run.text
    assert ai_runs.worker_once(Factory(session), UUID(run.json()["id"]))
    response = client.post(
        endpoint + "/stages/0/confirm",
        headers=HEADERS,
        json={
            "expected_version": updated["version"],
            "run_id": run.json()["id"],
            "curriculum": appended,
        },
    )
    assert response.status_code == 200, response.text
    after = response.json()
    assert after["progress"] == updated["progress"]
    assert [q["question"] for q in after["curriculum"]["stages"][0]["questions"]] == [
        "连接查询解决什么问题？",
        "何时选择外连接？",
    ]


def test_delete_exam_plan_hides_it_and_rejects_stale_version(api):
    client, _, _, _ = api
    base, plan = create(api, "exam")
    endpoint = f"{base}/{plan['id']}"
    assert (
        client.delete(
            endpoint, headers=HEADERS, params={"expected_version": plan["version"] + 1}
        ).status_code
        == 409
    )
    assert (
        client.delete(
            endpoint, headers=HEADERS, params={"expected_version": plan["version"]}
        ).status_code
        == 204
    )
    assert client.get(endpoint, headers=HEADERS).status_code == 404
    assert client.get(base, headers=HEADERS, params={"kind": "exam"}).json() == []


def test_exam_resume_grading_review_and_library_versions(api, monkeypatch):
    from copy import deepcopy

    from app.services import learning_exam

    client, session, owner, _ = api
    base, plan = create(api, "exam", "跨阶段验收")
    url = f"{base}/{plan['id']}"
    curriculum = deepcopy(CURRICULUM)
    curriculum["stages"][0]["questions"][0].update(
        knowledge_point="连接查询", study_material="连接查询的定义"
    )
    second = deepcopy(curriculum["stages"][0])
    second["questions"] = [
        {
            "question": "索引有什么作用？",
            "reference": "减少扫描范围。",
            "knowledge_point": "索引",
            "study_material": "索引的定义",
        }
    ]
    curriculum["stages"].append(second)

    def confirm(version):
        response = client.post(
            url + "/confirm",
            headers=HEADERS,
            json={
                "expected_version": version,
                "curriculum": curriculum,
            },
        )
        assert response.status_code == 200, response.text
        return response.json()

    plan = confirm(plan["version"])
    start = client.post(url + "/exam", headers=HEADERS, json={"mode": "mock", "minutes": 5})
    assert start.status_code == 200, start.text
    attempt = start.json()["attempt"]
    assert {question["module"] for question in attempt["items"]} == {"连接查询", "索引"}
    assert all("correct" not in item for item in attempt["items"])
    assert "exam_cycle" not in client.get(url, headers=HEADERS).json()["progress"]
    item = next(index for index, row in enumerate(attempt["items"]) if row["module"] == "索引")
    answer = attempt["items"][item]["options"].index("减少扫描范围。")
    attempt_path = url + f"/exam/{attempt['id']}"
    assert (
        client.put(attempt_path, headers=HEADERS, json={"item": item, "option": answer}).status_code
        == 200
    )
    assert client.get(url + "/exam", headers=HEADERS).json()["attempt"]["answers"] == {
        str(item): answer
    }
    submitted = client.post(attempt_path + "/submit", headers=HEADERS).json()
    assert submitted["history"][0]["correct"] == 1
    assert submitted["history"][0]["weak"] == ["连接查询"]
    assert (
        client.post(attempt_path + "/submit", headers=HEADERS).json()["history"]
        == submitted["history"]
    )
    assert submitted["history"][0]["by_topic"]["索引"] == {"correct": 1, "total": 1}
    tomorrow = learning_exam.review_day(session, owner.user_id) + timedelta(days=1)
    monkeypatch.setattr(learning_exam, "review_day", lambda *_: tomorrow)
    due = client.get(url + "/exam-review", headers=HEADERS).json()
    assert due[0]["reason"] == "未作答"
    reviewed = client.post(
        url + f"/exam-review/{due[0]['key']}", headers=HEADERS, json={"remembered": True}
    )
    assert reviewed.json() == []
    curriculum["stages"][0]["questions"][0]["study_material"] = "连接查询的应用"
    confirm(plan["version"])
    library = client.get(base + "/study-library", headers=HEADERS, params={"q": "连接查询"}).json()
    point = next(point for point in library if point["title"] == "连接查询")
    assert {version["content"] for version in point["versions"]} == {
        "连接查询的定义",
        "连接查询的应用",
    }
    assert client.get(url + "/exam", headers=HEADERS).json()["history"] == submitted["history"]
    next_attempt = client.post(
        url + "/exam",
        headers=HEADERS,
        json={
            "mode": "diagnostic",
            "minutes": 5,
        },
    ).json()["attempt"]

    class AfterDeadline(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat(next_attempt["deadline"]) + timedelta(seconds=1)

    monkeypatch.setattr(learning_exam, "datetime", AfterDeadline)
    expired = client.get(url + "/exam", headers=HEADERS).json()
    assert expired["attempt"]["result"]
    assert expired["history"][0]["correct"] == 0


def test_career_archive_can_publish_to_workspace_library(api):
    client, _, owner, _ = api
    base, plan = create(api)
    path = f"{base}/{plan['id']}/sources"
    documents = f"/v1/workspaces/{owner.workspace_id}/documents"
    file = {"file": ("chat-note.md", b"# Notes\n\nAn answer worth keeping.")}
    local = client.post(
        path, headers=HEADERS, data={"expected_version": plan["version"]}, files=file
    )
    assert local.status_code == 200, local.text
    assert client.get(documents, headers=HEADERS).json() == []
    expected = local.json()["version"]
    for _ in range(2):
        response = client.post(
            path,
            headers=HEADERS,
            files=file,
            data={"expected_version": expected, "publish_to_library": "true"},
        )
        assert response.status_code == 200, response.text
        assert len(response.json()["sources"]) == 1
    matches = client.get(documents, headers=HEADERS).json()
    assert len(matches) == 1
    assert matches[0]["learning_plans"] == [
        {"id": plan["id"], "kind": "career", "title": plan["title"]},
    ]


def test_exam_materials_and_confirmed_topics_sync_to_workspace_library(api):
    from copy import deepcopy

    client, _, owner, _ = api
    base, plan = create(api, "exam", "知识库同步验收")
    path = f"{base}/{plan['id']}"
    documents = f"/v1/workspaces/{owner.workspace_id}/documents"
    response = client.post(
        path + "/sources",
        headers=HEADERS,
        data={
            "expected_version": plan["version"],
        },
        files={"file": ("exam-source.txt", b"Transaction isolation source")},
    )
    assert response.status_code == 200, response.text
    assert [item["title"] for item in client.get(documents, headers=HEADERS).json()] == [
        "考试资料 · exam-source.txt",
    ]

    curriculum = deepcopy(CURRICULUM)
    curriculum["stages"][0]["questions"][0].update(
        knowledge_point="连接查询",
        module="SQL",
        study_material="连接两张关系表的系统讲解。",
    )
    response = client.post(
        path + "/confirm",
        headers=HEADERS,
        json={
            "expected_version": response.json()["version"],
            "curriculum": curriculum,
        },
    )
    assert response.status_code == 200, response.text
    for _ in range(2):
        assert client.post(path + "/sync-library", headers=HEADERS).status_code == 200
    titles = {item["title"] for item in client.get(documents, headers=HEADERS).json()}
    assert titles == {"考试资料 · exam-source.txt", "备考知识 · 知识库同步验收 · 基础诊断"}
    assert len(client.get(documents, headers=HEADERS).json()) == 2


def test_exam_chapter_evidence_uses_selected_chapter_and_exam_analysis(api):
    from app.services import knowledge

    client, session, owner, _ = api
    base, plan = create(api, "exam", "按考题学习")
    path = f"{base}/{plan['id']}"
    for filename, text in [
        (
            "教材.md",
            "目录\n第1章 事务 4\n第2章 锁 45\n2.1 共享锁 46\n第3章 恢复 80"
            "\n# 第1章 事务\n1.5M 至 20MHz 范围进行调整\n第一章专用内容。\n# "
            "第2章 锁\n2.1 共享锁\n第二章专用内容。\n2.2 死锁\n相邻小节内容不应混入。"
            "\n# 第3章 恢复\n第三章专用内容。",
        ),
        ("考试题目分析.md", "单选题常比较共享锁与排他锁，案例题要求判断死锁。"),
    ]:
        result = client.post(
            path + "/sources",
            headers=HEADERS,
            data={
                "expected_version": plan["version"],
            },
            files={"file": (filename, text.encode())},
        )
        assert result.status_code == 200, result.text
        plan = result.json()
    chapters = client.get(path + "/chapter-outline", headers=HEADERS).json()
    assert [item["name"] for item in chapters] == ["第1章 事务", "第2章 锁", "第3章 恢复"]
    assert chapters[0]["topics"] == []
    assert chapters[1]["topics"] == ["2.1 共享锁", "2.2 死锁"]
    assert knowledge.worker_once(Factory(session))
    assert knowledge.worker_once(Factory(session))
    hits = client.get(
        f"/v1/workspaces/{owner.workspace_id}/search",
        headers=HEADERS,
        params={"q": "第二章专用内容"},
    ).json()
    assert hits[0]["locator"]["study_chapter"] == "第2章 锁"
    assert hits[0]["locator"]["study_section"] == "2.1 共享锁"
    plan = client.post(
        path + "/confirm",
        headers=HEADERS,
        json={
            "expected_version": plan["version"],
            "curriculum": CURRICULUM,
        },
    ).json()
    request = client.post(
        path + "/generate",
        headers=HEADERS,
        json={
            "request_id": str(uuid4()),
            "expected_version": plan["version"],
            "allow_external": True,
            "stage_index": 0,
            "append_count": 3,
            "exam_deep": True,
            "chapter": "第2章 锁",
            "section": "2.1 共享锁",
            "instruction": "按正文归纳本小节",
        },
    )
    assert request.status_code == 202, request.text
    payload = session.get(AIRun, UUID(request.json()["id"])).input["payload"]
    evidence = {item["role"]: item for item in payload["sources"]}
    assert payload["chapter"] == "第2章 锁"
    assert payload["exam_name"] == payload["subject"] == "按考题学习"
    assert "单选题" in evidence["exam_analysis"]["text"]
    assert "第二章专用内容" in evidence["chapter"]["text"]
    assert "第一章专用内容" not in evidence["chapter"]["text"]
    assert "第三章专用内容" not in evidence["chapter"]["text"]
    assert "相邻小节内容" not in evidence["chapter"]["text"]
    repeated = client.post(
        path + "/generate",
        headers=HEADERS,
        json={
            "request_id": str(uuid4()),
            "expected_version": plan["version"],
            "allow_external": True,
            "stage_index": 0,
            "append_count": 6,
            "exam_deep": True,
            "chapter": "锁",
            "sections": ["2.1 共享锁"],
            "instruction": "再次打开同一小节",
        },
    )
    assert repeated.status_code == 202, repeated.text
    assert repeated.json()["id"] == request.json()["id"]
    found = client.get(path + "/runs", headers=HEADERS, params={"chapter": "锁"}).json()
    assert [item["id"] for item in found] == [request.json()["id"]]
    assert found[0]["sections"] == ["2.1 共享锁"]
    assert client.get(path + "/runs", headers=HEADERS, params={"chapter": "事务"}).json() == []

    run = session.get(AIRun, UUID(request.json()["id"]))
    question = {
        "question": "共享锁允许什么操作？",
        "reference": "并行读取。",
        "module": "锁",
        "section": "2.1 共享锁",
        "knowledge_point": "共享锁规则",
        "study_material": "多个事务可并行读取。",
    }
    stage = CURRICULUM["stages"][0]
    run.result = {
        **CURRICULUM,
        "stages": [
            {
                **stage,
                "questions": [
                    question,
                    {
                        **question,
                        "question": "使用共享锁时能否同时读？",
                        "knowledge_point": "共享锁 规则",
                    },
                ],
            }
        ],
    }
    run.status = "ready"
    session.commit()
    confirmed = client.post(
        path + "/stages/0/confirm",
        headers=HEADERS,
        json={
            "expected_version": plan["version"],
            "run_id": request.json()["id"],
            "curriculum": CURRICULUM,
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    updated = confirmed.json()
    assert len(updated["curriculum"]["stages"][0]["questions"]) == 2
    covered = client.post(
        path + "/generate",
        headers=HEADERS,
        json={
            "request_id": str(uuid4()),
            "expected_version": updated["version"],
            "allow_external": True,
            "stage_index": 0,
            "append_count": 6,
            "exam_deep": True,
            "chapter": "第 2 章 锁",
            "sections": ["2.1 共享锁"],
            "instruction": "已有讲解",
        },
    )
    assert covered.status_code == 409, covered.text


def test_replace_learning_source_updates_preview(api):
    client, _, _, _ = api
    base, plan = create(api, "exam")
    url = f"{base}/{plan['id']}/sources"
    current = client.post(
        url,
        headers=HEADERS,
        data={"expected_version": plan["version"]},
        files={"file": ("before.md", b"# Before")},
    ).json()
    old_id = current["sources"][0]["id"]
    response = client.put(
        f"{url}/{old_id}",
        headers=HEADERS,
        data={"expected_version": current["version"]},
        files={"file": ("after.md", b"# After")},
    )
    assert response.status_code == 200, response.text
    assert [(q["filename"], q["text"]) for q in response.json()["sources"]] == [
        ("after.md", "# After")
    ]
    assert client.get(f"{url}/{old_id}/download", headers=HEADERS).status_code == 404


def test_exam_imports_public_webpage_as_markdown_without_ai(api, monkeypatch):
    from app.services import exam_resources

    client, session, owner, _ = api
    base, plan = create(api, "exam")
    path = f"{base}/{plan['id']}"
    link = "https://example.org/exam"
    blocked = client.post(
        path + "/web-source",
        headers=HEADERS,
        json={
            "url": "http://127.0.0.1/private",
            "expected_version": plan["version"],
        },
    )
    assert blocked.status_code == 422
    monkeypatch.setattr(
        exam_resources,
        "fetch_public_markdown",
        lambda url: (
            "Exam page",
            f"# Exam page\n\nOriginal: {url}\n\nThe official requirement.",
        ),
    )
    imported = client.post(
        path + "/web-source",
        headers=HEADERS,
        json={
            "url": link,
            "expected_version": plan["version"],
        },
    )
    assert imported.status_code == 200, imported.text
    source = imported.json()["sources"][0]
    assert source["filename"].endswith(".md") and link in source["text"]
    assert imported.json()["curriculum"] is None
    assert session.query(AIRun).count() == 0
    documents = client.get(f"/v1/workspaces/{owner.workspace_id}/documents", headers=HEADERS).json()
    assert documents[0]["original_filename"] == source["filename"]
    assert documents[0]["learning_plans"] == [
        {"id": plan["id"], "title": plan["title"], "kind": "exam"}
    ]

    monkeypatch.setattr(exam_resources, "image_text", lambda content: "共享锁可以与共享锁兼容")
    screenshot = client.post(
        path + "/web-snapshot",
        headers=HEADERS,
        data={
            "url": link,
            "expected_version": imported.json()["version"],
        },
        files={"file": ("question.png", b"test image", "image/png")},
    )
    assert screenshot.status_code == 200, screenshot.text
    assert any("共享锁可以与共享锁兼容" in item["text"] for item in screenshot.json()["sources"])
    wechat = "https://mp.weixin.qq.com/s/example"
    clip = client.post(
        path + "/web-snapshot",
        headers=HEADERS,
        data={
            "url": wechat,
            "expected_version": screenshot.json()["version"],
        },
        files={
            "file": (
                "wechat-article.html",
                b'<title>Exam clip</title><section id="js_conte'
                b'nt"><h2>Shared lock</h2><p>A shared lock perm'
                b"its other sessions to acquire a shared lock o"
                b"n the same item.</p></section>",
                "text/html",
            )
        },
    )
    assert clip.status_code == 200, clip.text
    assert any(
        wechat in item["text"] and "## Shared lock" in item["text"]
        for item in clip.json()["sources"]
    )


def test_exam_generation_can_exclude_notes_or_questions():
    model = json.dumps(CURRICULUM)
    lecture = learning_plans.decode(model, {"budget_minutes": 120, "content_mode": "knowledge"})
    assert lecture.stages[0].questions[0].study_only
    quiz = learning_plans.decode(model, {"budget_minutes": 120, "content_mode": "questions"})
    assert not quiz.stages[0].questions[0].study_material
    outline = learning_plans.decode(model, {"budget_minutes": 120, "content_mode": "outline"})
    assert outline.stages[0].questions == []


def test_wechat_import_keeps_article_body_and_ignores_navigation(monkeypatch):
    import http.client
    import socket
    from email.message import Message
    from io import BytesIO

    from app.services.exam_resources import fetch_public_markdown

    html = b"""<html><head><title>Generic</title></head><body>
    <h1 id="activity-name">Topic review</h1><nav>Unrelated links</nav>
    <div id="js_content"><h2>Question 1</h2>
    <p>This paragraph explains why a shared lock is compatible with another shared lock.</p>
    </div><p>Unrelated recommendations</p></body></html>"""
    headers = Message()
    headers["Content-Type"] = "text/html; charset=utf-8"

    class Page(BytesIO):
        status = 200

        def getheader(self, name, default=None):
            return headers.get(name, default)

    class Connection:
        def __init__(self, *args, **kwargs):
            pass

        def request(self, *args, **kwargs):
            pass

        def getresponse(self):
            page = Page(html)
            page.headers = headers
            return page

        def close(self):
            pass

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443)),
        ],
    )
    monkeypatch.setattr(http.client, "HTTPSConnection", Connection)
    url = "https://mp.weixin.qq.com/s/example"
    title, markdown = fetch_public_markdown(url)
    assert title == "Topic review"
    assert "## Question 1" in markdown and url in markdown
    assert "shared lock" in markdown and "Unrelated" not in markdown


def test_wechat_image_only_article_imports_lazy_images(monkeypatch):
    from app.services import exam_resources

    page = "https://mp.weixin.qq.com/s/example"
    picture = "https://mmbiz.qpic.cn/example"
    html = (
        f'<title>数据库考题</title><main class="rich_media_'
        f'content"><img src="placeholder" data-src="{picture}'
        f'"></main>'
    )

    def fetch(url, *, image=False, deadline=None):
        if image:
            assert url == picture and deadline is not None
            return b"image", picture, "image/png"
        return html, page, "text/html"

    monkeypatch.setattr(exam_resources, "fetch_public_content", fetch)
    monkeypatch.setattr(
        exam_resources, "image_text", lambda data, timeout: "共享锁与排他锁的判断题"
    )
    title, markdown = exam_resources.fetch_public_markdown(page)
    assert title == "数据库考题"
    assert page in markdown and "共享锁与排他锁的判断题" in markdown


def test_wechat_text_preserves_question_lines_when_an_image_fails():
    from app.errors import AppError
    from app.services.exam_resources import article_markdown

    def unavailable(_):
        raise AppError(code="WEB_UNAVAILABLE", message="Unavailable", status_code=422)

    _, markdown = article_markdown(
        '<div id="js_content"><p>第一章 数据库<br>第1题 如何理解共享锁？'
        "<br>A. 允许读取<br>第2题 如何理解排他锁？</p>"
        '<img data-src="https://mmbiz.qpic.cn/missing"></div>',
        "https://mp.weixin.qq.com/s/example",
        unavailable,
    )
    assert "\n第1题" in markdown and "\n第2题" in markdown
    assert "1 张正文图片未提取出文字" in markdown


def test_web_import_preserves_exam_index_table():
    from app.services.exam_resources import article_markdown

    _, markdown = article_markdown(
        '<article><h2>备考优先级<a class="headerlink">¶</a></h2>'
        "<table><tr><th>排名</th><th>模块</th><th>章节</th></tr>"
        "<tr><td>1</td><td><p>架构 | 评估</p></td><td>3.2</td></tr></table></article>",
        "https://example.com/exam",
    )
    assert "| 排名 | 模块 | 章节 |\n| --- | --- | --- |\n| 1 | 架构 \\| 评估 | 3.2 |" in markdown
    assert markdown.count("评估") == 1 and "¶" not in markdown


def test_exam_material_preview_reaches_last_indexed_segment(api):
    from sqlalchemy import select

    from app.models.learning import LearningSource
    from app.models.v0 import Chunk, Document

    client, session, owner, _ = api
    base, plan = create(api, "exam", "全文预览")
    path = f"{base}/{plan['id']}/sources"
    uploaded = client.post(
        path,
        headers=HEADERS,
        data={"expected_version": plan["version"]},
        files={"file": ("preview.txt", b"Preview material")},
    )
    assert uploaded.status_code == 200, uploaded.text
    source = session.get(LearningSource, UUID(uploaded.json()["sources"][0]["id"]))
    doc = session.scalar(
        select(Document).where(
            Document.workspace_id == owner.workspace_id, Document.sha256 == source.sha256
        )
    )
    source.text = ""
    doc.active_version = 1
    doc.status = "ready"
    for position in range(17):
        session.add(
            Chunk(
                workspace_id=owner.workspace_id,
                document_id=doc.id,
                index_version=1,
                position=position,
                content=f"Segment {position:02d}",
                locator={},
            )
        )
    session.flush()

    preview = f"{path}/{source.id}/preview"
    first = client.get(preview, headers=HEADERS).json()
    last = client.get(preview, headers=HEADERS, params={"page": 2}).json()
    assert first["has_more"] and first["text"].splitlines()[-1] == "Segment 15"
    assert last["text"] == "Segment 16" and not last["has_more"]
    assert client.get(f"{path}/{uuid4()}/preview", headers=HEADERS).status_code == 404
