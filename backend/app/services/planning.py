from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, select

from app.domain.planning import generate, topological
from app.models import Task, User, UserProfile
from app.models.v0 import PlanItem, PlanRevision, StudySession, TaskDependency, WeeklyPlan
from app.services.common import fail, row, scoped, space_lock, task_for
from app.services.profile import DEFAULT_WEEKLY_MINUTES


def task_graph(session, workspace_id):
    tasks = {
        str(t.id): {
            key: value
            for key, value in row(t).items()
            if key not in {"deleted_by", "deletion_reason"}
        }
        for t in session.scalars(
            select(Task).where(Task.workspace_id == workspace_id, Task.deleted_at.is_(None))
        )
    }
    edges = [
        (str(d.task_id), str(d.depends_on_id))
        for d in session.scalars(
            select(TaskDependency).where(TaskDependency.workspace_id == workspace_id)
        )
    ]
    return tasks, sorted((child, parent) for child, parent in edges if child in tasks)


def dependency(session, workspace_id, task_id, parent_id, remove=False):
    space_lock(session, workspace_id)
    task_for(session, workspace_id, task_id)
    task_for(session, workspace_id, parent_id)
    if task_id == parent_id:
        fail("DEPENDENCY_CYCLE", "任务不能依赖自己")
    key = {"workspace_id": workspace_id, "task_id": task_id, "depends_on_id": parent_id}
    existing = session.get(TaskDependency, key)
    if remove:
        if existing:
            session.delete(existing)
    elif existing is None:
        tasks, edges = task_graph(session, workspace_id)
        topological(tasks, edges + [(str(task_id), str(parent_id))])
        session.add(TaskDependency(**key))
    session.flush()


def plan_revisions(session, workspace_id, plan_id):
    return (
        select(PlanRevision)
        .where(PlanRevision.workspace_id == workspace_id, PlanRevision.plan_id == plan_id)
        .order_by(PlanRevision.snapshot["plan_version"].as_integer().desc(), PlanRevision.id)
    )


def draft_plan(session, workspace_id, user_id, data):
    space_lock(session, workspace_id)
    plan = session.scalar(
        select(WeeklyPlan).where(
            WeeklyPlan.workspace_id == workspace_id,
            WeeklyPlan.week_start == data.week_start,
            WeeklyPlan.timezone == data.timezone,
        )
    )
    if plan and plan.version != data.expected_version:
        fail("PLAN_VERSION_CONFLICT", "计划已变化，请加载最新版本", 409)
    budget = data.budget_minutes
    if budget is None:
        budget = session.scalar(
            select(UserProfile.weekly_minutes).where(UserProfile.user_id == user_id)
        )
        if budget is None:
            budget = DEFAULT_WEEKLY_MINUTES
    tasks, edges = task_graph(session, workspace_id)
    confirmed = (
        session.scalar(plan_revisions(session, workspace_id, plan.id).limit(1)) if plan else None
    )
    draft = generate(
        tasks,
        edges,
        budget,
        data.buffer_percent,
        confirmed.snapshot["draft"]["selected"] if confirmed else [],
    )
    draft.update({"tasks": tasks, "edges": edges, "buffer_percent": data.buffer_percent})
    if plan is None:
        plan = WeeklyPlan(
            workspace_id=workspace_id,
            week_start=data.week_start,
            timezone=data.timezone,
            budget_minutes=budget,
            capacity_minutes=draft["capacity_minutes"],
            status="draft",
            draft=draft,
        )
        session.add(plan)
    else:
        plan.draft = draft
        plan.budget_minutes = budget
        plan.capacity_minutes = draft["capacity_minutes"]
        plan.status = "draft"
        # 重排仅替换候选草稿；旧的已确认排程保留至新确认。
        plan.version += 1
    session.flush()
    return {**row(plan), "confirmed": confirmed.snapshot if confirmed else None}


def confirm_plan(session, workspace_id, plan_id, expected_version):
    space_lock(session, workspace_id)
    plan = scoped(session, WeeklyPlan, workspace_id, plan_id)
    if plan.version != expected_version or plan.status != "draft":
        fail("PLAN_VERSION_CONFLICT", "计划已变化，请重新生成或加载", 409)
    tasks, edges = task_graph(session, workspace_id)
    if tasks != plan.draft["tasks"] or [list(e) for e in edges] != plan.draft["edges"]:
        # 新生成草稿内tuple尚未JSON序列化时，也按列表比较。
        if tasks != plan.draft["tasks"] or edges != [tuple(e) for e in plan.draft["edges"]]:
            fail("PLAN_INPUT_CHANGED", "任务或依赖已变化，请重新生成计划", 409)
    if plan.draft["violations"]:
        fail("PLAN_OVERLOAD", "进行中任务超载，当前草稿不可确认")
    revision = PlanRevision(
        workspace_id=workspace_id,
        plan_id=plan.id,
        snapshot={
            "plan_version": plan.version,
            "budget_minutes": plan.budget_minutes,
            "timezone": plan.timezone,
            "draft": plan.draft,
        },
    )
    session.add(revision)
    session.execute(
        delete(PlanItem).where(PlanItem.plan_id == plan.id, PlanItem.workspace_id == workspace_id)
    )
    for index, key in enumerate(plan.draft["selected"]):
        task = tasks[key]
        session.add(
            PlanItem(
                workspace_id=workspace_id,
                plan_id=plan.id,
                task_id=UUID(key),
                position=index,
                minutes=0 if task["status"] == "done" else task["remaining_minutes"],
            )
        )
    plan.status = "confirmed"
    plan.version += 1
    session.flush()
    return {**row(plan), "confirmed": revision.snapshot}


def start_session(session, workspace_id, user_id, task_id):
    space_lock(session, workspace_id)
    session.execute(select(User).where(User.id == user_id).with_for_update())
    task = task_for(session, workspace_id, task_id)
    if task.status != "doing":
        fail("TASK_NOT_STARTED", "请先开始任务，再记录会话")
    current = session.scalar(
        select(StudySession).where(StudySession.user_id == user_id, StudySession.ended_at.is_(None))
    )
    if current:
        if current.workspace_id == workspace_id and current.task_id == task_id:
            return row(current)
        fail("SESSION_ALREADY_OPEN", "已有开放会话，请先结束", 409)
    current = StudySession(
        workspace_id=workspace_id, user_id=user_id, task_id=task_id, started_at=datetime.now(UTC)
    )
    session.add(current)
    session.flush()
    return row(current)


def end_session(session, workspace_id, user_id, session_id, data):
    space_lock(session, workspace_id)
    current = scoped(session, StudySession, workspace_id, session_id)
    if current.user_id != user_id:
        fail("NOT_ACCESSIBLE", "会话不存在或不可访问", 404)
    if current.ended_at:
        return row(current)
    if not data.confirmed:
        fail("SESSION_CONFIRM_REQUIRED", "请核对中断区间并确认实际计时")
    current.ended_at = datetime.now(UTC)
    current.minutes = max(0, int((current.ended_at - current.started_at).total_seconds() // 60))
    current.note = data.note
    if current.minutes:
        task = task_for(session, workspace_id, current.task_id)
        remaining = max(0, task.remaining_minutes - current.minutes)
        if remaining != task.remaining_minutes:
            task.remaining_minutes = remaining
            task.version += 1
    session.flush()
    return row(current)
