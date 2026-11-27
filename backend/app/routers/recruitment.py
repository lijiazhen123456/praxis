from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import or_, select

from app.dependencies import SessionDep, WorkspaceDep
from app.models.ai import AIRun
from app.models.recruitment import RecruitmentJob, RecruitmentRefresh
from app.routers.planning import commit
from app.services import exam_resources, learning_plans
from app.services import recruitment as service
from app.services import recruitment_sources as feeds
from app.services.common import fail, row

router = APIRouter(prefix="/v1/workspaces/{workspace_id}/recruitment", tags=["recruitment"])


@router.get("/profile")
def profile(context: WorkspaceDep, session: SessionDep):
    record = service.preference(session, context)
    return {"experience": record.experience if record else ""}


@router.put("/profile")
def save_profile(body: service.Preference, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.save_preference(session, context, body))


@router.get("/sources")
def sources(context: WorkspaceDep):
    return [{"key": key, **value} for key, value in feeds.SOURCES.items()]


@router.get("/discover")
def discover(context: WorkspaceDep, q: str = Query(min_length=2, max_length=200)):
    result = exam_resources.search(f"{q.strip()} 招聘 招聘岗位")
    result["items"] = [
        item
        for item in result["items"]
        if any(
            term in item["title"].casefold() or term in item["url"].casefold()
            for term in ("招聘", "社招", "职位", "/career", "/job", "zhipin.com/job_detail")
        )
    ]
    return result


@router.post("/refresh", status_code=202)
def refresh(body: service.Refresh, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.refresh(session, context, body))


@router.get("/refreshes")
def refreshes(context: WorkspaceDep, session: SessionDep):
    return [
        row(run)
        for run in session.scalars(
            select(RecruitmentRefresh)
            .where(
                RecruitmentRefresh.workspace_id == context.workspace_id,
                RecruitmentRefresh.actor_id == context.user_id,
            )
            .order_by(RecruitmentRefresh.created_at.desc())
            .limit(5)
        )
    ]


DEVELOPMENT_TITLES = (
    "开发",
    "研发",
    "软件工程",
    "后端",
    "前端",
    "全栈",
    "程序员",
    "developer",
    "software engineer",
)
AI_TITLES = (
    "人工智能",
    "大模型",
    "算法",
    "机器学习",
    "深度学习",
    "智能体",
    "ai ",
    "ai工程",
    "machine learning",
    "data scientist",
    "llm",
)


