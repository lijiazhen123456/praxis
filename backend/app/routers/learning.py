from itertools import islice
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import Field
from sqlalchemy import select

from app.dependencies import SessionDep, WorkspaceDep
from app.models.ai import AIRun
from app.models.learning import LearningPlan, LearningSource
from app.routers.planning import commit
from app.services import exam_agent, exam_resources
from app.services import learning_exam as exam
from app.services import learning_plans as service
from app.services.common import fail, space_lock
from app.services.objects import stream_object

router = APIRouter(prefix="/v1/workspaces/{workspace_id}/learning-plans", tags=["learning"])


@router.get("")
def listing(
    context: WorkspaceDep, session: SessionDep, kind: Literal["career", "exam"] | None = None
):
    query = select(LearningPlan).where(
        LearningPlan.workspace_id == context.workspace_id,
        LearningPlan.actor_id == context.user_id,
        LearningPlan.status != "archived",
    )
    if kind:
        query = query.where(LearningPlan.kind == kind)
    return [
        service.public(session, plan)
        for plan in session.scalars(query.order_by(LearningPlan.created_at.desc()).limit(100))
    ]


@router.post("", status_code=201)
def create(body: service.PlanCreate, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.create(session, context, body))


@router.get("/review-queue")
def review_queue(context: WorkspaceDep, session: SessionDep):
    return service.review_queue(session, context)


@router.get("/study-library")
def study_library(context: WorkspaceDep, session: SessionDep, q: str = Query("", max_length=120)):
    plans = session.scalars(
        select(LearningPlan)
        .where(
            LearningPlan.workspace_id == context.workspace_id,
            LearningPlan.actor_id == context.user_id,
        )
        .order_by(LearningPlan.updated_at.desc())
        .limit(100)
    )
    points = {}
    for plan in plans:
        for point in service.knowledge_points(plan):
            haystack = f"{point['module']} {point['title']} {point['content']}"
            entry = points.setdefault(
                point["id"],
                {
                    "id": point["id"],
                    "title": point["title"],
                    "module": point["module"],
                    "matches": False,
                    "versions": [],
                },
            )
            entry["matches"] |= q.casefold() in haystack.casefold()
            versions = entry["versions"]
            if len(versions) < 20 and not any(
                old["content"] == point["content"]
                and old["sources"] == point["sources"]
                and old["plan"] == point["plan"]
                for old in versions
            ):
                versions.append(point)
    return [
        {key: value for key, value in point.items() if key != "matches"}
        for point in points.values()
        if point["matches"]
    ][:300]


@router.post("/{plan_id}/sprint-agent", status_code=202)
def start_sprint_agent(
    plan_id: UUID,
    body: exam_agent.SprintRequest,
    context: WorkspaceDep,
    session: SessionDep,
):
    return commit(session, lambda: exam_agent.enqueue(session, context, plan_id, body))


@router.get("/{plan_id}/sprint-agent")
def sprint_agent_history(plan_id: UUID, context: WorkspaceDep, session: SessionDep):
    service.owned(session, context, plan_id)
    return [
        exam_agent.public(run)
        for run in session.scalars(
            select(AIRun)
            .where(
                AIRun.workspace_id == context.workspace_id,
                AIRun.actor_id == context.user_id,
                AIRun.prompt_version == exam_agent.PROMPT_VERSION,
                AIRun.input["plan_id"].as_string() == str(plan_id),
            )
            .order_by(AIRun.created_at.desc())
            .limit(20)
        )
    ]


@router.get("/{plan_id}/sprint-agent/{run_id}")
def sprint_agent_status(
    plan_id: UUID,
    run_id: UUID,
    context: WorkspaceDep,
    session: SessionDep,
):
    return exam_agent.public(exam_agent.get_run(session, context, plan_id, run_id))


@router.get("/{plan_id}/exam")
def exam_state(plan_id: UUID, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: exam.operation(session, context, plan_id, "state"))


@router.get("/{plan_id}/exam-resources")
def find_exam_resources(
    plan_id: UUID,
    context: WorkspaceDep,
    session: SessionDep,
    q: str = Query(min_length=2, max_length=200),
):
    plan = service.owned(session, context, plan_id)
    if plan.kind != "exam":
        fail("EXAM_KIND", "仅考试计划支持备考资料搜索")
    return exam_resources.search(q.strip())


