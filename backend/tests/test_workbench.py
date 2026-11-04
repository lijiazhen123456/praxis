from uuid import uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.models import Goal, Task, User, Workspace
from app.services.bootstrap import bootstrap_personal

HEADERS = {"Authorization": "Bearer test-token"}


def url(owner, kind):
    return f"/v1/workspaces/{owner.workspace_id}/{kind}"


def test_create_list_detail_and_auth(api):
    client, _, owner, _ = api
    goals = url(owner, "goals")
    assert client.get(goals).status_code == 401
    response = client.post(goals, headers=HEADERS, json={"title": "目标"})
    assert response.status_code == 201
    goal = response.json()
    assert client.get(f"{goals}/{goal['id']}", headers=HEADERS).json() == goal
    page = client.get(goals, headers=HEADERS).json()
    assert page["total"] == 1 and page["page_size"] == 20
    tasks = url(owner, "tasks")
    response = client.post(
        tasks,
        headers=HEADERS,
        json={
            "title": "任务",
            "goal_id": goal["id"],
            "estimate_minutes": 30,
            "acceptance": [" 验证通过 "],
        },
    )
    assert response.status_code == 201
    task = response.json()
    assert task["status"] == "todo" and task["remaining_minutes"] == 30
    assert task["acceptance"] == ["验证通过"]
    assert client.get(f"{tasks}/{task['id']}", headers=HEADERS).json() == task
    assert client.get(tasks, headers=HEADERS).json()["total"] == 1
    assert client.get(goals, headers=HEADERS, params={"page_size": 101}).status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {"title": " "},
        {"title": "x" * 101},
        {"title": "目标", "description": "x" * 2001},
        {"title": "目标", "target_date": "2000-01-01"},
    ],
)
def test_invalid_goals(api, payload):
    client, _, owner, _ = api
    result = client.post(url(owner, "goals"), headers=HEADERS, json=payload)
    assert result.status_code == 422
    assert result.json()["request_id"] == result.headers["X-Request-ID"]


@pytest.mark.parametrize(
    "change",
    [
        {"estimate_minutes": 0},
        {"estimate_minutes": -1},
        {"estimate_minutes": True},
        {"acceptance": []},
        {"acceptance": [" "]},
        {"status": "done"},
        {"remaining_minutes": 0},
        {"workspace_id": str(uuid4())},
    ],
)
def test_invalid_tasks(api, change):
    client, _, owner, _ = api
    payload = {"title": "任务", "estimate_minutes": 30, "acceptance": ["通过"]}
    result = client.post(url(owner, "tasks"), headers=HEADERS, json=payload | change)
    assert result.status_code == 422
    assert client.get(url(owner, "tasks"), headers=HEADERS).json()["total"] == 0


def test_space_isolation_and_foreign_key(api):
    client, session, first, second = api
    goal = Goal(workspace_id=second.workspace_id, title="B私有目标")
    task = Task(
        workspace_id=second.workspace_id,
        title="B私有任务",
        estimate_minutes=10,
        remaining_minutes=10,
    )
    session.add_all([goal, task])
    session.commit()
    for kind, obj in (("goals", goal), ("tasks", task)):
        assert client.get(url(second, kind), headers=HEADERS).status_code == 404
        assert client.get(f"{url(first, kind)}/{obj.id}", headers=HEADERS).status_code == 404
        assert client.get(url(first, kind), headers=HEADERS).json()["total"] == 0
    result = client.post(
        url(first, "tasks"),
        headers=HEADERS,
        json={
            "title": "错误关联",
            "goal_id": str(goal.id),
            "estimate_minutes": 10,
            "acceptance": ["通过"],
        },
    )
    assert result.status_code == 404
    assert client.get(url(first, "tasks"), headers=HEADERS).json()["total"] == 0
    with pytest.raises(IntegrityError), session.begin_nested():
        session.add(
            Task(
                workspace_id=first.workspace_id,
                goal_id=goal.id,
                title="绕过服务层",
                estimate_minutes=10,
                remaining_minutes=10,
            )
        )
        session.flush()


def test_bootstrap_idempotency_and_rollback(api):
    _, session, first, _ = api
    again = bootstrap_personal(
        session, email="A@test.example", display_name="新名字", workspace_name="新名字"
    )
    assert again == first
    assert (
        session.scalar(
            select(func.count())
            .select_from(Workspace)
            .where(Workspace.personal_owner_id == first.user_id)
        )
        == 1
    )
    with pytest.raises(RuntimeError), session.begin_nested():
        bootstrap_personal(
            session, email="rollback@test.example", display_name="R", workspace_name="R"
        )
        raise RuntimeError("模拟初始化中断")
    assert session.scalar(select(User).where(User.email == "rollback@test.example")) is None


def test_failed_goal_command_rolls_back(api, monkeypatch):
    from app.services.goals import GoalService

    client, _, owner, _ = api
    original = GoalService.create

    def fail_after_insert(self, data, user_id=None):
        original(self, data, user_id)
        raise RuntimeError("模拟插入后失败")

    monkeypatch.setattr(GoalService, "create", fail_after_insert)
    response = client.post(url(owner, "goals"), headers=HEADERS, json={"title": "应回滚"})
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert client.get(url(owner, "goals"), headers=HEADERS).json()["total"] == 0


def test_application_role_is_not_schema_owner(api):
    _, session, _, _ = api
    assert not session.scalar(text("SELECT has_schema_privilege(current_user, 'app', 'CREATE')"))
    assert session.scalar(text("SELECT has_table_privilege(current_user, 'app.tasks', 'INSERT')"))
