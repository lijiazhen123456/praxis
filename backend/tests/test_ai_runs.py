import json
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import SecretStr

from app.models.ai import AIRun
from app.schemas.ai import GenerationInput
from app.services import ai_breakdown as provider
from app.services import ai_runs

HEADERS = {"Authorization": "Bearer test-token"}
CONTENT = {
    "summary": "先实践接口再验收",
    "tasks": [{"title": "实现接口", "estimate_minutes": 30, "acceptance": ["返回正确结果"]}],
}


@pytest.fixture
def settings(monkeypatch):
    config = provider.AISettings(
        _env_file=None,
        ai_base_url="https://model.example/v1",
        ai_model="test-model",
        ai_api_key=SecretStr("not-a-real-key"),
        ai_input_price_per_million=Decimal("1"),
        ai_output_price_per_million=Decimal("2"),
    )
    monkeypatch.setattr(ai_runs, "settings_for_ai", lambda: config)
    return config


def payload():
    return {
        "request_id": str(uuid4()),
        "goal": "学习接口",
        "background": "会Python",
        "weekly_hours": 1,
        "weeks": 1,
        "allow_external": True,
    }


def enqueue(api, data=None):
    client, _, owner, _ = api
    base = f"/v1/workspaces/{owner.workspace_id}/ai"
    response = client.post(f"{base}/goal-breakdown", headers=HEADERS, json=data or payload())
    assert response.status_code == 202, response.text
    return base, response.json()


def run_worker(session, monkeypatch, reply=None):
    from contextlib import contextmanager

    class Factory:
        @contextmanager
        def begin(self):
            yield session
            session.flush()

    monkeypatch.setattr(
        provider,
        "call_provider",
        lambda *a, **k: (
            reply
            or provider.ProviderReply(
                json.dumps(CONTENT),
                {"prompt_tokens": 100, "completion_tokens": 200, "total_tokens": 300},
                "p-1",
            )
        ),
    )
    assert ai_runs.worker_once(Factory())


def test_chat_reuses_budget_worker_and_preserves_message_roles(api, settings, monkeypatch):
    client, session, owner, _ = api
    base = f"/v1/workspaces/{owner.workspace_id}/ai"
    body = {
        "request_id": str(uuid4()),
        "allow_external": True,
        "messages": [
            {"role": "user", "content": "解释索引"},
            {"role": "assistant", "content": "索引可帮助定位数据"},
            {"role": "user", "content": "举一个例子"},
        ],
    }
    response = client.post(f"{base}/chat", headers=HEADERS, json=body)
    assert response.status_code == 202, response.text
    run_id = response.json()["id"]
    assert client.post(f"{base}/chat", headers=HEADERS, json=body).json()["id"] == run_id

    from contextlib import contextmanager

    class Factory:
        @contextmanager
        def begin(self):
            yield session
            session.flush()

    def call(_settings, _data, *, messages):
        assert messages[0]["role"] == "system"
        assert messages[1:] == body["messages"]
        return provider.ProviderReply("例如数据库的 B-tree 索引。", None, None)

    monkeypatch.setattr(provider, "call_provider", call)
    assert ai_runs.worker_once(Factory())
    detail = client.get(f"{base}/chat/{run_id}", headers=HEADERS).json()
    assert detail["result"] == {"content": "例如数据库的 B-tree 索引。", "truncated": False}
    usage = client.get(f"{base}/usage/history", params={"days": 30}, headers=HEADERS)
    assert usage.status_code == 200, usage.text
    assert usage.json()["timezone"] == "Asia/Shanghai"
    assert sum(item["calls"] for item in usage.json()["items"]) == 1
    assert client.get(f"{base}/runs/{run_id}", headers=HEADERS).status_code == 404

    from app.routers import ai as ai_router

    monkeypatch.setattr(ai_router, "BackgroundSession", Factory())

    def reject(config, _data, *, messages):
        assert config.ai_model == "page-model"
        assert config.ai_base_url == "https://api.openai.com/v1"
        assert messages[-1]["content"] == "测试连接"
        request = httpx.Request("POST", config.ai_base_url + "/chat/completions")
        response = httpx.Response(401, request=request)
        response.raise_for_status()

    monkeypatch.setattr(provider, "call_provider", reject)
    configured = {
        "request_id": str(uuid4()),
        "allow_external": True,
        "messages": [{"role": "user", "content": "测试连接"}],
        "config": {
            "base_url": "https://api.openai.com/v1",
            "model": "page-model",
            "api_key": "test-page-key",
        },
    }
    result = client.post(f"{base}/chat", headers=HEADERS, json=configured)
    assert result.status_code == 202, result.text
    assert result.json()["status"] == "failed"
    assert "HTTP 401" in result.json()["error_message"]
    stored = session.get(AIRun, UUID(result.json()["id"]))
    assert "test-page-key" not in str(stored.input)


