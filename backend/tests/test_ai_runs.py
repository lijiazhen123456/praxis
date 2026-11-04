import json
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
    assert client.post(f"{base}/goal-breakdown", headers=HEADERS, json=data).status_code == 429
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


def test_provider_protocol_and_business_rules():
    settings = provider.AISettings(
        _env_file=None, ai_base_url="https://model.example/v1", ai_model="test", ai_api_key="fake"
    )
    data = GenerationInput(goal="学习", background="初学", weekly_hours=1, weeks=1)

    def respond(request):
        body = json.loads(request.content)
        assert body["max_tokens"] == settings.ai_max_output_tokens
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
