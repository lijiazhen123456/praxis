"""Build, approve and use isolated generated modules."""

from datetime import UTC, datetime
from datetime import date as calendar_date
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import Field
from sqlalchemy import select

from app.dependencies import SessionDep, WorkspaceDep
from app.models.ai import AIRun
from app.models.generated_module import GeneratedModule
from app.routers.planning import commit
from app.services import ai_runs
from app.services import module_builder as builder
from app.services.common import fail, space_lock

router = APIRouter(
    prefix="/v1/workspaces/{workspace_id}/generated-modules", tags=["generated modules"]
)


class Lifecycle(builder.Strict):
    action: Literal["publish", "disable", "enable", "rollback", "delete"]
    run_id: UUID | None = None
    expected_version: int = Field(ge=0)


class Entry(builder.Strict):
    expected_release: UUID
    request_id: UUID
    section_id: str = Field(pattern=r"^[a-z][a-z0-9-]{0,39}$")
    body: str = Field(min_length=1, max_length=2000)
    date: calendar_date | None = None
    minutes: int | None = Field(default=None, ge=0, le=1440)
    url: str | None = Field(default=None, max_length=2000)


class EntryChange(builder.Strict):
    expected_release: UUID
    checked: bool


def now():
    return datetime.now(UTC).isoformat()


def owned_query(model, context):
    return select(model).where(
        model.workspace_id == context.workspace_id, model.actor_id == context.user_id
    )


def get_run(session, context, run_id):
    run = session.scalar(
        owned_query(AIRun, context).where(
            AIRun.id == run_id,
            AIRun.prompt_version == builder.PROMPT_VERSION,
        )
    )
    if run is None:
        fail("NOT_ACCESSIBLE", "构建记录不存在或不可访问", 404)
    return run


def get_module(session, context, module_id, *, deleted=False):
    module = session.scalar(
        owned_query(GeneratedModule, context).where(GeneratedModule.id == module_id)
    )
    if module is None or (module.state["status"] == "deleted" and not deleted):
        fail("NOT_ACCESSIBLE", "模块不存在或不可访问", 404)
    return module


def public_run(run):
    return {
        "id": run.id,
        "status": run.status,
        "model": run.model,
        "created_at": run.created_at,
        "module_id": run.input["payload"].get("module_id"),
        "error": run.error_message,
        "criteria": run.input["payload"]["criteria"],
        "result": run.result,
        "trace": run.input.get("checkpoint", {}).get("trace", run.input.get("trace", [])),
    }


def public_module(module):
    state = module.state
    return {
        "id": module.id,
        "version": module.version,
        **{key: state[key] for key in ("status", "release", "releases", "events")},
    }


@router.get("/builds")
def builds(context: WorkspaceDep, session: SessionDep, offset: int = Query(0, ge=0)):
    runs = session.scalars(
        owned_query(AIRun, context)
        .where(
            AIRun.prompt_version == builder.PROMPT_VERSION,
        )
        .order_by(AIRun.created_at.desc(), AIRun.id.desc())
        .offset(offset)
        .limit(21)
    )
    return [{**public_run(run), "trace": []} for run in runs]


@router.get("/builds/{run_id}")
def build_detail(run_id: UUID, context: WorkspaceDep, session: SessionDep):
    return public_run(get_run(session, context, run_id))


