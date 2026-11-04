from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.domain.task_policy import validate_transition
from app.errors import AppError
from app.models import Goal, Project, Task, TaskTransition, UserProfile

HEADERS = {"Authorization": "Bearer test-token"}


def base(owner):
    return f"/v1/workspaces/{owner.workspace_id}"


def profile_payload(**changes):
    return (
        dict(
            display_name="实践者",
            timezone="Asia/Shanghai",
            background="后端开发",
            direction="FDE",
            weekly_hours=10,
            first_goal_title="首个目标",
        )
        | changes
    )


def test_setup_idempotency_and_settings(api):
    client, session, first, _ = api
    endpoint = base(first) + "/setup"
    for _ in range(2):
        response = client.post(endpoint, headers=HEADERS, json=profile_payload())
        assert response.status_code == 200
        assert response.json()["initialized"] is True
    assert session.scalar(select(func.count()).select_from(Goal)) == 1
    assert session.scalar(select(func.count()).select_from(UserProfile)) == 1
    data = client.get("/v1/profile", headers=HEADERS).json()
    assert data["weekly_minutes"] == 600
    settings = profile_payload(timezone="America/New_York", weekly_hours=0)
    settings.pop("first_goal_title")
    updated = client.put("/v1/profile", headers=HEADERS, json=settings)
    assert updated.status_code == 200
    assert updated.json()["weekly_minutes"] == 0
    assert updated.json()["timezone"] == "America/New_York"
    assert client.get("/v1/me", headers=HEADERS).json()["display_name"] == "实践者"


@pytest.mark.parametrize(
    "changes",
    [
        {"timezone": "not/a/timezone"},
        {"weekly_hours": 40.5},
        {"weekly_hours": 0.3},
        {"weekly_hours": -1},
        {"display_name": " "},
        {"first_goal_date": "2000-01-01"},
    ],
)
def test_invalid_setup_rolls_back(api, changes):
    client, session, first, _ = api
    assert (
        client.post(
            base(first) + "/setup", headers=HEADERS, json=profile_payload(**changes)
        ).status_code
        == 422
    )
    assert session.scalar(select(func.count()).select_from(Goal)) == 0
    assert session.scalar(select(func.count()).select_from(UserProfile)) == 0


def test_template_and_task_project_isolation(api):
    client, session, first, second = api
    goal = client.post(base(first) + "/goals", headers=HEADERS, json={"title": "项目目标"}).json()
    endpoint = base(first) + "/projects/import-system"
    response = client.post(endpoint, headers=HEADERS, json={"goal_id": goal["id"]})
    assert response.status_code == 200
    project = response.json()
    assert client.post(endpoint, headers=HEADERS, json={"goal_id": goal["id"]}).json() == project
    assert client.post(endpoint, headers=HEADERS, json={}).status_code == 409
    assert session.scalar(select(func.count()).select_from(Project)) == 1
    assert session.scalar(select(func.count()).select_from(Task)) == 1
    payload = dict(
        title="项目任务",
        project_id=project["id"],
        goal_id=goal["id"],
        estimate_minutes=20,
        acceptance=["完成"],
        priority=1,
    )
    assert client.post(base(first) + "/tasks", headers=HEADERS, json=payload).status_code == 201
    assert (
        client.post(
            base(first) + "/tasks", headers=HEADERS, json=payload | {"goal_id": None}
        ).status_code
        == 422
    )
    assert (
        client.post(
            base(first) + "/tasks", headers=HEADERS, json=payload | {"priority": 6}
        ).status_code
        == 422
    )
    other = Project(
        workspace_id=second.workspace_id,
        title="私有项目",
        business_problem="私有",
        value_hypothesis="私有",
        acceptance="私有",
    )
    session.add(other)
    session.commit()
    assert client.get(base(first) + f"/projects/{other.id}", headers=HEADERS).status_code == 404
    assert (
        client.get(
            base(first) + "/tasks", headers=HEADERS, params={"project_id": str(other.id)}
        ).status_code
        == 404
    )
    assert (
        client.post(
            base(first) + "/tasks", headers=HEADERS, json=payload | {"project_id": str(other.id)}
        ).status_code
        == 404
    )
    with pytest.raises(IntegrityError), session.begin_nested():
        session.add(
            Task(
                workspace_id=first.workspace_id,
                project_id=other.id,
                title="错误关联",
                estimate_minutes=1,
                remaining_minutes=1,
            )
        )
        session.flush()


def test_state_versions_history_and_archive(api):
    client, session, first, second = api
    endpoint = base(first) + "/tasks"
    task = client.post(
        endpoint,
        headers=HEADERS,
        json={
            "title": "并发验证",
            "estimate_minutes": 30,
            "acceptance": ["通过"],
        },
    ).json()
    command = {"expected_version": task["version"], "target_status": "doing", "reason": ""}
    transition_url = endpoint + f"/{task['id']}/transitions"
    result = client.post(transition_url, headers=HEADERS, json=command)
    assert result.status_code == 200
    assert result.json()["version"] == 2
    assert client.post(transition_url, headers=HEADERS, json=command).status_code == 409
    assert (
        client.post(
            transition_url,
            headers=HEADERS,
            json=command | {"expected_version": 2, "target_status": "done"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            transition_url,
            headers=HEADERS,
            json=command | {"expected_version": 2, "target_status": "archived"},
        ).status_code
        == 422
    )
    result = client.post(
        transition_url,
        headers=HEADERS,
        json=command | {"expected_version": 2, "target_status": "archived", "reason": "范围调整"},
    )
    assert result.status_code == 200
    assert client.get(endpoint, headers=HEADERS).json()["total"] == 0
    assert client.get(endpoint, headers=HEADERS, params={"status": "archived"}).json()["total"] == 1
    assert session.scalar(select(func.count()).select_from(TaskTransition)) == 2
    assert (
        client.post(
            base(second) + f"/tasks/{task['id']}/transitions", headers=HEADERS, json=command
        ).status_code
        == 404
    )
    assert (
        client.post(endpoint + f"/{uuid4()}/transitions", headers=HEADERS, json=command).status_code
        == 404
    )


@pytest.mark.parametrize(
    "current,target",
    [
        ("todo", "doing"),
        ("doing", "blocked"),
        ("blocked", "doing"),
        ("doing", "pending_acceptance"),
        ("pending_acceptance", "doing"),
    ],
)
def test_legal_policy(current, target):
    validate_transition(current, target, "理由")


@pytest.mark.parametrize(
    "current,target",
    [
        ("todo", "done"),
        ("todo", "blocked"),
        ("archived", "doing"),
        ("doing", "todo"),
    ],
)
def test_illegal_policy(current, target):
    with pytest.raises(AppError):
        validate_transition(current, target, "理由")