def test_restore_edit_confirm_replay_and_scope(api, settings, monkeypatch):
    client, session, owner, other = api
    data = payload()
    base, run = enqueue(api, data)
    again = client.post(f"{base}/goal-breakdown", headers=HEADERS, json=data).json()
    assert again["id"] == run["id"]
    assert "prompt_text" not in run and "lease_token" not in run
    run_worker(session, monkeypatch)
    detail = client.get(f"{base}/runs/{run['id']}", headers=HEADERS).json()
    assert detail["status"] == "ready" and detail["usage"]["total_tokens"] == 300
    assert Decimal(detail["estimated_cost"]) == Decimal("0.0005")
    assert (
        client.get(
            f"/v1/workspaces/{other.workspace_id}/ai/runs/{run['id']}", headers=HEADERS
        ).status_code
        == 404
    )
    goal = client.post(
        f"/v1/workspaces/{owner.workspace_id}/goals", headers=HEADERS, json={"title": "学习"}
    ).json()
    edit = {"expected_version": detail["version"], "goal_id": goal["id"], "tasks": CONTENT["tasks"]}
    updated = client.put(f"{base}/runs/{run['id']}/draft", headers=HEADERS, json=edit).json()
    assert (
        client.put(f"{base}/runs/{run['id']}/draft", headers=HEADERS, json=edit).status_code == 409
    )
    confirm = {
        "request_id": run["id"],
        "run_id": run["id"],
        "expected_version": updated["version"],
        "goal_id": goal["id"],
        "tasks": CONTENT["tasks"],
    }
    created = client.post(f"{base}/task-drafts/confirm", headers=HEADERS, json=confirm)
    assert created.status_code == 200, created.text
    assert (
        client.post(f"{base}/task-drafts/confirm", headers=HEADERS, json=confirm).json()
        == created.json()
    )
    assert (
        client.get(f"{base}/runs/{run['id']}", headers=HEADERS).json()["confirmation"]
        == created.json()
    )
    confirm["request_id"] = str(uuid4())
    assert (
        client.post(f"{base}/task-drafts/confirm", headers=HEADERS, json=confirm).status_code == 409
    )


def test_consent_limits_and_request_conflict(api, settings):
    client, _, owner, _ = api
    base = f"/v1/workspaces/{owner.workspace_id}/ai"
    data = payload()
    data["allow_external"] = False
    assert client.post(f"{base}/goal-breakdown", headers=HEADERS, json=data).status_code == 422
    data["allow_external"] = True
    settings.ai_daily_token_limit = 1
    assert client.post(f"{base}/goal-breakdown", headers=HEADERS, json=data).status_code == 202
    settings.ai_daily_token_limit = 200000
    enqueue(api, data)
    data["goal"] = "不同输入"
    assert client.post(f"{base}/goal-breakdown", headers=HEADERS, json=data).status_code == 409
    settings.ai_daily_call_limit = 1
    assert client.post(f"{base}/goal-breakdown", headers=HEADERS, json=payload()).status_code == 429


def test_cancel_queue_releases_token_reservation(api, settings):
    client, _, _, _ = api
    base, run = enqueue(api)
    result = client.post(f"{base}/runs/{run['id']}/cancel", headers=HEADERS).json()
    assert result["status"] == "cancelled" and result["charged_tokens"] == 0
    assert client.post(f"{base}/runs/{run['id']}/cancel", headers=HEADERS).status_code == 200


def test_invalid_result_preserves_known_usage(api, settings, monkeypatch):
    client, session, _, _ = api
    base, run = enqueue(api)
    run_worker(
        session,
        monkeypatch,
        provider.ProviderReply(
            "not json", {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30}, "p-2"
        ),
    )
    result = client.get(f"{base}/runs/{run['id']}", headers=HEADERS).json()
    assert result["status"] == "failed" and result["usage"]["total_tokens"] == 30
    assert result["error_code"] == "AI_OUTPUT_INVALID"