@router.post("/builds", status_code=202)
def build(body: builder.BuildRequest, context: WorkspaceDep, session: SessionDep):
    if not body.allow_external:
        fail("AI_CONSENT_REQUIRED", "请先同意发送需求和验收条件")
    workspace_id = context.workspace_id

    def operation():
        space_lock(session, workspace_id)
        payload = body.model_dump(mode="json", exclude={"request_id", "allow_external"})
        key = ai_runs.digest(payload)
        previous = session.scalar(
            select(AIRun).where(
                AIRun.workspace_id == workspace_id,
                AIRun.request_id == body.request_id,
            )
        )
        if previous:
            if (
                previous.actor_id != context.user_id
                or previous.prompt_version != builder.PROMPT_VERSION
                or previous.payload_hash != key
            ):
                fail("AI_REQUEST_CONFLICT", "请求标识用于其他输入", 409)
            return public_run(previous)
        pending = session.scalar(
            owned_query(AIRun, context)
            .where(
                AIRun.prompt_version == builder.PROMPT_VERSION,
                AIRun.status.in_(("queued", "running")),
            )
            .limit(1)
        )
        if pending:
            fail("MODULE_BUILD_PENDING", "已有构建正在执行，请查看构建历史", 409)
        if body.module_id:
            module = get_module(session, context, body.module_id)
            payload["previous_release"] = module.state["release"]
            payload["previous_spec"] = module.state["releases"][module.state["release"]]["spec"]
        else:
            payload["previous_release"] = None
        run = ai_runs.reserve_run(
            session,
            workspace_id,
            context.user_id,
            body.request_id,
            key,
            {
                "payload": payload,
                "reserved_calls": builder.MAX_CALLS,
                "max_input_bytes": builder.MAX_INPUT_BYTES,
            },
            builder.PROMPT_VERSION,
            builder.PROMPT,
            payload,
        )
        return public_run(run)

    return commit(session, operation)


@router.get("")
def catalog(context: WorkspaceDep, session: SessionDep, include_deleted: bool = False):
    query = owned_query(GeneratedModule, context).order_by(GeneratedModule.updated_at.desc())
    if not include_deleted:
        query = query.where(GeneratedModule.state["status"].as_string() != "deleted")
    return [public_module(module) for module in session.scalars(query)]


@router.post("/release/{module_id}")
def lifecycle(module_id: UUID, data: Lifecycle, context: WorkspaceDep, session: SessionDep):
    def operation():
        space_lock(session, context.workspace_id)
        if data.action == "publish":
            if data.run_id is None:
                fail("MODULE_BUILD_REQUIRED", "请选择已通过验收的构建")
            run = get_run(session, context, data.run_id)
            if run.status != "ready" or not run.result:
                fail("MODULE_QUALITY_REQUIRED", "构建尚未通过质量门", 409)
            spec = builder.BuildResult.model_validate(run.result)
            target = run.input["payload"].get("module_id")
            if str(module_id) != (target or str(run.id)):
                fail("MODULE_TARGET_INVALID", "构建不属于此模块", 409)
            module = session.scalar(
                owned_query(GeneratedModule, context).where(GeneratedModule.id == module_id)
            )
            if module is None and target is None and data.expected_version == 0:
                module = GeneratedModule(
                    id=module_id,
                    workspace_id=context.workspace_id,
                    actor_id=context.user_id,
                    state={
                        "status": "disabled",
                        "release": None,
                        "releases": {},
                        "events": [],
                        "entries": {},
                    },
                )
                session.add(module)
            elif module is None:
                fail("NOT_ACCESSIBLE", "模块不存在或不可访问", 404)
        else:
            module = get_module(session, context, module_id)
        state = dict(module.state)
        if state["status"] == "deleted":
            fail("NOT_ACCESSIBLE", "模块已删除", 404)
        release = str(data.run_id) if data.run_id else None
        if (
            data.action == "publish"
            and release in state["releases"]
            and state["release"] == release
        ):
            return public_module(module)
        if (module.version or 0) != data.expected_version:
            fail("MODULE_VERSION_CONFLICT", "模块已被更新，请刷新后再操作", 409)
        if (data.action == "disable" and state["status"] == "disabled") or (
            data.action == "enable" and state["status"] == "active"
        ):
            return public_module(module)
        if len(state["events"]) >= 500 and data.action not in ("delete", "disable"):
            fail("MODULE_EVENT_LIMIT", "此模块已达到操作记录上限")
        if data.action == "publish":
            if (
                release in state["releases"]
                or (str(spec.previous_release) if spec.previous_release else None)
                != state["release"]
            ):
                fail("MODULE_BASE_CHANGED", "构建所依据的版本已变化，请重新构建", 409)
            if len(state["releases"]) >= 30:
                fail("MODULE_RELEASE_LIMIT", "每个模块最多保留 30 个发布版本")
            known = {
                item["id"]: item["tool"]
                for previous in state["releases"].values()
                for item in previous["spec"]["sections"]
            }
            if any(known.get(item.id, item.tool) != item.tool for item in spec.spec.sections):
                fail("MODULE_COMPONENT_CHANGED", "历史功能 ID 不能用于不同组件，请重新构建", 409)
            state["releases"] = {
                **state["releases"],
                release: {"spec": spec.spec.model_dump(), "published_at": now()},
            }
            state.update(release=release, status="active" if not target else state["status"])
        elif data.action == "rollback":
            if release not in state["releases"] or release == state["release"]:
                fail("MODULE_RELEASE_INVALID", "请选择一个其他发布版本")
            state["release"] = release
        elif data.action == "delete":
            state.update(status="deleted", entries={})
        else:
            state["status"] = "disabled" if data.action == "disable" else "active"
        state["events"] = [
            *state["events"],
            {"action": data.action, "release": state["release"], "at": now()},
        ]
        module.state = state
        if module.version:
            module.version += 1
        session.flush()
        return public_module(module)

    return commit(session, operation)