@router.get("/jobs")
def jobs(
    context: WorkspaceDep,
    session: SessionDep,
    plan_id: UUID | None = None,
    keyword: str = Query(default="", max_length=100),
    search_field: Literal["all", "company", "title"] = "all",
    market: Literal["all", "domestic"] = "all",
    city: str = Query(default="", max_length=50),
    sector: Literal["all", "bank", "fund", "securities", "fintech", "tech"] = "all",
    direction: Literal["all", "development", "ai", "development_ai"] = "all",
    sort: Literal["fit", "recent"] = "fit",
    bookmarked: bool = False,
    include_expired: bool = False,
    date_range: Literal["all", "week", "month", "unknown"] = "all",
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=150, ge=1, le=150),
):
    experience = service.experience_for(session, context, plan_id)
    target = learning_plans.owned(session, context, plan_id).title if plan_id else keyword
    query = select(RecruitmentJob).where(
        RecruitmentJob.workspace_id == context.workspace_id,
        RecruitmentJob.actor_id == context.user_id,
    )
    if date_range == "unknown":
        query = query.where(RecruitmentJob.published_at.is_(None))
    elif date_range != "all":
        now = datetime.now(UTC)
        days = 7 if date_range == "week" else 30
        query = query.where(RecruitmentJob.published_at.between(now - timedelta(days=days), now))
    if sector != "all":
        query = query.where(RecruitmentJob.sector == sector)
    if direction != "all":
        titles = DEVELOPMENT_TITLES if direction == "development" else AI_TITLES
        if direction == "development_ai":
            titles = DEVELOPMENT_TITLES + AI_TITLES
        query = query.where(
            or_(*(RecruitmentJob.title.icontains(term, autoescape=True) for term in titles))
        )
    if bookmarked:
        query = query.where(RecruitmentJob.bookmarked.is_(True))
    if market == "domestic":
        cities = (
            "中国",
            "北京",
            "上海",
            "深圳",
            "广州",
            "杭州",
            "南京",
            "成都",
            "武汉",
            "西安",
            "苏州",
            "天津",
            "重庆",
            "厦门",
            "福州",
            "合肥",
            "长沙",
            "宁波",
            "青岛",
            "济南",
            "郑州",
            "大连",
            "昆明",
            "香港",
            "澳门",
            "无锡",
            "东莞",
            "China",
            "Beijing",
            "Shanghai",
            "Shenzhen",
            "Guangzhou",
            "Hangzhou",
        )
        query = query.where(
            or_(*(RecruitmentJob.location.icontains(name, autoescape=True) for name in cities))
        )
    if city.strip():
        aliases = {
            "北京": "Beijing",
            "上海": "Shanghai",
            "深圳": "Shenzhen",
            "广州": "Guangzhou",
            "杭州": "Hangzhou",
        }
        terms = [value.strip().removesuffix("市") for value in city.split(",") if value.strip()]
        names = [name for term in terms for name in (term, aliases.get(term)) if name]
        if names:
            query = query.where(
                or_(*(RecruitmentJob.location.icontains(name, autoescape=True) for name in names))
            )
    fields = {
        "company": [RecruitmentJob.company],
        "title": [RecruitmentJob.title],
        "all": [
            RecruitmentJob.title,
            RecruitmentJob.company,
            RecruitmentJob.location,
            RecruitmentJob.content,
        ],
    }[search_field]
    for term in keyword.strip().split():
        aliases = (
            next(
                (
                    aliases
                    for aliases in service.ROLE_TERMS.values()
                    if term.casefold() in {alias.casefold() for alias in aliases}
                ),
                (term,),
            )
            if search_field != "company"
            else (term,)
        )
        query = query.where(
            or_(*(field.icontains(alias, autoescape=True) for field in fields for alias in aliases))
        )
    items = [
        service.public_job(job, experience, target)
        for job in session.scalars(
            query.order_by(RecruitmentJob.checked_at.desc(), RecruitmentJob.id)
        )
    ]
    if not include_expired and not bookmarked:
        items = [item for item in items if not item["expired"]]

    def key(item):
        date = item["published_at"] or ""
        return (
            (
                item["match"]["role_match"],
                item["match"]["title_skill_matches"],
                item["match"]["score"] if item["match"]["score"] is not None else -1,
                date,
            )
            if sort == "fit"
            else (date,)
        )

    items.sort(key=key, reverse=True)
    return {
        "items": items[offset : offset + limit],
        "total": len(items),
        "has_experience": bool(experience.strip()),
        "basis": "优先目标岗位方向，再看岗位标题技能、经历关键词覆盖与发布时间",
    }


@router.post("/jobs", status_code=201)
def import_job(body: service.JobInput, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.import_job(session, context, body))


@router.get("/jobs/{job_id}")
def detail(job_id: UUID, context: WorkspaceDep, session: SessionDep, plan_id: UUID | None = None):
    return service.public_job(
        service.owned_job(session, context, job_id),
        service.experience_for(session, context, plan_id),
    )


@router.put("/jobs/{job_id}/bookmark")
def bookmark(job_id: UUID, body: service.Bookmark, context: WorkspaceDep, session: SessionDep):
    def operation():
        job = service.owned_job(session, context, job_id, True)
        if job.version != body.expected_version:
            fail("JOB_VERSION_CONFLICT", "岗位已更新，请重新加载", 409)
        job.bookmarked = body.bookmarked
        job.version += 1
        session.flush()
        return service.public_job(job)

    return commit(session, operation)


@router.post("/jobs/{job_id}/analyze", status_code=202)
def analyze(job_id: UUID, body: service.Analyze, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.analyze(session, context, job_id, body))


@router.get("/jobs/{job_id}/analyses")
def analyses(job_id: UUID, context: WorkspaceDep, session: SessionDep):
    service.owned_job(session, context, job_id)
    return [
        service.run_public(run)
        for run in session.scalars(
            select(AIRun)
            .where(
                AIRun.workspace_id == context.workspace_id,
                AIRun.actor_id == context.user_id,
                AIRun.prompt_version == service.PROMPT_VERSION,
                AIRun.input["job_id"].as_string() == str(job_id),
            )
            .order_by(AIRun.created_at.desc())
            .limit(8)
        )
    ]


@router.post("/jobs/{job_id}/apply-to-plan", status_code=202)
def apply(job_id: UUID, body: service.Apply, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.apply_to_plan(session, context, job_id, body))