class WebSource(service.StrictModel):
    url: str = Field(min_length=8, max_length=2000)
    expected_version: int = Field(ge=1)


@router.post("/{plan_id}/web-source")
def import_web_source(plan_id: UUID, body: WebSource, context: WorkspaceDep, session: SessionDep):
    check_exam_source(session, context, plan_id, body.expected_version)
    title, markdown = exam_resources.fetch_public_markdown(body.url)
    return save_web_markdown(
        session, context, plan_id, body.expected_version, body.url, title, markdown
    )


@router.post("/{plan_id}/web-snapshot")
def import_web_snapshot(
    plan_id: UUID,
    context: WorkspaceDep,
    session: SessionDep,
    file: Annotated[UploadFile, File()],
    url: Annotated[str, Form(min_length=8, max_length=2000)],
    expected_version: Annotated[int, Form(ge=1)],
):
    from urllib.parse import urlsplit

    check_exam_source(session, context, plan_id, expected_version)
    try:
        location = urlsplit(url.strip())
        valid_url = (
            location.scheme in {"http", "https"}
            and bool(location.hostname)
            and location.username is None
            and location.password is None
        )
    except ValueError:
        valid_url = False
    if not valid_url:
        fail("WEB_URL", "请输入文章原始网页链接")
    filename = (file.filename or "").lower()
    if filename.endswith((".png", ".jpg", ".jpeg", ".webp")):
        content = file.file.read(exam_resources.IMAGE_LIMIT + 1)
        if len(content) > exam_resources.IMAGE_LIMIT:
            fail("WEB_SIZE", "截图不能超过 4 MB，可裁剪分开上传")
        value = exam_resources.image_text(content)
        if not value:
            fail("WEB_EMPTY", "截图未识别出文字，请上传更清晰的图片")
        title = (file.filename or "文章截图").rsplit(".", 1)[0][:140]
        markdown = (
            f"# {title}\n\n原始链接：{url.strip()}\n\n## 截图识别（OCR）\n\n{value[:160000]}\n"
        )
        return save_web_markdown(
            session, context, plan_id, expected_version, url.strip(), title, markdown
        )
    if not filename.endswith((".html", ".htm")):
        fail("WEB_FORMAT", "请选择 HTML 网页或 PNG、JPEG、WebP 截图")
    maximum = 8 * 1024 * 1024
    html = file.file.read(maximum + 1)
    if not html or len(html) > maximum:
        fail("WEB_SIZE", "HTML 文件为空或超过 8 MB")
    title, markdown = exam_resources.article_with_ocr(html, url.strip())
    return save_web_markdown(
        session, context, plan_id, expected_version, url.strip(), title, markdown
    )


def check_exam_source(session, context, plan_id, expected_version):
    plan = service.owned(session, context, plan_id)
    if plan.kind != "exam" or plan.status == "archived":
        fail("EXAM_KIND", "仅未归档的考试计划可导入网页")
    service.version(plan, expected_version)


def save_web_markdown(session, context, plan_id, expected_version, url, title, markdown):
    import hashlib
    import re

    label = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", title).strip()[:80]
    key = hashlib.sha256(url.encode()).hexdigest()[:12]
    return commit(
        session,
        lambda: service.upload(
            session,
            context,
            plan_id,
            expected_version,
            f"{label or '网页资料'}-{key}.md",
            markdown.encode(),
        ),
    )


@router.post("/{plan_id}/exam")
def start_exam(plan_id: UUID, body: exam.ExamStart, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: exam.operation(session, context, plan_id, "start", body))


@router.put("/{plan_id}/exam/{attempt_id}")
def save_exam_answer(
    plan_id: UUID,
    attempt_id: UUID,
    body: exam.ExamAnswer,
    context: WorkspaceDep,
    session: SessionDep,
):
    return commit(
        session, lambda: exam.operation(session, context, plan_id, "answer", body, str(attempt_id))
    )


