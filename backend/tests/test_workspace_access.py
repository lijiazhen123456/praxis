from contextlib import contextmanager

from sqlalchemy import select, text

from app.db import bind_workspace
from app.models import Goal
from app.services import knowledge
from app.services.objects import object_store


def test_account_rotation_and_team_membership(api):
    client, _, _, _ = api

    def register(email):
        response = client.post(
            "/v1/auth/register",
            json={
                "email": email,
                "password": "example-password",
                "display_name": "Tester",
            },
        )
        assert response.status_code == 201, response.text
        return {"Authorization": "Bearer " + response.json()["token"]}

    owner = register("owner-access@test.example")
    member = register("member-access@test.example")
    assert (
        client.post(
            "/v1/auth/login",
            json={
                "email": "owner-access@test.example",
                "password": "example-password",
            },
        ).status_code
        == 200
    )
    personal = client.post("/v1/workspaces", headers=owner, json={"name": "第二个人空间"})
    assert personal.status_code == 201
    team = client.post("/v1/workspaces", headers=owner, json={"name": "Team", "kind": "team"})
    assert team.status_code == 201
    base = "/v1/workspaces/" + team.json()["id"]
    invitation = client.post(
        base + "/invitations", headers=owner, json={"email": "member-access@test.example"}
    )
    assert invitation.status_code == 201, invitation.text
    body = {"token": invitation.json()["token"]}
    assert client.post("/v1/invitations/respond", headers=owner, json=body).status_code == 404
    assert client.post("/v1/invitations/respond", headers=member, json=body).status_code == 200
    assert client.get(base + "/context", headers=member).status_code == 200
    assert client.get(base + "/export", headers=member).status_code == 403
    assert client.get(base + "/members", headers=member).status_code == 403
    rotated = client.post("/v1/auth/rotate", headers=owner)
    assert rotated.status_code == 200
    assert client.get("/v1/me", headers=owner).status_code == 401
    fresh = {"Authorization": "Bearer " + rotated.json()["token"]}
    assert client.post("/v1/auth/logout", headers=fresh).status_code == 204
    assert client.get("/v1/me", headers=fresh).status_code == 401


def test_rls_filters_unscoped_query_on_reused_connection(api):
    _, session, first, second = api
    session.add_all(
        [Goal(workspace_id=space.workspace_id, title="隔离验证") for space in (first, second)]
    )
    session.commit()
    session.info["background"] = False
    for space in (first, second, first):
        bind_workspace(session, space.workspace_id)
        assert session.scalars(select(Goal.workspace_id)).all() == [space.workspace_id]
        session.commit()
    session.info.pop("workspace_scope")
    assert session.scalars(select(Goal.workspace_id)).all() == []
    assert session.scalar(text("SELECT current_setting('praxis.background')")) == ""


def test_read_only_role_and_independent_document_copy(api):
    client, session, first, second = api
    owner = {"Authorization": "Bearer test-token"}
    actor = client.post(
        "/v1/auth/register",
        json={
            "email": "viewer@test.example",
            "password": "example-password",
            "display_name": "Reader",
        },
    ).json()
    viewer = {"Authorization": "Bearer " + actor["token"]}
    session.info["background"] = False
    session.commit()

    team = client.post("/v1/workspaces", headers=owner, json={"name": "资料库", "kind": "team"})
    assert team.status_code == 201
    team_id = team.json()["id"]
    source = f"/v1/workspaces/{first.workspace_id}"
    destination = f"/v1/workspaces/{team_id}"
    invitation = client.post(
        destination + "/invitations",
        headers=owner,
        json={"email": "viewer@test.example", "role": "viewer"},
    )
    assert invitation.status_code == 201
    assert client.get(destination + "/invitations", headers=owner).json()[0]["role"] == "viewer"
    assert (
        client.post(
            "/v1/invitations/respond", headers=viewer, json={"token": invitation.json()["token"]}
        ).status_code
        == 200
    )

    original = b"# independent copy\n\nA document stays readable after the original is deleted."
    response = client.post(
        source + "/documents",
        headers=owner,
        files={"file": ("copy.md", original)},
        data={"title": "资料"},
    )
    assert response.status_code == 200, response.text
    document = response.json()["document"]
    path = f"/documents/{document['id']}"
    assert (
        client.post(
            source + path + "/copy",
            headers=owner,
            json={"destination_workspace_id": str(second.workspace_id)},
        ).status_code
        == 404
    )
    assert (
        client.post(
            source + path + "/copy",
            headers=owner,
            json={"destination_workspace_id": str(first.workspace_id)},
        ).status_code
        == 422
    )

    response = client.post(
        source + path + "/copy", headers=owner, json={"destination_workspace_id": team_id}
    )
    assert response.status_code == 202, response.text
    copied = response.json()["document"]
    assert copied["id"] != document["id"]
    assert copied["object_key"].startswith(team_id.replace("-", ""))
    assert copied["copy_origin"]["source_document_id"] == document["id"]
    repeat = client.post(
        source + path + "/copy", headers=owner, json={"destination_workspace_id": team_id}
    )
    assert repeat.json()["duplicate"] and repeat.json()["document"]["id"] == copied["id"]
    assert len(client.get(destination + "/jobs", headers=owner).json()) == 1

    copy_path = f"/documents/{copied['id']}"
    assert client.get(destination + copy_path + "/download", headers=viewer).content == original
    assert client.get(source + path + "/download", headers=viewer).status_code == 404
    assert (
        client.delete(destination + copy_path, headers=viewer).json()["error"]["code"]
        == "WORKSPACE_READ_ONLY"
    )
    assert client.post(destination + copy_path + "/reparse", headers=viewer).status_code == 403
    assert (
        client.post(
            destination + copy_path + "/copy",
            headers=viewer,
            json={"destination_workspace_id": team_id},
        ).status_code
        == 403
    )
    _, reader = sorted(
        client.get(destination + "/members", headers=owner).json(), key=lambda x: x["role"]
    )
    membership_path = destination + f"/members/{reader['id']}"
    assert client.patch(membership_path, headers=viewer, json={"role": "member"}).status_code == 403
    assert client.patch(membership_path, headers=owner, json={"role": "member"}).status_code == 200
    assert client.post(destination + copy_path + "/reparse", headers=viewer).status_code == 202

    assert client.delete(source + path, headers=owner).status_code == 200
    assert client.get(destination + copy_path + "/download", headers=viewer).content == original
    assert client.delete(membership_path, headers=owner).status_code == 204
    assert client.get(destination + "/documents", headers=viewer).status_code == 404


