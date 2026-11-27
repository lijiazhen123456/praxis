import json
from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.dependencies import CurrentUserDep, OwnerDep, SessionDep, WorkspaceDep
from app.models import Base, Task, UserProfile
from app.models.daily_summary import DailySummary
from app.models.v0 import PlanItem, StudySession, TaskDependency, WeeklyPlan
from app.services.chat import PROMPT_VERSION as CHAT_PROMPT
from app.services.common import row
from app.services.github_hot import popular_repositories
from app.services.news import article_text, latest_news

router = APIRouter(prefix="/v1/workspaces/{workspace_id}", tags=["dashboard"])
news_router = APIRouter(prefix="/v1", tags=["dashboard"])


class DailySummaryInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    career: str = Field("", max_length=2000)
    exam: str = Field("", max_length=2000)
    english: str = Field("", max_length=2000)
    study_minutes: int | None = Field(None, ge=0, le=1440)
    exercise_minutes: int | None = Field(None, ge=0, le=1440)
    mood: Literal["great", "good", "neutral", "low", "hard"] | None = None
    remarks: str = Field("", max_length=2000)

    @model_validator(mode="after")
    def validate_summary(self):
        if not any(value is not None and value != "" for value in self.model_dump().values()):
            raise ValueError("至少填写一项总结")
        if (self.study_minutes or 0) + (self.exercise_minutes or 0) > 1440:
            raise ValueError("学习与锻炼合计不能超过 24 小时")
        return self


@router.get("/daily-summaries/{day}")
def read_daily_summary(day: date, context: WorkspaceDep, session: SessionDep):
    record = session.get(DailySummary, (context.workspace_id, context.user_id, day))
    return (
        {
            "day": record.day,
            **record.content,
            "created_at": record.created_at,
            "updated_at": record.updated_at,
        }
        if record
        else None
    )


@router.put("/daily-summaries/{day}")
def save_daily_summary(
    day: date, data: DailySummaryInput, context: WorkspaceDep, session: SessionDep
):
    content = data.model_dump()
    statement = insert(DailySummary).values(
        workspace_id=context.workspace_id,
        actor_id=context.user_id,
        day=day,
        content=content,
    )
    created, updated = session.execute(
        statement.on_conflict_do_update(
            index_elements=[DailySummary.workspace_id, DailySummary.actor_id, DailySummary.day],
            set_={"content": statement.excluded.content, "updated_at": func.now()},
        ).returning(DailySummary.created_at, DailySummary.updated_at)
    ).one()
    session.commit()
    return {"day": day, **content, "created_at": created, "updated_at": updated}


@news_router.get("/news")
async def news(_user: CurrentUserDep, refresh: bool = False):
    return await latest_news(refresh=True) if refresh else await latest_news()


@news_router.get("/news/article")
async def news_article(_user: CurrentUserDep, url: str = Query(max_length=1500)):
    try:
        return {"text": await article_text(url)}
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    except (httpx.HTTPError, TimeoutError) as exc:
        raise HTTPException(502, detail="暂时无法读取来源正文，请重试或打开原文") from exc


@news_router.get("/github-hot")
async def github_hot(_user: CurrentUserDep, refresh: bool = False):
    return await popular_repositories(refresh=True) if refresh else await popular_repositories()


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
    from app.services.planning import plan_revisions

    revision = (
        session.scalar(plan_revisions(session, context.workspace_id, plan.id).limit(1))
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
        "plan_id": str(plan.id) if revision else None,
        "confirmed": revision.snapshot if revision else None,
        "next_task": recommendation,
        "open_session": row(opened) if opened else None,
        "blocked": [row(t) for t in tasks.values() if t.status == "blocked"],
        "pending": [row(t) for t in tasks.values() if t.status == "pending_acceptance"],
        "completed_count": sum(t.status == "done" for t in tasks.values()),
    }


@router.get("/export")
def export(context: OwnerDep, session: SessionDep):
    # 空间过滤是服务端决定；客户端不能通过表名导出其他空间或系统配置。
    tables = {}
    for table in Base.metadata.sorted_tables:
        if "workspace_id" in table.c:
            query = select(table).where(table.c.workspace_id == context.workspace_id)
            if table.name == "ai_runs":
                from app.services import (
                    learning_plans,
                    module_builder,
                    recruitment,
                    travel_learning,
                )

                query = query.where(table.c.prompt_version != CHAT_PROMPT)
                query = query.where(
                    (
                        ~table.c.prompt_version.in_(
                            [
                                learning_plans.PROMPT_VERSION,
                                module_builder.PROMPT_VERSION,
                                recruitment.PROMPT_VERSION,
                                travel_learning.PROMPT_VERSION,
                            ]
                        )
                    )
                    | (table.c.actor_id == context.user_id)
                )
            if table.name in {
                "learning_plans",
                "recruitment_profiles",
                "recruitment_jobs",
                "recruitment_refreshes",
                "travel_states",
                "daily_summaries",
                "generated_modules",
            }:
                query = query.where(table.c.actor_id == context.user_id)
            if table.name == "learning_sources":
                from app.models.learning import LearningPlan

                query = query.where(
                    table.c.plan_id.in_(
                        select(LearningPlan.id).where(
                            LearningPlan.actor_id == context.user_id,
                            LearningPlan.workspace_id == context.workspace_id,
                        )
                    )
                )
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