@router.post("/{plan_id}/exam/{attempt_id}/submit")
def finish_exam(plan_id: UUID, attempt_id: UUID, context: WorkspaceDep, session: SessionDep):
    return commit(
        session,
        lambda: exam.operation(session, context, plan_id, "submit", attempt_id=str(attempt_id)),
    )


@router.get("/{plan_id}/exam-review")
def exam_review(plan_id: UUID, context: WorkspaceDep, session: SessionDep):
    return exam.wrong_items(session, context, plan_id)


@router.post("/{plan_id}/exam-review/{key}")
def review_exam_item(
    plan_id: UUID, key: str, body: exam.ReviewResult, context: WorkspaceDep, session: SessionDep
):
    return commit(session, lambda: exam.review_wrong(session, context, plan_id, key, body))


@router.post("/{plan_id}/review")
def review(plan_id: UUID, body: service.ReviewAnswer, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.review_answer(session, context, plan_id, body))


@router.get("/{plan_id}")
def detail(plan_id: UUID, context: WorkspaceDep, session: SessionDep):
    return service.public(session, service.owned(session, context, plan_id))


@router.get("/{plan_id}/chapter-outline")
def chapter_outline(plan_id: UUID, context: WorkspaceDep, session: SessionDep):
    return service.chapter_outline(session, service.owned(session, context, plan_id))


@router.put("/{plan_id}")
def edit(plan_id: UUID, body: service.PlanEdit, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.edit(session, context, plan_id, body))


@router.delete("/{plan_id}", status_code=204)
def delete_plan(
    plan_id: UUID,
    context: WorkspaceDep,
    session: SessionDep,
    expected_version: int = Query(ge=1),
):
    def operation():
        plan = service.owned(session, context, plan_id, True)
        service.version(plan, expected_version)
        plan.status = "archived"
        plan.version += 1

    commit(session, operation)
    return Response(status_code=204)


@router.post("/{plan_id}/sources")
def upload(
    plan_id: UUID,
    context: WorkspaceDep,
    session: SessionDep,
    file: Annotated[UploadFile, File()],
    expected_version: Annotated[int, Form(ge=1)],
    publish_to_library: Annotated[bool, Form()] = False,
):
    return commit(
        session,
        lambda: service.upload_file(
            session,
            context,
            plan_id,
            expected_version,
            file.filename,
            file.file,
            publish_to_library=publish_to_library,
        ),
    )


@router.delete("/{plan_id}/sources/{source_id}")
def remove_source(
    plan_id: UUID,
    source_id: UUID,
    context: WorkspaceDep,
    session: SessionDep,
    expected_version: int = Query(ge=1),
):
    def operation():
        plan = service.owned(session, context, plan_id, True)
        service.version(plan, expected_version)
        source = session.scalar(
            select(LearningSource).where(
                LearningSource.id == source_id,
                LearningSource.plan_id == plan.id,
                LearningSource.workspace_id == context.workspace_id,
            )
        )
        if not source:
            fail("NOT_ACCESSIBLE", "资料不可访问", 404)
        session.delete(source)
        plan.version += 1
        plan.status = "draft"
        session.flush()
        return service.public(session, plan)

    return commit(session, operation)


@router.put("/{plan_id}/sources/{source_id}")
def replace_source(
    plan_id: UUID,
    source_id: UUID,
    context: WorkspaceDep,
    session: SessionDep,
    file: Annotated[UploadFile, File()],
    expected_version: Annotated[int, Form(ge=1)],
):
    def operation():
        space_lock(session, context.workspace_id)
        plan = service.owned(session, context, plan_id, True)
        service.version(plan, expected_version)
        session.delete(owned_source(plan_id, source_id, context, session))
        session.flush()
        updated = service.upload_file(
            session, context, plan_id, expected_version, file.filename, file.file
        )
        if plan.version == expected_version:
            fail("PLAN_SOURCE_DUPLICATE", "替换文件已在本计划中，请选择另一个文件。", 409)
        return updated

    return commit(session, operation)


def owned_source(plan_id: UUID, source_id: UUID, context: WorkspaceDep, session: SessionDep):
    plan = service.owned(session, context, plan_id)
    source = session.scalar(
        select(LearningSource).where(
            LearningSource.id == source_id,
            LearningSource.plan_id == plan.id,
            LearningSource.workspace_id == context.workspace_id,
        )
    )
    if not source:
        fail("NOT_ACCESSIBLE", "资料不可访问", 404)
    return source


