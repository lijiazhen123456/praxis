from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.config import get_settings
from app.dependencies import SessionDep, WorkspaceDep
from app.models import Goal
from app.models.v0 import ArtifactVersion, CustomSkill, Evidence, GoalSkill, Rating, TaskAcceptance
from app.routers.planning import commit
from app.schemas.evidence import (
    AcceptanceInput,
    CustomSkillInput,
    EvidenceInput,
    LinkArtifact,
    RatingInput,
    SkillInput,
)
from app.services import evidence
from app.services.common import fail, row, scoped, space_lock, task_for
from app.services.objects import object_store

router = APIRouter(prefix="/v1/workspaces/{workspace_id}", tags=["evidence"])


class NoteInput(BaseModel):
    kind: Literal["笔记", "随笔", "提问"]
    title: str = Field(min_length=1, max_length=90)
    content: str = Field(min_length=1, max_length=5000)
    task_id: UUID | None = None


@router.post("/notes", status_code=201)
def create_note(data: NoteInput, context: WorkspaceDep, session: SessionDep):
    def operation():
        if not data.title.strip() or not data.content.strip():
            fail("REQUIRED_FIELD", "标题和正文不能为空")
        if data.task_id:
            task_for(session, context.workspace_id, data.task_id)
        record = evidence.artifact(
            session,
            context.workspace_id,
            f"[{data.kind}] {data.title.strip()}",
            data.content.strip(),
            content=data.content.strip().encode("utf-8"),
        )
        if data.task_id:
            evidence.attach(
                session,
                context.workspace_id,
                EvidenceInput(
                    task_id=data.task_id,
                    artifact_version_id=record["id"],
                    run_result=data.content.strip(),
                ),
            )
        return record

    return commit(session, operation)


@router.post("/artifacts/link")
def link(data: LinkArtifact, context: WorkspaceDep, session: SessionDep):
    return commit(
        session,
        lambda: evidence.artifact(
            session,
            context.workspace_id,
            data.title,
            data.summary,
            uri=str(data.uri),
            previous_id=data.previous_version_id,
        ),
    )


@router.post("/artifacts/upload")
def upload(
    context: WorkspaceDep,
    session: SessionDep,
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form(min_length=1, max_length=100)],
    summary: Annotated[str, Form(min_length=1, max_length=5000)],
    previous_version_id: Annotated[UUID | None, Form()] = None,
):
    if not title.strip() or not summary.strip():
        fail("REQUIRED_FIELD", "标题和摘要不能为空")
    allowed = (".txt", ".md", ".pdf", ".json", ".csv", ".png", ".jpg", ".log")
    if not (file.filename or "").lower().endswith(allowed):
        fail("FILE_TYPE", "仅支持文本、PDF、图片或测试报告文件")
    content = file.file.read(get_settings().max_upload_bytes + 1)
    return commit(
        session,
        lambda: evidence.artifact(
            session,
            context.workspace_id,
            title.strip(),
            summary.strip(),
            content=content,
            previous_id=previous_version_id,
        ),
    )


@router.get("/artifacts")
def artifacts(context: WorkspaceDep, session: SessionDep):
    return [
        row(a)
        for a in session.scalars(
            select(ArtifactVersion)
            .where(ArtifactVersion.workspace_id == context.workspace_id)
            .order_by(ArtifactVersion.created_at.desc())
        )
    ]


@router.get("/artifacts/{version_id}/download")
def download(version_id: UUID, context: WorkspaceDep, session: SessionDep):
    version = scoped(session, ArtifactVersion, context.workspace_id, version_id)
    if not version.object_key:
        fail("LINK_ONLY", "该版本是外部链接，请查看保存的摘要")
    return Response(
        object_store().read(version.object_key, version.sha256),
        media_type="application/octet-stream",
        headers={"Content-Disposition": 'attachment; filename="artifact.bin"'},
    )


@router.post("/evidence")
def attach(data: EvidenceInput, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: evidence.attach(session, context.workspace_id, data))