def test_configuration_changes_and_truncation_have_actionable_codes(api, settings, monkeypatch):
    client, session, _, _ = api
    base, truncated = enqueue(api)
    run_worker(session, monkeypatch, provider.ProviderReply("{", None, "truncated", "length"))
    result = client.get(f"{base}/runs/{truncated['id']}", headers=HEADERS).json()
    assert result["status"] == "failed" and result["error_code"] == "AI_OUTPUT_TRUNCATED"

    _, changed = enqueue(api)
    settings.ai_base_url = "https://new-provider.example/v1"
    run_worker(session, monkeypatch, provider.ProviderReply("unused", None, None))
    result = client.get(f"{base}/runs/{changed['id']}", headers=HEADERS).json()
    assert result["status"] == "failed" and result["error_code"] == "AI_CONFIGURATION_CHANGED"


def test_timeout_and_worker_crash_do_not_retry(api, settings, monkeypatch):
    from contextlib import contextmanager

    client, session, _, _ = api
    base, run = enqueue(api)
    count = 0

    def timeout(*args, **kwargs):
        nonlocal count
        count += 1
        raise httpx.ReadTimeout("must not be returned raw")

    monkeypatch.setattr(provider, "call_provider", timeout)

    class Factory:
        @contextmanager
        def begin(self):
            yield session
            session.flush()

    ai_runs.worker_once(Factory())
    assert not ai_runs.worker_once(Factory())
    assert count == 1
    result = client.get(f"{base}/runs/{run['id']}", headers=HEADERS).json()
    assert result["status"] == "unknown" and result["charged_tokens"] == result["reserved_tokens"]
    _, second = enqueue(api)
    entity = session.get(AIRun, UUID(second["id"]))
    entity.status = "running"
    entity.started_at = datetime.now(UTC) - timedelta(minutes=6)
    session.flush()
    assert not ai_runs.worker_once(Factory())
    session.refresh(entity)
    assert entity.status == "unknown" and count == 1
    _, third = enqueue(api)
    active = session.get(AIRun, UUID(third["id"]))
    active.status = "running"
    active.started_at = datetime.now(UTC) - timedelta(minutes=6)
    active.lease_token = uuid4()
    session.flush()
    assert not ai_runs.renew_lease(session, active.id, uuid4())
    assert ai_runs.renew_lease(session, active.id, active.lease_token)
    assert not ai_runs.worker_once(Factory())
    session.refresh(active)
    assert active.status == "running" and active.heartbeat_at > active.started_at


@pytest.mark.parametrize("output_limit", [0, 3000])
def test_provider_protocol_and_business_rules(output_limit):
    settings = provider.AISettings(
        _env_file=None,
        ai_base_url="https://model.example/v1",
        ai_model="test",
        ai_api_key="fake",
        ai_max_output_tokens=output_limit,
    )
    data = GenerationInput(goal="学习", background="初学", weekly_hours=1, weeks=1)

    def respond(request):
        body = json.loads(request.content)
        assert body.get("max_tokens") == (output_limit or None)
        assert ("max_tokens" in body) == bool(output_limit)
        assert request.headers["authorization"] == "Bearer fake"
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(CONTENT)}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 10},
            },
        )

    reply = provider.call_provider(settings, data, transport=httpx.MockTransport(respond))
    assert reply.usage["total_tokens"] == 15
    result = provider.BreakdownResult.model_validate(CONTENT)
    assert all(provider.quality_checks(result, data).values())
    result.tasks *= 3
    checks = provider.quality_checks(result, data)
    assert not checks["unique_task_titles"] and not checks["within_time_budget"]


