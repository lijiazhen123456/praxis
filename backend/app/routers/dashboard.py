import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter
from fastapi.encoders import jsonable_encoder
from fastapi.responses import Response
from sqlalchemy import select

from app.dependencies import SessionDep, WorkspaceDep
from app.models import Base, Task, UserProfile
from app.models.v0 import PlanItem, PlanRevision, StudySession, TaskDependency, WeeklyPlan
from app.services.common import row

router = APIRouter(prefix="/v1/workspaces/{workspace_id}", tags=["dashboard"])


@router.get("/home")
def home(context: WorkspaceDep, session: SessionDep):
    profile = session.scalar(select(UserProfile).where(UserProfile.user_id == context.user_id))
    timezone = profile.timezone if profile else "Asia/Shanghai"
    today = datetime.now(ZoneInfo(timezone)).date()
    monday = today - timedelta(days=today.weekday())
    plan = session.scalar(
        select(WeeklyPlan).where(
            WeeklyPlan.workspace_id == context.workspace_id,
            WeeklyPlan.week_start == monday,
            WeeklyPlan.timezone == timezone,
            WeeklyPlan.status == "confirmed",
        )
    )
    tasks = {
        t.id: t
        for t in session.scalars(
            select(Task).where(Task.workspace_id == context.workspace_id, Task.deleted_at.is_(None))
        )
    }
    edges = list(
        session.scalars(
            select(TaskDependency).where(TaskDependency.workspace_id == context.workspace_id)
        )
    )
    items = (
        list(
            session.scalars(
                select(PlanItem)
                .where(PlanItem.workspace_id == context.workspace_id, PlanItem.plan_id == plan.id)
                .order_by(PlanItem.position)
            )
        )
        if plan
        else []
    )
    recommendation = None
    for item in items:
        task = tasks.get(item.task_id)
        if task is None or task.status not in {"todo", "doing"}:
            continue
        parents = [d.depends_on_id for d in edges if d.task_id == task.id]
        if all(parent in tasks and tasks[parent].status == "done" for parent in parents):
            recommendation = row(task)
            break
    revision = (
        session.scalar(
            select(PlanRevision)
            .where(
                PlanRevision.plan_id == plan.id, PlanRevision.workspace_id == context.workspace_id
            )
            .order_by(PlanRevision.created_at.desc())
            .limit(1)
        )
        if plan
        else None
    )
    opened = session.scalar(
        select(StudySession).where(
            StudySession.user_id == context.user_id,
            StudySession.workspace_id == context.workspace_id,
            StudySession.ended_at.is_(None),
        )
    )
    return {
        "week_start": monday.isoformat(),
        "timezone": timezone,
        "plan_id": str(plan.id) if plan else None,
        "confirmed": revision.snapshot if revision else None,
        "next_task": recommendation,
        "open_session": row(opened) if opened else None,
        "blocked": [row(t) for t in tasks.values() if t.status == "blocked"],
        "pending": [row(t) for t in tasks.values() if t.status == "pending_acceptance"],
        "completed_count": sum(t.status == "done" for t in tasks.values()),
    }


@router.get("/export")
def export(context: WorkspaceDep, session: SessionDep):
    # 空间过滤是服务端决定；客户端不能通过表名导出其他空间或系统配置。
    tables = {}
    for table in Base.metadata.sorted_tables:
        if "workspace_id" in table.c:
            query = select(table).where(table.c.workspace_id == context.workspace_id)
        elif table.name == "workspaces":
            query = select(table).where(table.c.id == context.workspace_id)
        elif table.name == "users":
            query = select(table).where(table.c.id == context.user_id)
        elif table.name == "user_profiles":
            query = select(table).where(table.c.user_id == context.user_id)
        else:
            continue
        tables[table.name] = [dict(r) for r in session.execute(query).mappings()]
    content = json.dumps(
        jsonable_encoder(
            {
                "format": "praxis-space-v1",
                "workspace_id": context.workspace_id,
                "tables": tables,
                "attachments": "附件通过授权下载；完整灾备需使用backup脚本",
            }
        ),
        ensure_ascii=False,
    ).encode()
    return Response(
        content,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="praxis-export.json"'},
    )