@router.get("/evidence")
def evidence_list(context: WorkspaceDep, session: SessionDep, task_id: UUID | None = None):
    query = select(Evidence).where(Evidence.workspace_id == context.workspace_id)
    if task_id:
        task_for(session, context.workspace_id, task_id)
        query = query.where(Evidence.task_id == task_id)
    return [row(e) for e in session.scalars(query.order_by(Evidence.created_at.desc()))]


@router.post("/tasks/{task_id}/accept")
def accept(task_id: UUID, data: AcceptanceInput, context: WorkspaceDep, session: SessionDep):
    return commit(
        session,
        lambda: evidence.accept(session, context.workspace_id, context.user_id, task_id, data),
    )


@router.get("/tasks/{task_id}/acceptances")
def acceptance_history(task_id: UUID, context: WorkspaceDep, session: SessionDep):
    task_for(session, context.workspace_id, task_id)
    return [
        row(a)
        for a in session.scalars(
            select(TaskAcceptance).where(
                TaskAcceptance.workspace_id == context.workspace_id,
                TaskAcceptance.task_id == task_id,
            )
        )
    ]


@router.get("/skills")
def skills(context: WorkspaceDep, session: SessionDep):
    return [
        {"code": code, "name": name, "system": True} for code, name in evidence.SKILLS.items()
    ] + [
        row(s) | {"system": False}
        for s in session.scalars(
            select(CustomSkill).where(
                CustomSkill.workspace_id == context.workspace_id, CustomSkill.archived.is_(False)
            )
        )
    ]


@router.post("/skills")
def custom(data: CustomSkillInput, context: WorkspaceDep, session: SessionDep):
    def operation():
        space_lock(session, context.workspace_id)
        existing = session.scalar(
            select(CustomSkill).where(
                CustomSkill.workspace_id == context.workspace_id, CustomSkill.code == data.code
            )
        )
        if existing:
            fail("SKILL_EXISTS", "技能代码已存在", 409)
        item = CustomSkill(workspace_id=context.workspace_id, **data.model_dump())
        session.add(item)
        session.flush()
        return row(item)

    return commit(session, operation)


@router.post("/skills/{skill_id}/archive")
def archive_skill(skill_id: UUID, context: WorkspaceDep, session: SessionDep):
    def operation():
        space_lock(session, context.workspace_id)
        skill = scoped(session, CustomSkill, context.workspace_id, skill_id)
        skill.archived = True
        session.flush()
        return row(skill)

    return commit(session, operation)


@router.post("/goals/{goal_id}/skills")
def bind(goal_id: UUID, data: SkillInput, context: WorkspaceDep, session: SessionDep):
    def operation():
        space_lock(session, context.workspace_id)
        scoped(session, Goal, context.workspace_id, goal_id)
        evidence.validate_skill(session, context.workspace_id, data.skill_code)
        item = session.scalar(
            select(GoalSkill).where(
                GoalSkill.workspace_id == context.workspace_id,
                GoalSkill.goal_id == goal_id,
                GoalSkill.skill_code == data.skill_code,
            )
        )
        if item:
            item.target_level, item.self_level = data.target_level, data.self_level
        else:
            item = GoalSkill(
                workspace_id=context.workspace_id, goal_id=goal_id, **data.model_dump()
            )
            session.add(item)
        session.flush()
        return row(item)

    return commit(session, operation)


@router.get("/goals/{goal_id}/skills")
def gaps(goal_id: UUID, context: WorkspaceDep, session: SessionDep):
    return evidence.skill_gap(session, context.workspace_id, goal_id)


@router.post("/ratings")
def rate(data: RatingInput, context: WorkspaceDep, session: SessionDep):
    def operation():
        space_lock(session, context.workspace_id)
        scoped(session, Evidence, context.workspace_id, data.evidence_id)
        evidence.validate_skill(session, context.workspace_id, data.skill_code)
        item = Rating(
            workspace_id=context.workspace_id, actor_id=context.user_id, **data.model_dump()
        )
        session.add(item)
        session.flush()
        return row(item)

    return commit(session, operation)


@router.get("/ratings")
def ratings(context: WorkspaceDep, session: SessionDep):
    return [
        row(r)
        for r in session.scalars(
            select(Rating)
            .where(Rating.workspace_id == context.workspace_id)
            .order_by(Rating.created_at.desc())
        )
    ]