def test_document_revision_activation_failure_restore_and_delete(api):
    client, session, owner, _ = api
    headers = {"Authorization": "Bearer test-token"}
    base = f"/v1/workspaces/{owner.workspace_id}"
    created = client.post(
        base + "/documents",
        headers=headers,
        files={"file": ("one.md", b"original marker")},
        data={"title": "Revisions"},
    ).json()["document"]
    path = base + f"/documents/{created['id']}"
    versions = path + "/versions"

    class TestWorker:
        @contextmanager
        def begin(self):
            try:
                yield session
                session.commit()
            except Exception:
                session.rollback()
                raise

    def stage(content, filename="next.md", expected=1):
        return client.post(
            versions,
            headers=headers,
            files={"file": (filename, content)},
            data={"expected_revision": str(expected)},
        )

    assert knowledge.worker_once(TestWorker())
    assert client.get(versions, headers=headers).json()["active_revision"] == 1
    rejected = stage(b"  \n ")
    assert rejected.status_code == 202, rejected.text
    assert knowledge.worker_once(TestWorker())
    assert client.get(versions, headers=headers).json()["items"][0]["job_status"] == "failed"
    assert client.get(path + "/download", headers=headers).content == b"original marker"
    assert client.get(versions + "/2/download", headers=headers).status_code == 404

    staged = stage(b"successor marker")
    assert staged.status_code == 202, staged.text
    assert stage(b"successor marker").json() == staged.json()
    assert stage(b"third upload").status_code == 409
    assert client.get(path + "/download", headers=headers).content == b"original marker"
    assert knowledge.worker_once(TestWorker())
    assert client.get(versions, headers=headers).json()["active_revision"] == 3
    assert client.get(path + "/download", headers=headers).content == b"successor marker"
    assert client.get(versions + "/1/download", headers=headers).content == b"original marker"
    assert (
        client.get(base + "/search", headers=headers, params={"q": "original marker"}).json() == []
    )
    assert client.get(base + "/search", headers=headers, params={"q": "successor marker"}).json()
    assert stage(b"third upload").status_code == 409
    assert (
        client.post(base + f"/jobs/{rejected.json()['job_id']}/retry", headers=headers).status_code
        == 409
    )

    rollback = client.post(versions + "/1/restore", headers=headers, json={"expected_revision": 3})
    assert rollback.status_code == 202, rollback.text
    assert knowledge.worker_once(TestWorker())
    assert client.get(versions, headers=headers).json()["active_revision"] == 4
    assert client.get(path + "/download", headers=headers).content == b"original marker"
    assert len(list(object_store().entries())) == 3
    assert client.delete(path, headers=headers).status_code == 200
    assert knowledge.worker_once(TestWorker())
    assert client.get(versions + "/1/download", headers=headers).status_code == 404
    assert list(object_store().entries()) == []