@router.get("/{plan_id}/sources/{source_id}/preview")
def preview(
    plan_id: UUID,
    source_id: UUID,
    context: WorkspaceDep,
    session: SessionDep,
    page: int = Query(default=1, ge=1, le=1_000_000),
):
    return service.source_detail(session, owned_source(plan_id, source_id, context, session), page)


@router.get("/{plan_id}/sources/{source_id}/download")
def download(plan_id: UUID, source_id: UUID, context: WorkspaceDep, session: SessionDep):
    source = owned_source(plan_id, source_id, context, session)
    from urllib.parse import quote

    return StreamingResponse(
        stream_object(source.object_key, source.sha256),
        media_type="application/octet-stream",
        headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(source.filename)},
    )


@router.post("/{plan_id}/generate", status_code=202)
def generate(plan_id: UUID, body: service.Generate, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.enqueue(session, context, plan_id, body))


@router.get("/{plan_id}/runs")
def runs(
    plan_id: UUID,
    context: WorkspaceDep,
    session: SessionDep,
    chapter: str | None = Query(default=None, max_length=100),
    run_id: UUID | None = None,
):
    service.owned(session, context, plan_id)
    query = (
        select(AIRun)
        .where(
            AIRun.workspace_id == context.workspace_id,
            AIRun.actor_id == context.user_id,
            AIRun.prompt_version == service.PROMPT_VERSION,
            AIRun.input["plan_id"].as_string() == str(plan_id),
        )
        .order_by(AIRun.created_at.desc())
    )
    if run_id:
        query = query.where(AIRun.id == run_id)
    if chapter:
        query = query.where(AIRun.input["payload"]["exam_deep"].as_boolean().is_(True))
        matches = (
            run
            for run in session.scalars(query)
            if service.same_exam_chapter(
                run.input.get("payload", {}).get("chapter"),
                chapter,
            )
        )
        return [service.run_public(run) for run in islice(matches, 10)]
    return [service.run_public(run) for run in session.scalars(query.limit(10))]


@router.post("/{plan_id}/confirm")
def confirm(plan_id: UUID, body: service.Confirm, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.confirm(session, context, plan_id, body))


@router.post("/{plan_id}/sync-library")
def sync_library(plan_id: UUID, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.sync_exam_library(session, context, plan_id))


@router.put("/{plan_id}/progress")
def progress(plan_id: UUID, body: service.Progress, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.progress(session, context, plan_id, body))


class CareerSkill(service.Skill):
    expected_version: int = Field(ge=1)


@router.post("/{plan_id}/career-skills")
def add_career_skill(plan_id: UUID, body: CareerSkill, context: WorkspaceDep, session: SessionDep):
    def operation():
        space_lock(session, context.workspace_id)
        plan = service.owned(session, context, plan_id, True)
        service.version(plan, body.expected_version)
        if plan.kind != "career" or not plan.curriculum or plan.status != "active":
            fail("PLAN_CAREER_SKILL", "仅已确认的岗位成长计划支持新增能力")
        skill = service.Skill(
            name=body.name.strip() or body.name, criterion=body.criterion.strip() or body.criterion
        )
        skills = plan.curriculum["skills"]
        if (
            not skill.name.strip()
            or not skill.criterion.strip()
            or any(item["name"].casefold() == skill.name.casefold() for item in skills)
        ):
            fail("PLAN_CAREER_SKILL", "请填写有效的能力与验收标准，且能力名称不能重复")
        if len(skills) >= 10:
            fail("PLAN_CAREER_CAPACITY", "计划最多包含 10 项能力")
        plan.curriculum = {**plan.curriculum, "skills": [*skills, skill.model_dump()]}
        plan.version += 1
        session.flush()
        return service.public(session, plan)

    return commit(session, operation)