def active_section(module, release, section_id):
    state = module.state
    if state["status"] != "active" or state["release"] != str(release):
        fail("MODULE_RELEASE_CHANGED", "模块已停用或版本已切换，请刷新页面", 409)
    section = next(
        (
            item
            for item in state["releases"][state["release"]]["spec"]["sections"]
            if item["id"] == section_id
        ),
        None,
    )
    if section is None:
        fail("NOT_ACCESSIBLE", "模块功能不存在", 404)
    return section


@router.get("/{module_id}/entries")
def entries(module_id: UUID, context: WorkspaceDep, session: SessionDep):
    module = get_module(session, context, module_id)
    return module.state["entries"] if module.state["status"] == "active" else {}


@router.post("/{module_id}/entries", status_code=201)
def add_entry(module_id: UUID, data: Entry, context: WorkspaceDep, session: SessionDep):
    def operation():
        space_lock(session, context.workspace_id)
        module = get_module(session, context, module_id)
        kind = active_section(module, data.expected_release, data.section_id)["tool"]
        if kind == "resources":
            try:
                parsed = urlsplit(data.url or "")
                valid = (
                    parsed.scheme in ("http", "https")
                    and parsed.hostname
                    and not parsed.username
                    and not parsed.password
                )
            except ValueError:
                valid = False
            if not valid:
                fail("MODULE_URL_INVALID", "请输入有效的 HTTP 或 HTTPS 链接")
        if kind == "records" and data.date is None:
            fail("MODULE_DATE_REQUIRED", "请选择记录日期")
        state = module.state
        previous = state["entries"].get(data.section_id, [])
        payload = {
            "body": data.body,
            "date": data.date.isoformat() if data.date and kind == "records" else None,
            "minutes": data.minutes if kind == "records" else None,
            "url": data.url if kind == "resources" else None,
        }
        for item in previous:
            if item["id"] == str(data.request_id):
                if any(item[key] != value for key, value in payload.items()):
                    fail("MODULE_ENTRY_CONFLICT", "请求标识用于其他记录", 409)
                return item
        if sum(map(len, state["entries"].values())) >= 300:
            fail("MODULE_ENTRY_LIMIT", "此模块最多保存 300 条记录")
        item = {"id": str(data.request_id), **payload, "checked": False, "created_at": now()}
        module.state = {
            **state,
            "entries": {**state["entries"], data.section_id: [item, *previous]},
        }
        return item

    return commit(session, operation)


@router.patch("/{module_id}/entries/{section_id}/{entry_id}")
def check_entry(
    module_id: UUID,
    section_id: str,
    entry_id: UUID,
    data: EntryChange,
    context: WorkspaceDep,
    session: SessionDep,
):
    def operation():
        space_lock(session, context.workspace_id)
        module = get_module(session, context, module_id)
        if active_section(module, data.expected_release, section_id)["tool"] != "checklist":
            fail("MODULE_COMPONENT_INVALID", "此功能不是清单")
        state = module.state
        previous = state["entries"].get(section_id, [])
        if not any(item["id"] == str(entry_id) for item in previous):
            fail("NOT_ACCESSIBLE", "记录不存在或不可访问", 404)
        updated = [
            {**item, "checked": data.checked} if item["id"] == str(entry_id) else item
            for item in previous
        ]
        module.state = {**state, "entries": {**state["entries"], section_id: updated}}
        return {"ok": True}

    return commit(session, operation)