@pytest.mark.parametrize("group_chat", [False, True])
def test_queued_chat_keeps_selected_profile_after_switch(
    api, settings, monkeypatch, tmp_path, group_chat
):
    from cryptography.fernet import Fernet

    from app.services import model_config

    client, session, owner, _ = api
    cipher = Fernet(Fernet.generate_key())
    monkeypatch.setattr(model_config, "cipher", lambda: cipher)
    monkeypatch.setattr(model_config, "location", lambda _: tmp_path / "models.enc")
    model_config.save(
        owner.workspace_id,
        {
            "ai_model": "first",
            "ai_base_url": settings.ai_base_url,
            "ai_api_key": "first-key",
        },
    )
    first_id = model_config.read(owner.workspace_id)["active"]
    base = f"/v1/workspaces/{owner.workspace_id}/ai"
    if group_chat:
        response = client.put(
            f"{base}/model-config",
            headers=HEADERS,
            json={
                "model": "group-only",
                "base_url": settings.ai_base_url,
                "api_key": "group-only-key",
                "activate": False,
            },
        )
        assert response.status_code == 200, response.text
        config = client.get(f"{base}/model-config", headers=HEADERS).json()
        assert config["active"] == first_id
        assert {profile["model"] for profile in config["profiles"]} == {"first", "group-only"}
        assert "group-only-key" not in str(config)
        model_config.save(
            owner.workspace_id,
            {
                "ai_model": "other-active-model",
                "ai_base_url": settings.ai_base_url,
                "ai_api_key": "other-key",
            },
        )
    messages = [
        {"role": role, "content": "测试"} for _ in range(7) for role in ("user", "assistant")
    ]
    messages.append({"role": "user", "content": "继续"})
    response = client.post(
        f"{base}/chat",
        headers=HEADERS,
        json={
            "request_id": str(uuid4()),
            "allow_external": True,
            "messages": messages,
            **({"model_profile_id": first_id, "group_chat": True} if group_chat else {}),
        },
    )
    assert response.status_code == 202, response.text
    run_id = UUID(response.json()["id"])
    model_config.save(
        owner.workspace_id,
        {
            "ai_model": "second",
            "ai_base_url": settings.ai_base_url,
            "ai_api_key": "second-key",
        },
    )

    def respond(config, _, **kwargs):
        assert config.ai_api_key.get_secret_value() == "first-key"
        assert config.ai_model == "first"
        assert len(kwargs["messages"]) == 16
        return provider.ProviderReply("测试回答", None, None)

    monkeypatch.setattr(provider, "call_provider", respond)

    class Factory:
        @contextmanager
        def begin(self):
            with session.begin_nested():
                yield session

    assert ai_runs.worker_once(Factory(), run_id)
    assert client.get(f"{base}/chat/{run_id}", headers=HEADERS).json()["status"] == "ready"

    conversations = client.get(f"{base}/chat-conversations", headers=HEADERS).json()
    assert bool(conversations) is not group_chat


def test_discovery_history_reuses_saved_scope_without_enqueuing(api, settings):
    client, _, owner, _ = api
    base = f"/v1/workspaces/{owner.workspace_id}/ai"
    lookup = f"{base}/discovery-history"
    scope = {"content": "Summarize this repository", "key": "github:example"}
    assert client.post(lookup, headers=HEADERS, json=scope).json() is None
    request = {
        "request_id": str(uuid4()),
        "allow_external": True,
        "category": "discovery",
        "discovery_key": scope["key"],
        "messages": [{"role": "user", "content": scope["content"]}],
    }
    first = client.post(f"{base}/chat", headers=HEADERS, json=request)
    assert first.status_code == 202, first.text
    scope["content"] = "Summarize this repository, with new stars"
    saved = client.post(lookup, headers=HEADERS, json=scope)
    assert saved.json()["run"]["id"] == first.json()["id"]
    request["request_id"] = str(uuid4())
    request["messages"][0]["content"] = scope["content"]
    duplicate = client.post(f"{base}/chat", headers=HEADERS, json=request)
    assert duplicate.json()["id"] == first.json()["id"]

    legacy_prompt = "请按以下结构分析 GitHub 项目：example/older"
    legacy = client.post(
        f"{base}/chat",
        headers=HEADERS,
        json={
            "request_id": str(uuid4()),
            "allow_external": True,
            "save_history": False,
            "messages": [{"role": "user", "content": legacy_prompt}],
        },
    )
    assert legacy.status_code == 202, legacy.text
    restored = client.post(
        lookup, headers=HEADERS, json={"content": legacy_prompt, "key": "github:older"}
    )
    assert restored.json()["run"]["id"] == legacy.json()["id"]


