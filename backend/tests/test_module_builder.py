import json
from contextlib import contextmanager
from uuid import UUID, uuid4

from app.services import ai_breakdown as provider
from app.services import ai_runs
from app.services import module_builder as builder

HEADERS = {"Authorization": "Bearer test-token"}
SPEC = {
    "title": "健康助手",
    "summary": "个人运动记录",
    "sections": [{"id": "exercise", "title": "运动", "description": "记录活动", "tool": "records"}],
}


def test_module_react_quality_and_release_lifecycle(api, monkeypatch):
    client, session, owner, other = api
    settings = provider.AISettings(
        _env_file=None, ai_base_url="https://model.example/v1", ai_model="test", ai_api_key="secret"
    )
    monkeypatch.setattr(ai_runs, "settings_for_ai", lambda: settings)
    root = f"/v1/workspaces/{owner.workspace_id}/generated-modules"

    class Factory:
        @contextmanager
        def begin(self):
            with session.begin_nested():
                yield session

    def enqueue(module_id=None):
        request = {
            "request_id": str(uuid4()),
            "allow_external": True,
            "module_id": module_id,
            "need": "做一个私人的运动记录助手",
            "criteria": ["按日期保存运动记录"],
        }
        result = client.post(root + "/builds", headers=HEADERS, json=request)
        assert result.status_code == 202, result.text
        run_id = result.json()["id"]
        assert client.post(root + "/builds", headers=HEADERS, json=request).json()["id"] == run_id
        return run_id

    def execute(run_id, *, approved=True, repair=False):
        steps = iter(
            [
                "design",
                "catalog",
                *(["bad"] if repair else []),
                "candidate",
                "review",
                "finish",
                "finish",
                "finish",
            ]
        )

        def reply(_, __, *, messages, tools, **kwargs):
            step = next(steps)
            usage = dict(prompt_tokens=10, completion_tokens=5, total_tokens=15)
            if step == "design":
                return provider.ProviderReply("记录活动及时间", usage, None)
            if step in ("catalog", "bad", "candidate"):
                assert tools
                if step != "catalog":
                    assert any(
                        message.get("reasoning_content") == "provider-context"
                        for message in messages
                    )
                if step == "candidate" and repair:
                    assert "errors" in messages[-1]["content"]
                args = {} if step in ("catalog", "bad") else SPEC
                name = "inspect_components" if step == "catalog" else "validate_candidate"
                return provider.ProviderReply(
                    "",
                    usage,
                    None,
                    reasoning_content="provider-context",
                    tool_calls=[
                        {
                            "id": step,
                            "type": "function",
                            "function": {
                                "name": name,
                                "arguments": json.dumps(args),
                            },
                        }
                    ],
                )
            if step == "review":
                return provider.ProviderReply(
                    json.dumps(
                        {
                            "checks": [
                                {
                                    "criterion": 1,
                                    "passed": approved,
                                    "section_id": "exercise",
                                    "note": "可记录日期" if approved else "缺少证据",
                                }
                            ],
                            "issues": [],
                        }
                    ),
                    usage,
                    None,
                )
            return provider.ProviderReply("完成", usage, None)

        monkeypatch.setattr(provider, "call_provider", reply)
        assert ai_runs.worker_once(Factory(), UUID(run_id))
        session.commit()
        return client.get(root + "/builds/" + run_id, headers=HEADERS).json()

    def lifecycle(module_id, version, action, run_id=None, expected=200):
        response = client.post(
            root + "/release/" + module_id,
            headers=HEADERS,
            json={
                "action": action,
                "run_id": run_id,
                "expected_version": version,
            },
        )
        assert response.status_code == expected, response.text
        return response.json()

    failed = enqueue()
    assert execute(failed, approved=False)["status"] == "failed"
    lifecycle(failed, 0, "publish", failed, 409)

    first = enqueue()
    result = execute(first, repair=True)
    assert result["status"] == "ready", result
    assert result["trace"][-1]["status"] == "accepted"
    assert "provider-context" not in json.dumps(result)
    assert any(event.get("errors") for event in result["trace"])
    module = lifecycle(first, 0, "publish", first)
    entries = root + "/" + first + "/entries"
    record = {
        "request_id": str(uuid4()),
        "expected_release": first,
        "section_id": "exercise",
        "date": "2026-11-27",
        "minutes": 30,
        "body": "步行",
    }
    assert client.post(entries, headers=HEADERS, json=record).status_code == 201
    assert client.post(entries, headers=HEADERS, json=record).status_code == 201
    assert len(client.get(entries, headers=HEADERS).json()["exercise"]) == 1
    module = lifecycle(first, module["version"], "disable")
    assert client.post(entries, headers=HEADERS, json=record).status_code == 409
    module = lifecycle(first, module["version"], "enable")

    second = enqueue(first)
    assert execute(second)["status"] == "ready"
    module = lifecycle(first, module["version"], "publish", second)
    assert module["release"] == second
    assert client.post(entries, headers=HEADERS, json=record).status_code == 409
    module = lifecycle(first, module["version"], "rollback", first)
    assert module["release"] == first
    assert len(client.get(entries, headers=HEADERS).json()["exercise"]) == 1
    assert (
        client.get(
            root.replace(str(owner.workspace_id), str(other.workspace_id)), headers=HEADERS
        ).status_code
        == 404
    )
    lifecycle(first, module["version"], "delete")
    assert client.get(root, headers=HEADERS).json() == []
    assert client.get(entries, headers=HEADERS).status_code == 404
    audit = client.get(root, params={"include_deleted": True}, headers=HEADERS).json()[0]
    assert audit["events"][-1]["action"] == "delete"
    assert len(audit["releases"]) == 2


def test_registry_rejects_unsupported_components_and_duplicate_ids():
    for sections in (
        [{**SPEC["sections"][0], "tool": "execute_code"}],
        SPEC["sections"] * 2,
    ):
        try:
            builder.ModuleSpec.model_validate({**SPEC, "sections": sections})
        except ValueError:
            continue
        raise AssertionError("invalid module passed schema validation")