@router.post("/{plan_id}/stages/{stage_index}/confirm")
def confirm_stage(
    plan_id: UUID,
    stage_index: int,
    body: service.Confirm,
    context: WorkspaceDep,
    session: SessionDep,
):
    def operation():
        space_lock(session, context.workspace_id)
        plan = service.owned(session, context, plan_id, True)
        service.version(plan, body.expected_version)
        run = session.get(AIRun, body.run_id) if body.run_id else None
        stages = (plan.curriculum or {}).get("stages", [])
        if (
            not run
            or run.workspace_id != context.workspace_id
            or run.actor_id != context.user_id
            or run.status != "ready"
            or run.prompt_version != service.PROMPT_VERSION
            or run.input.get("plan_id") != str(plan.id)
            or run.input.get("plan_version") != plan.version
            or run.input.get("payload", {}).get("stage_index") != stage_index
            or not 0 <= stage_index < len(stages)
        ):
            fail("PLAN_STALE_DRAFT", "微调草稿不可用，请重新生成", 409)
        result = service.Curriculum.model_validate(run.result)
        stages = list(stages)
        append_count = run.input["payload"].get("append_count")
        if plan.kind == "career" and run.input["payload"].get("career_skill"):
            stage = stages[stage_index]
            draft = result.stages[0]
            task_keys = {item["title"].strip().casefold() for item in stage["tasks"]}
            question_keys = {item["question"].strip().casefold() for item in stage["questions"]}
            tasks = [
                item.model_dump()
                for item in draft.tasks
                if item.title.strip().casefold() not in task_keys
            ]
            questions = [
                item.model_dump()
                for item in draft.questions
                if item.question.strip().casefold() not in question_keys
            ]
            if (
                not tasks
                or len(stage["tasks"]) + len(tasks) > 6
                or len(stage["questions"]) + len(questions) > 48
            ):
                fail("PLAN_CAREER_CAPACITY", "草稿缺少新实践或超出阶段容量，请重新生成")
            stages[stage_index] = {
                **stage,
                "tasks": [*stage["tasks"], *tasks],
                "questions": [*stage["questions"], *questions],
            }
            curriculum = service.Curriculum.model_validate({**plan.curriculum, "stages": stages})
            service.check_budget(curriculum, service.budget(plan))
            plan.curriculum = curriculum.model_dump()
            plan.version += 1
            session.flush()
            return service.public(session, plan)
        if append_count:
            stage = stages[stage_index]
            existing = stage["questions"]
            seen = {"".join(question["question"].casefold().split()) for question in existing}
            seen_points = {service.exam_point_key(question) for question in existing}
            exam_deep = run.input["payload"].get("exam_deep")
            additions = []
            for question in result.stages[0].questions:
                key = "".join(question.question.casefold().split())
                item = question.model_dump()
                point = service.exam_point_key(item)
                if key not in seen and (not exam_deep or point not in seen_points):
                    additions.append(item)
                    seen.add(key)
                    seen_points.add(point)
            if not additions:
                if exam_deep:
                    return service.public(session, plan)
                fail("PLAN_NO_NEW_QUESTIONS", "草稿中没有可追加的新题，请重新生成")
            stages[stage_index] = {**stage, "questions": [*existing, *additions[:append_count]]}
            plan.curriculum = service.Curriculum.model_validate(
                {**plan.curriculum, "stages": stages}
            ).model_dump()
            plan.version += 1
            service.publish_exam_topics(session, plan, stage_index)
            session.flush()
            return service.public(session, plan)
        stages[stage_index] = result.stages[0].model_dump()
        curriculum = service.Curriculum.model_validate({**plan.curriculum, "stages": stages})
        service.check_budget(curriculum, service.budget(plan))
        service.archive_knowledge(plan)
        plan.curriculum = curriculum.model_dump()
        progress = dict(plan.progress or {})
        progress["done"] = [
            key for key in progress.get("done", []) if not key.startswith(f"{stage_index}-")
        ]
        progress["notes"] = {
            key: value
            for key, value in progress.get("notes", {}).items()
            if not key.startswith(
                (
                    f"question-{stage_index}-",
                    f"memory-{stage_index}-",
                    f"knowledge-{stage_index}-",
                )
            )
            and key != f"stage-{stage_index}"
        }
        plan.progress = progress
        plan.version += 1
        service.publish_exam_topics(session, plan, stage_index)
        session.flush()
        return service.public(session, plan)

    return commit(session, operation)
