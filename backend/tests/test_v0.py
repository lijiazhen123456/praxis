from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.domain.planning import generate, topological
from app.errors import AppError
from app.models import Task
from app.models.v0 import ArtifactVersion, Chunk, Document, Job, StudySession
from app.services import knowledge
from app.services.objects import LocalObjectStore

HEADERS = {"Authorization": "Bearer test-token"}


def base(owner):
    return f"/v1/workspaces/{owner.workspace_id}"


def make_task(client, owner, title="任务", minutes=30):
    response = client.post(
        base(owner) + "/tasks",
        headers=HEADERS,
        json={
            "title": title,
            "estimate_minutes": minutes,
            "acceptance": ["测试通过", "产物可复核"],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def transition(client, owner, task, target, reason="验证操作"):
    response = client.post(
        base(owner) + f"/tasks/{task['id']}/transitions",
        headers=HEADERS,
        json={"expected_version": task["version"], "target_status": target, "reason": reason},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_text_notes_can_support_task_without_upload(api):
    client, _, owner, _ = api
    task = make_task(client, owner)
    result = client.post(
        base(owner) + "/notes",
        headers=HEADERS,
        json={
            "kind": "笔记",
            "title": "实践记录",
            "content": "测试通过并记录实现过程",
            "task_id": task["id"],
        },
    )
    assert result.status_code == 201, result.text
    assert result.json()["object_key"]
    records = client.get(base(owner) + "/evidence", headers=HEADERS).json()
    assert records[0]["artifact_version_id"] == result.json()["id"]
    task = transition(client, owner, task, "doing")
    task = transition(client, owner, task, "pending_acceptance")
    accepted = client.post(
        base(owner) + f"/tasks/{task['id']}/accept",
        headers=HEADERS,
        json={
            "expected_version": task["version"],
            "command_key": str(uuid4()),
            "checks": [True, True],
            "evidence_ids": [records[0]["id"]],
            "reason": "实践已完成",
        },
    )
    assert accepted.status_code == 200, accepted.text


def link_evidence(client, owner, task):
    artifact = client.post(
        base(owner) + "/artifacts/link",
        headers=HEADERS,
        json={
            "title": "测试报告",
            "uri": "https://example.com/report",
            "summary": "运行pytest，所有用例通过",
        },
    )
    assert artifact.status_code == 200, artifact.text
    result = client.post(
        base(owner) + "/evidence",
        headers=HEADERS,
        json={
            "task_id": task["id"],
            "artifact_version_id": artifact.json()["id"],
            "run_result": "2项验收均通过",
        },
    )
    assert result.status_code == 200, result.text
    return result.json(), artifact.json()


def test_plan_budget_cycle_and_stale_confirm(api):
    client, session, owner, _ = api
    a = make_task(client, owner, "前置", 300)
    b = make_task(client, owner, "后续", 300)
    endpoint = base(owner)
    result = client.post(
        f"{endpoint}/tasks/{b['id']}/dependencies", headers=HEADERS, json={"depends_on_id": a["id"]}
    )
    assert result.status_code == 200
    assert (
        client.post(
            f"{endpoint}/tasks/{a['id']}/dependencies",
            headers=HEADERS,
            json={"depends_on_id": b["id"]},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{endpoint}/tasks/{a['id']}/dependencies",
            headers=HEADERS,
            json={"depends_on_id": a["id"]},
        ).status_code
        == 422
    )
    monday = datetime.now(UTC).date()
    monday -= timedelta(days=monday.weekday())
    response = client.post(
        endpoint + "/plans/draft",
        headers=HEADERS,
        json={"week_start": monday.isoformat(), "budget_minutes": 600},
    )
    assert response.status_code == 200, response.text
    plan = response.json()
    assert plan["draft"]["capacity_minutes"] == 480
    assert plan["draft"]["selected"] == [a["id"]]
    confirm = f"{endpoint}/plans/{plan['id']}/confirm"
    assert (
        client.post(
            confirm, headers=HEADERS, json={"expected_version": plan["version"]}
        ).status_code
        == 200
    )
    home = client.get(endpoint + "/home", headers=HEADERS).json()
    assert home["next_task"]["id"] == a["id"]
    # 修改任务后，旧草稿不能确认；已确认修订仍保留。
    a = transition(client, owner, a, "doing")
    assert (
        client.post(
            confirm, headers=HEADERS, json={"expected_version": plan["version"] + 1}
        ).status_code
        == 409
    )
    newer = client.post(
        endpoint + "/plans/draft",
        headers=HEADERS,
        json={
            "week_start": monday.isoformat(),
            "budget_minutes": 0,
            "expected_version": plan["version"] + 1,
        },
    ).json()
    assert newer["status"] == "draft"
    assert newer["draft"]["violations"]
    assert newer["confirmed"]["draft"]["selected"] == [a["id"]]
    assert (
        client.get(endpoint + "/plans", headers=HEADERS).json()[0]["confirmed"]
        == newer["confirmed"]
    )
    assert client.get(endpoint + "/home", headers=HEADERS).json()["confirmed"] == newer["confirmed"]
    assert (
        client.post(
            f"{endpoint}/plans/{newer['id']}/confirm",
            headers=HEADERS,
            json={"expected_version": newer["version"]},
        ).status_code
        == 422
    )
    assert len(client.get(f"{endpoint}/plans/{plan['id']}/revisions", headers=HEADERS).json()) == 1


def test_dependencies_block_start_and_cross_space(api):
    client, session, owner, other = api
    a, b = make_task(client, owner, "A"), make_task(client, owner, "B")
    client.post(
        f"{base(owner)}/tasks/{b['id']}/dependencies",
        headers=HEADERS,
        json={"depends_on_id": a["id"]},
    )
    assert (
        client.post(
            f"{base(owner)}/tasks/{b['id']}/transitions",
            headers=HEADERS,
            json={"expected_version": 1, "target_status": "doing"},
        ).status_code
        == 422
    )
    private = Task(
        workspace_id=other.workspace_id, title="不可见", estimate_minutes=1, remaining_minutes=1
    )
    session.add(private)
    session.commit()
    assert (
        client.post(
            f"{base(owner)}/tasks/{a['id']}/dependencies",
            headers=HEADERS,
            json={"depends_on_id": str(private.id)},
        ).status_code
        == 404
    )


def test_entity_deletion_protects_dependencies_and_keeps_audit_history(api):
    client, _, owner, other = api
    endpoint = base(owner)
    parent = make_task(client, owner, "前置任务")
    child = make_task(client, owner, "后续任务")
    child_url = f"{endpoint}/tasks/{child['id']}"
    parent_url = f"{endpoint}/tasks/{parent['id']}"
    dependency = {"depends_on_id": parent["id"]}
    assert client.post(child_url + "/dependencies", headers=HEADERS, json=dependency).is_success
    command = {"expected_version": 1, "reason": "学习范围调整"}
    assert client.request("DELETE", parent_url, headers=HEADERS, json=command).status_code == 409
    rejected = client.request(
        "DELETE",
        f"{base(other)}/tasks/{child['id']}",
        headers=HEADERS,
        json=command,
    )
    assert rejected.status_code == 404
    deleted = client.request("DELETE", child_url, headers=HEADERS, json=command)
    assert deleted.status_code == 200 and deleted.json()["deleted_at"]
    assert (
        client.request("DELETE", child_url, headers=HEADERS, json=command).json() == deleted.json()
    )
    assert client.get(child_url, headers=HEADERS).status_code == 404
    assert client.get(endpoint + "/dependencies", headers=HEADERS).json() == []
    assert client.request("DELETE", parent_url, headers=HEADERS, json=command).status_code == 200
    exported = client.get(endpoint + "/export", headers=HEADERS).json()["tables"]["tasks"]
    assert all(
        row["deletion_reason"] == command["reason"] and row["deleted_at"] for row in exported
    )


def test_session_one_open_idempotent_end(api):
    client, session, owner, _ = api
    a, b = make_task(client, owner, "A"), make_task(client, owner, "B")
    a, b = transition(client, owner, a, "doing"), transition(client, owner, b, "doing")
    endpoint = base(owner)
    opened = client.post(
        endpoint + "/sessions/start", headers=HEADERS, json={"task_id": a["id"]}
    ).json()
    assert (
        client.post(
            endpoint + "/sessions/start", headers=HEADERS, json={"task_id": a["id"]}
        ).json()["id"]
        == opened["id"]
    )
    assert (
        client.post(
            endpoint + "/sessions/start", headers=HEADERS, json={"task_id": b["id"]}
        ).status_code
        == 409
    )
    record = session.get(StudySession, opened["id"])
    record.started_at = datetime.now(UTC) - timedelta(minutes=5)
    session.commit()
    end = endpoint + f"/sessions/{opened['id']}/end"
    assert client.post(end, headers=HEADERS, json={"confirmed": False}).status_code == 422
    first = client.post(end, headers=HEADERS, json={"confirmed": True}).json()
    assert first["minutes"] == 5
    assert client.post(end, headers=HEADERS, json={"confirmed": True}).json() == first
    task_url = f"{endpoint}/tasks/{a['id']}"
    task = client.get(task_url, headers=HEADERS).json()
    assert task["remaining_minutes"] == 25
    assert task["version"] == a["version"] + 1
    assert (
        client.patch(
            task_url,
            headers=HEADERS,
            json={
                "title": "A",
                "estimate_minutes": 24,
                "remaining_minutes": 25,
                "acceptance": ["测试通过"],
                "expected_version": task["version"],
            },
        ).status_code
        == 422
    )
    next_monday = datetime.now(UTC).date()
    next_monday += timedelta(days=7 - next_monday.weekday())
    response = client.put(
        "/v1/profile",
        headers=HEADERS,
        json={
            "display_name": "学习者",
            "direction": "实战练习",
            "weekly_hours": 2.5,
        },
    )
    assert response.status_code == 200
    plan = client.post(
        endpoint + "/plans/draft", headers=HEADERS, json={"week_start": next_monday.isoformat()}
    ).json()
    assert plan["budget_minutes"] == 150
    assert plan["draft"]["used_minutes"] == 25 + b["remaining_minutes"]


def test_evidence_acceptance_versions_and_rating(api):
    client, session, owner, other = api
    endpoint = base(owner)
    goal = client.post(endpoint + "/goals", headers=HEADERS, json={"title": "能力目标"}).json()
    task = client.post(
        endpoint + "/tasks",
        headers=HEADERS,
        json={
            "title": "工程任务",
            "goal_id": goal["id"],
            "estimate_minutes": 20,
            "acceptance": ["产物可运行"],
        },
    ).json()
    task = transition(client, owner, task, "doing")
    assert (
        client.post(
            f"{endpoint}/tasks/{task['id']}/transitions",
            headers=HEADERS,
            json={"expected_version": task["version"], "target_status": "pending_acceptance"},
        ).status_code
        == 422
    )
    ev, artifact = link_evidence(client, owner, task)
    task = transition(client, owner, task, "pending_acceptance")
    command = {
        "expected_version": task["version"],
        "command_key": str(uuid4()),
        "checks": [True],
        "evidence_ids": [ev["id"]],
        "reason": "逐条复核完成",
    }
    accept = f"{endpoint}/tasks/{task['id']}/accept"
    assert (
        client.post(accept, headers=HEADERS, json=command | {"checks": [False]}).status_code == 422
    )
    response = client.post(accept, headers=HEADERS, json=command)
    assert response.status_code == 200, response.text
    assert client.post(accept, headers=HEADERS, json=command).json() == response.json()
    assert (
        client.post(accept, headers=HEADERS, json=command | {"reason": "不同内容"}).status_code
        == 409
    )
    done = client.get(f"{endpoint}/tasks/{task['id']}", headers=HEADERS).json()
    assert done["status"] == "done" and done["remaining_minutes"] == 0
    newer = client.post(
        endpoint + "/artifacts/link",
        headers=HEADERS,
        json={
            "title": "修订报告",
            "uri": "https://example.com/report2",
            "summary": "更新但保留旧版本",
            "previous_version_id": artifact["id"],
        },
    ).json()
    assert newer["revision"] == 2
    assert session.get(ArtifactVersion, artifact["id"]).revision == 1
    rating = client.post(
        endpoint + "/ratings",
        headers=HEADERS,
        json={
            "evidence_id": ev["id"],
            "skill_code": "C04",
            "level": 2,
            "reason": "可以复现并解释实现",
            "rubric_version": "manual-v1",
        },
    )
    assert rating.status_code == 200
    gaps = client.get(f"{endpoint}/goals/{goal['id']}/skills", headers=HEADERS).json()
    assert gaps[0]["verified_level"] == 2
    assert (
        client.get(
            f"{base(other)}/artifacts/{artifact['id']}/download", headers=HEADERS
        ).status_code
        == 404
    )


def test_upload_objects_and_path_traversal(api):
    client, session, owner, _ = api
    endpoint = base(owner)
    response = client.post(
        endpoint + "/artifacts/upload",
        headers=HEADERS,
        files={"file": ("../report.txt", b"test report", "text/plain")},
        data={"title": "报告", "summary": "运行结果"},
    )
    assert response.status_code == 200, response.text
    artifact = response.json()
    assert ".." not in artifact["object_key"]
    download = client.get(f"{endpoint}/artifacts/{artifact['id']}/download", headers=HEADERS)
    assert download.content == b"test report"
    with pytest.raises(AppError):
        LocalObjectStore().path("../../.env")
    assert (
        client.post(
            endpoint + "/artifacts/upload",
            headers=HEADERS,
            files={"file": ("bad.exe", b"x")},
            data={"title": "报告", "summary": "运行结果"},
        ).status_code
        == 422
    )


def test_ingest_search_retry_delete(api):
    client, session, owner, other = api
    endpoint = base(owner)
    content = "# 计划\n每周预算10小时，预留20%缓冲。\n额度上限480分钟。".encode()
    payload = {"title": "规划笔记"}
    response = client.post(
        endpoint + "/documents",
        headers=HEADERS,
        files={"file": ("notes.md", content)},
        data=payload,
    )
    assert response.status_code == 200, response.text
    document_id, job_id = response.json()["document"]["id"], response.json()["job_id"]
    duplicate = client.post(
        endpoint + "/documents",
        headers=HEADERS,
        files={"file": ("notes.md", content)},
        data=payload,
    ).json()
    assert duplicate["duplicate"] is True
    assert client.get(endpoint + "/search", headers=HEADERS, params={"q": "480"}).json() == []
    acquired = knowledge.claim(session)
    session.commit()
    assert str(acquired[0]) == job_id
    knowledge.process(session, *acquired)
    session.commit()
    result = client.get(endpoint + "/search", headers=HEADERS, params={"q": "480"}).json()
    assert result[0]["locator"]["line_start"] == 1
    assert result[0]["document_id"] == document_id
    assert (
        client.get(base(other) + "/search", headers=HEADERS, params={"q": "480"}).status_code == 404
    )
    assert len(client.get(endpoint + "/search", headers=HEADERS, params={"q": "%"}).json()) == 1
    assert client.get(endpoint + "/search", headers=HEADERS, params={"q": "_"}).json() == []
    assert client.delete(endpoint + f"/documents/{document_id}", headers=HEADERS).status_code == 200
    assert client.get(endpoint + "/search", headers=HEADERS, params={"q": "480"}).json() == []
    assert (
        client.get(endpoint + f"/documents/{document_id}/download", headers=HEADERS).status_code
        == 404
    )
    deletion = knowledge.claim(session)
    session.commit()
    knowledge.process(session, *deletion)
    session.commit()
    assert session.get(Document, document_id).object_key is None
    assert session.scalar(select(func.count()).select_from(Chunk)) == 0


def test_review_snapshot_and_manual_evaluation(api):
    client, session, owner, _ = api
    endpoint = base(owner)
    monday = datetime.now(UTC).date()
    monday -= timedelta(days=monday.weekday())
    request = {"week_start": monday.isoformat(), "request_id": str(uuid4())}
    draft = client.post(endpoint + "/reviews/draft", headers=HEADERS, json=request)
    assert draft.status_code == 200, draft.text
    review = draft.json()
    assert client.post(endpoint + "/reviews/draft", headers=HEADERS, json=request).json() == review
    conflict = client.post(
        endpoint + "/reviews/draft", headers=HEADERS, json=request | {"timezone": "UTC"}
    )
    assert conflict.status_code == 409
    command = {
        "expected_version": review["version"],
        "summary": "完成基础闭环，继续自用观察",
        "next_actions": ["修复一个阻塞"],
    }
    confirmed = client.post(
        f"{endpoint}/reviews/{review['id']}/confirm", headers=HEADERS, json=command
    )
    assert confirmed.status_code == 200
    assert (
        client.post(
            f"{endpoint}/reviews/{review['id']}/confirm",
            headers=HEADERS,
            json=command | {"expected_version": review["version"] + 1},
        ).status_code
        == 409
    )
    cases = [
        {
            "case_id": "permissions",
            "requirement": "F14",
            "expected": "跨空间拒绝",
            "actual": "拒绝",
            "status": "pass",
            "reason": "实际验证",
            "critical": True,
        },
        {
            "case_id": "restore",
            "requirement": "F14",
            "expected": "恢复通过",
            "status": "na",
            "reason": "尚未演练",
            "critical": True,
        },
    ]
    evaluated = client.post(
        endpoint + "/evaluations",
        headers=HEADERS,
        json={"title": "V0验收", "dataset_version": "v1", "cases": cases},
    ).json()
    assert evaluated["report"]["pass_rate"] == 1
    assert evaluated["report"]["release_allowed"] is False
    assert evaluated["report"]["critical_failed"] == ["restore"]
    exported = client.get(endpoint + "/export", headers=HEADERS)
    assert exported.status_code == 200
    assert "local_access_token" not in exported.text and "db_password" not in exported.text


def test_pure_rules_empty_and_cycle():
    assert generate({}, [], 0)["used_minutes"] == 0
    nodes = {
        key: {"priority": 3, "created_at": "2026-01-01", "status": "todo", "remaining_minutes": 10}
        for key in ["a", "b"]
    }
    with pytest.raises(AppError):
        topological(nodes, [("a", "b"), ("b", "a")])
    assert generate(nodes, [], 600)["capacity_minutes"] == 480


def test_worker_lease_fencing_and_retry(api):
    client, session, owner, _ = api
    endpoint = base(owner)
    response = client.post(
        endpoint + "/documents",
        headers=HEADERS,
        files={"file": ("lease.txt", b"controlled text")},
        data={"title": "租约测试"},
    ).json()
    acquired = knowledge.claim(session)
    session.commit()
    job = session.get(Job, acquired[0])
    job.lease_until = datetime.now(UTC) - timedelta(seconds=1)
    session.commit()
    taken = knowledge.claim(session)
    session.commit()
    assert taken[1] != acquired[1]
    knowledge.process(session, *acquired)
    session.commit()
    assert session.scalar(select(func.count()).select_from(Chunk)) == 0
    knowledge.process(session, *taken)
    session.commit()
    assert session.scalar(select(func.count()).select_from(Chunk)) == 1
    knowledge.process(session, *taken)
    session.commit()
    assert session.scalar(select(func.count()).select_from(Chunk)) == 1
    document = session.get(Document, response["document"]["id"])
    assert document.active_version == 1


def test_real_concurrent_dependencies_and_versions(test_engine):
    from concurrent.futures import ThreadPoolExecutor

    from sqlalchemy import delete
    from sqlalchemy.orm import sessionmaker

    from app.models import Base
    from app.repositories.tasks import TaskRepository
    from app.schemas.tasks import TaskTransitionInput
    from app.services.bootstrap import bootstrap_personal
    from app.services.planning import dependency
    from app.services.tasks import TaskService

    factory = sessionmaker(test_engine, expire_on_commit=False, info={"background": True})
    with factory.begin() as session:
        owner = bootstrap_personal(
            session,
            email=f"concurrent-{uuid4().hex}@test.example",
            display_name="并发测试",
            workspace_name="并发空间",
        )
        a = Task(
            workspace_id=owner.workspace_id, title="A", estimate_minutes=10, remaining_minutes=10
        )
        b = Task(
            workspace_id=owner.workspace_id, title="B", estimate_minutes=10, remaining_minutes=10
        )
        session.add_all([a, b])
    try:

        def add_edge(pair):
            try:
                with factory.begin() as session:
                    dependency(session, owner.workspace_id, *pair)
                return "ok"
            except AppError as error:
                return error.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            result = list(pool.map(add_edge, [(a.id, b.id), (b.id, a.id)]))
        assert sorted(result) == ["DEPENDENCY_CYCLE", "ok"]
        # 移除依赖后对同一初始版本发两次真实并发命令。
        from app.models.v0 import TaskDependency

        with factory.begin() as session:
            session.execute(
                delete(TaskDependency).where(TaskDependency.workspace_id == owner.workspace_id)
            )

        def start(_):
            try:
                with factory.begin() as session:
                    TaskService(TaskRepository(session, owner.workspace_id)).transition(
                        a.id,
                        TaskTransitionInput(expected_version=1, target_status="doing"),
                        owner.user_id,
                    )
                return "ok"
            except AppError as error:
                return error.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            result = list(pool.map(start, range(2)))
        assert sorted(result) == ["TASK_VERSION_CONFLICT", "ok"]
    finally:
        with factory.begin() as session:
            for table in reversed(Base.metadata.sorted_tables):
                if "workspace_id" in table.c:
                    session.execute(delete(table).where(table.c.workspace_id == owner.workspace_id))
                elif table.name == "workspaces":
                    session.execute(delete(table).where(table.c.id == owner.workspace_id))
                elif table.name == "users":
                    session.execute(delete(table).where(table.c.id == owner.user_id))


def test_edit_goal_task_and_archive_filters(api):
    client, session, owner, _ = api
    endpoint = base(owner)
    goal = client.post(endpoint + "/goals", headers=HEADERS, json={"title": "可编辑目标"}).json()
    edit = {
        "title": "已暂停目标",
        "description": "调整范围",
        "target_date": None,
        "status": "paused",
        "expected_version": goal["version"],
    }
    assert (
        client.patch(
            endpoint + f"/goals/{goal['id']}",
            headers=HEADERS,
            json=edit | {"target_date": "2000-01-01"},
        ).status_code
        == 422
    )
    result = client.patch(endpoint + f"/goals/{goal['id']}", headers=HEADERS, json=edit)
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "paused"
    assert (
        client.patch(endpoint + f"/goals/{goal['id']}", headers=HEADERS, json=edit).status_code
        == 409
    )
    archived = client.patch(
        endpoint + f"/goals/{goal['id']}",
        headers=HEADERS,
        json=edit | {"status": "archived", "expected_version": 2},
    )
    assert archived.status_code == 200
    assert client.get(endpoint + "/goals", headers=HEADERS).json()["total"] == 0
    assert (
        client.get(endpoint + "/goals", headers=HEADERS, params={"status": "archived"}).json()[
            "total"
        ]
        == 1
    )
    task = make_task(client, owner)
    command = {
        "title": "重新估时",
        "description": "发现额外工作",
        "goal_id": None,
        "project_id": None,
        "estimate_minutes": 45,
        "remaining_minutes": 45,
        "priority": 2,
        "acceptance": ["通过"],
        "expected_version": task["version"],
    }
    result = client.patch(endpoint + f"/tasks/{task['id']}", headers=HEADERS, json=command)
    assert result.status_code == 200, result.text
    assert result.json()["remaining_minutes"] == 45
    assert (
        client.patch(endpoint + f"/tasks/{task['id']}", headers=HEADERS, json=command).status_code
        == 409
    )


def test_docx_upload_search_and_original_filename(api):
    from io import BytesIO
    from urllib.parse import unquote
    from zipfile import ZipFile

    client, session, owner, _ = api
    endpoint = base(owner)
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr(
            "word/document.xml",
            """
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
              <w:body>
                <w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr>
                  <w:r><w:t>中文学习计划</w:t></w:r></w:p>
                <w:tbl>
                  <w:tr><w:trPr><w:tblHeader/></w:trPr><w:tc><w:p><w:r><w:t>学习预算</w:t></w:r></w:p></w:tc></w:tr>
                  <w:tr><w:tc><w:p><w:r><w:t>每周480分钟</w:t></w:r></w:p></w:tc></w:tr>
                </w:tbl>
              </w:body>
            </w:document>
        """,
        )
    filename = "原始学习计划.docx"
    response = client.post(
        endpoint + "/documents",
        headers=HEADERS,
        files={"file": (filename, buffer.getvalue())},
        data={"title": "自定义标题"},
    )
    assert response.status_code == 200, response.text
    document = response.json()["document"]
    assert document["original_filename"] == filename
    assert document["title"] == "自定义标题"
    acquired = knowledge.claim(session)
    session.commit()
    knowledge.process(session, *acquired)
    session.commit()
    result = client.get(endpoint + "/search", headers=HEADERS, params={"q": "480"}).json()
    assert result[0]["content"] == "每周480分钟"
    from app.services.knowledge_ai import cite_quote

    locator = cite_quote(result[0], "每周480分钟")["locator"]["word_location"]
    assert locator == {
        "paragraph": 3,
        "headings": ["中文学习计划"],
        "table": 1,
        "row": 2,
        "column": 1,
        "table_headers": ["学习预算"],
    }
    reparse_url = endpoint + f"/documents/{document['id']}/reparse"
    queued = client.post(reparse_url, headers=HEADERS)
    assert queued.status_code == 202
    assert client.post(reparse_url, headers=HEADERS).json()["id"] == queued.json()["id"]
    assert (
        client.get(endpoint + "/search", headers=HEADERS, params={"q": "480"}).json()[0][
            "document_version"
        ]
        == 1
    )
    acquired = knowledge.claim(session)
    session.commit()
    knowledge.process(session, *acquired)
    session.commit()
    assert (
        client.get(endpoint + "/search", headers=HEADERS, params={"q": "480"}).json()[0][
            "document_version"
        ]
        == 2
    )
    download = client.get(endpoint + f"/documents/{document['id']}/download", headers=HEADERS)
    assert download.content == buffer.getvalue()
    assert filename in unquote(download.headers["content-disposition"])


def test_daily_summary_is_dated_private_and_keeps_creation_time(api):
    from datetime import date

    from app.db import bind_workspace
    from app.models.daily_summary import DailySummary

    client, session, owner, other = api
    path = base(owner) + "/daily-summaries/2026-11-25"
    bind_workspace(session, owner.workspace_id)
    session.add(
        DailySummary(
            workspace_id=owner.workspace_id,
            actor_id=other.user_id,
            day=date(2026, 11, 25),
            content={"remarks": "private"},
        )
    )
    session.flush()
    assert client.get(path, headers=HEADERS).json() is None
    assert client.put(path, headers=HEADERS, json={}).status_code == 422
    assert (
        client.put(
            path, headers=HEADERS, json={"study_minutes": 1440, "exercise_minutes": 1}
        ).status_code
        == 422
    )
    first = client.put(path, headers=HEADERS, json={"career": "SQL", "study_minutes": 40})
    assert first.status_code == 200, first.text
    second = client.put(path, headers=HEADERS, json={"exam": "架构", "mood": "good"}).json()
    assert second["created_at"] == first.json()["created_at"]
    assert client.get(path, headers=HEADERS).json() == second
    assert client.get(base(owner) + "/daily-summaries/2026-11-26", headers=HEADERS).json() is None
    exported = client.get(base(owner) + "/export", headers=HEADERS)
    assert exported.status_code == 200 and "private" not in exported.text