def test_chat_history_only_restores_saved_turns(api, settings):
    client, _, owner, _ = api
    base = f"/v1/workspaces/{owner.workspace_id}/ai"
    conversation_id = uuid4()
    generated = {"role": "user", "content": "Generated menu prompt"}

    def submit(messages, save_history):
        response = client.post(
            f"{base}/chat",
            headers=HEADERS,
            json={
                "request_id": str(uuid4()),
                "conversation_id": str(conversation_id),
                "allow_external": True,
                "messages": messages,
                "save_history": save_history,
                "category": "exam",
            },
        )
        assert response.status_code == 202, response.text
        return response.json()["id"]

    run_id = submit([generated], False)
    assert client.get(f"{base}/chat/{run_id}", headers=HEADERS).status_code == 200
    assert client.get(f"{base}/chat-conversations", headers=HEADERS).json() == []
    detail = f"{base}/chat-conversations/{conversation_id}"
    assert client.get(detail, headers=HEADERS).status_code == 404

    question = "My own question"
    submit(
        [
            generated,
            {"role": "assistant", "content": "Answer"},
            {"role": "user", "content": question},
        ],
        True,
    )
    submit([generated], False)
    response = client.get(f"{base}/chat-conversations", headers=HEADERS).json()
    assert [item["title"] for item in response] == [question]
    assert response[0]["category"] == "exam"
    restored = client.get(detail, headers=HEADERS).json()
    assert restored["question"] == question
    assert restored["history"] == []


@pytest.mark.parametrize(
    "status,code", [(401, "AI_AUTH"), (429, "AI_RATE_LIMIT"), (503, "AI_UPSTREAM")]
)
def test_upstream_failure_classification(api, settings, monkeypatch, status, code):
    client, session, _, _ = api
    base, run = enqueue(api)

    def reject(*args, **kwargs):
        response = httpx.Response(status, request=httpx.Request("POST", "https://example.test"))
        response.raise_for_status()

    # run_worker设置自己的mock，所以这里直接使用独立Factory。
    from contextlib import contextmanager

    class Factory:
        @contextmanager
        def begin(self):
            yield session
            session.flush()

    monkeypatch.setattr(provider, "call_provider", reject)
    ai_runs.worker_once(Factory())
    result = client.get(f"{base}/runs/{run['id']}", headers=HEADERS).json()
    assert result["error_code"] == code and result["status"] == "failed"
    assert result["charged_tokens"] == result["reserved_tokens"]


def test_concurrent_budget_reservation(test_engine, settings):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from sqlalchemy import delete
    from sqlalchemy.orm import Session

    from app.db import bind_workspace
    from app.errors import AppError
    from app.models import Membership, User, Workspace
    from app.schemas.ai import GenerateRunRequest
    from app.services.bootstrap import bootstrap_personal

    with Session(test_engine) as session:
        owner = bootstrap_personal(
            session,
            email=f"budget-{uuid4()}@test.example",
            display_name="budget",
            workspace_name="budget",
        )
        session.commit()
    settings.ai_daily_call_limit = 1
    barrier = Barrier(2)

    def reserve():
        with Session(test_engine) as session:
            bind_workspace(session, owner.workspace_id)
            barrier.wait(timeout=10)
            try:
                ai_runs.enqueue(
                    session, owner.workspace_id, owner.user_id, GenerateRunRequest(**payload())
                )
                session.commit()
                return 202
            except AppError as exc:
                session.rollback()
                return exc.status_code

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(lambda _: reserve(), range(2))) == [202, 429]
    finally:
        with Session(test_engine) as session:
            bind_workspace(session, owner.workspace_id)
            session.execute(delete(AIRun).where(AIRun.workspace_id == owner.workspace_id))
            session.execute(delete(Membership).where(Membership.workspace_id == owner.workspace_id))
            session.execute(delete(Workspace).where(Workspace.id == owner.workspace_id))
            session.execute(delete(User).where(User.id == owner.user_id))
            session.commit()


def test_evaluation_summary_is_not_semantic_score():
    from scripts.evaluate_ai_breakdown import summarize

    summary = summarize(
        [
            {"case_id": "same", "status": "passed", "elapsed_seconds": 1},
            {"case_id": "same", "status": "failed", "elapsed_seconds": 3},
        ]
    )
    assert summary["automatic_pass_rate"] == 0.5
    assert not summary["per_case"]["same"]["all_runs_passed"]
    assert summary["latency_median_seconds"] == 2


