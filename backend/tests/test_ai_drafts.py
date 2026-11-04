from uuid import UUID, uuid4

from sqlalchemy import func, select

from app.models import Task
from app.models.ai import AIDraftConfirmation

HEADERS = {"Authorization": "Bearer test-token"}


def setup_request(api):
    client, session, owner, other = api
    base = f"/v1/workspaces/{owner.workspace_id}"
    goal = client.post(f"{base}/goals", headers=HEADERS, json={"title": "AI目标"}).json()
    data = {
        "request_id": str(uuid4()),
        "goal_id": goal["id"],
        "tasks": [{"title": "学习接口", "estimate_minutes": 30, "acceptance": ["能调用"]}],
    }
    return client, session, owner, other, base, data


def test_confirmation_replay_conflict_and_initial_state(api):
    client, session, owner, _, base, data = setup_request(api)
    url = f"{base}/ai/task-drafts/confirm"
    assert client.post(url, json=data).status_code == 401
    first = client.post(url, headers=HEADERS, json=data)
    assert first.status_code == 200
    assert first.json()["count"] == 1
    assert client.post(url, headers=HEADERS, json=data).json() == first.json()
    task = session.get(Task, UUID(first.json()["task_ids"][0]))
    assert task.status == "todo" and task.remaining_minutes == 30
    data["tasks"][0]["title"] = "修改内容"
    assert client.post(url, headers=HEADERS, json=data).status_code == 409
    assert (
        session.scalar(
            select(func.count()).select_from(Task).where(Task.workspace_id == owner.workspace_id)
        )
        == 1
    )


def test_invalid_batch_does_not_write(api):
    client, session, owner, _, base, data = setup_request(api)
    data["tasks"].append({"title": " ", "estimate_minutes": 30, "acceptance": ["通过"]})
    assert (
        client.post(f"{base}/ai/task-drafts/confirm", headers=HEADERS, json=data).status_code == 422
    )
    assert (
        session.scalar(
            select(func.count()).select_from(Task).where(Task.workspace_id == owner.workspace_id)
        )
        == 0
    )
    assert (
        session.scalar(
            select(func.count())
            .select_from(AIDraftConfirmation)
            .where(AIDraftConfirmation.workspace_id == owner.workspace_id)
        )
        == 0
    )


def test_cross_space_goal_and_archived_goal(api):
    client, session, _, other, base, data = setup_request(api)
    from app.models import Goal

    goal = Goal(workspace_id=other.workspace_id, title="私有目标")
    session.add(goal)
    session.flush()
    data["goal_id"] = str(goal.id)
    url = f"{base}/ai/task-drafts/confirm"
    assert client.post(url, headers=HEADERS, json=data).status_code == 404
    data["goal_id"] = str(uuid4())
    assert client.post(url, headers=HEADERS, json=data).status_code == 404


def test_service_failure_rolls_back_entire_batch(api, monkeypatch):
    from app.errors import AppError
    from app.services.tasks import TaskService

    client, session, owner, _, base, data = setup_request(api)
    data["tasks"] *= 2
    original = TaskService.create
    count = 0

    def fail_second(self, task):
        nonlocal count
        count += 1
        if count == 2:
            raise AppError(code="TEST_FAILURE", message="模拟第二条失败", status_code=422)
        return original(self, task)

    monkeypatch.setattr(TaskService, "create", fail_second)
    response = client.post(f"{base}/ai/task-drafts/confirm", headers=HEADERS, json=data)
    assert response.status_code == 422
    assert (
        session.scalar(
            select(func.count()).select_from(Task).where(Task.workspace_id == owner.workspace_id)
        )
        == 0
    )