def test_manual_reconciliation_is_versioned_and_audited(api, settings):
    client, session, _, _ = api
    base, run = enqueue(api)
    entity = session.get(AIRun, UUID(run["id"]))
    entity.status = "unknown"
    session.flush()
    data = {
        "expected_version": entity.version,
        "prompt_tokens": 20,
        "completion_tokens": 10,
        "note": "供应商调用记录已核对",
    }
    response = client.post(f"{base}/runs/{run['id']}/reconcile-usage", headers=HEADERS, json=data)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["charged_tokens"] == 30 and result["usage"]["source"] == "manual"
    assert result["usage"]["actor_id"]
    assert (
        client.post(
            f"{base}/runs/{run['id']}/reconcile-usage", headers=HEADERS, json=data
        ).status_code
        == 409
    )


def test_cost_budget_is_checked_before_provider(api, settings):
    client, _, owner, _ = api
    settings.ai_daily_cost_limit = Decimal("0")
    response = client.post(
        f"/v1/workspaces/{owner.workspace_id}/ai/goal-breakdown", headers=HEADERS, json=payload()
    )
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "AI_COST_BUDGET"


def test_summary_time_claims_and_blank_acceptance_rejected():
    from pydantic import ValidationError

    result = provider.BreakdownResult.model_validate(CONTENT)
    result.summary = "总耗时控制在240分钟以内"
    data = GenerationInput(goal="学习", background="初学", weekly_hours=1)
    assert not provider.quality_checks(result, data)["summary_without_time_claims"]
    with pytest.raises(ValidationError):
        provider.BreakdownResult.model_validate(
            {
                "summary": "学习",
                "tasks": [{"title": "任务", "estimate_minutes": 10, "acceptance": ["   "]}],
            }
        )


def test_chat_stream_worker_persists_partial_and_sse_is_authorized(api, settings, monkeypatch):
    from contextlib import contextmanager

    from app.routers import ai as router

    client, session, owner, _ = api
    base = f"/v1/workspaces/{owner.workspace_id}/ai"
    request = {
        "request_id": str(uuid4()),
        "allow_external": True,
        "stream": True,
        "messages": [{"role": "user", "content": "hello"}],
    }
    response = client.post(base + "/chat", headers=HEADERS, json=request)
    assert response.status_code == 202
    run_id = response.json()["id"]

    class Factory:
        @contextmanager
        def begin(self):
            yield session
            session.flush()

    def stream(settings, messages, save):
        save("partial")
        assert session.get(AIRun, UUID(run_id)).result["content"] == "partial"
        return provider.ProviderReply("completed", None, None, "stop")

    monkeypatch.setattr(provider, "stream_provider", stream)
    assert ai_runs.worker_once(Factory(), UUID(run_id))

    @contextmanager
    def fresh():
        yield session

    monkeypatch.setattr(router, "BackgroundSession", fresh)
    events = client.get(base + f"/chat/{run_id}/events", headers=HEADERS)
    assert events.status_code == 200
    assert "event: run" in events.text and "completed" in events.text
    assert client.get(base + f"/chat/{run_id}/events").status_code == 401
    assert client.get(base + f"/chat/{uuid4()}/events", headers=HEADERS).status_code == 404
    duplicate = client.post(base + "/chat", headers=HEADERS, json=request)
    assert duplicate.json()["id"] == run_id


def test_cancel_running_chat_keeps_partial_and_reserved_usage(api, settings):
    client, session, owner, _ = api
    base = f"/v1/workspaces/{owner.workspace_id}/ai/chat"
    response = client.post(base, headers=HEADERS, json={
        "request_id": str(uuid4()),
        "allow_external": True,
        "messages": [{"role": "user", "content": "hello"}],
    })
    assert response.status_code == 202
    run = session.get(AIRun, UUID(response.json()["id"]))
    run.status = "running"
    run.result = {"content": "partial", "truncated": False}
    charged = run.charged_tokens
    session.flush()
    stopped = client.post(f"{base}/{run.id}/cancel", headers=HEADERS)
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "cancelled"
    assert stopped.json()["result"]["content"] == "partial"
    assert run.charged_tokens == charged
    assert client.post(f"{base}/{run.id}/cancel", headers=HEADERS).json() == stopped.json()
