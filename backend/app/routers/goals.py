from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query

from app.dependencies import OwnerDep, SessionDep, WorkspaceDep
from app.http_errors import ErrorResponse
from app.models import Goal
from app.repositories.goals import GoalRepository
from app.routers.planning import commit
from app.schemas.goals import GoalCreate, GoalPage, GoalResponse, GoalUpdate
from app.services.entity_deletion import DeleteEntity, delete_entity
from app.services.goals import GoalService

router = APIRouter(
    prefix="/v1/workspaces/{workspace_id}/goals",
    tags=["goals"],
    responses={code: {"model": ErrorResponse} for code in (401, 404, 422, 500, 503)},
)


@router.post("", response_model=GoalResponse, status_code=201)
def create_goal(
    data: GoalCreate,
    context: WorkspaceDep,
    session: SessionDep,
) -> GoalResponse:
    service = GoalService(GoalRepository(session, context.workspace_id))

    try:
        result = service.create(data, context.user_id)
        session.commit()
    except Exception:
        session.rollback()
        raise

    return result


@router.get("", response_model=GoalPage)
def list_goals(
    context: WorkspaceDep,
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    status: Literal["active", "paused", "completed", "archived"] | None = None,
) -> GoalPage:
    service = GoalService(GoalRepository(session, context.workspace_id))
    return service.list_page(page=page, page_size=page_size, status=status)


@router.get("/{goal_id}", response_model=GoalResponse)
def get_goal(
    goal_id: UUID,
    context: WorkspaceDep,
    session: SessionDep,
) -> GoalResponse:
    service = GoalService(GoalRepository(session, context.workspace_id))
    return service.get(goal_id)


@router.delete("/{goal_id}")
def delete_goal(goal_id: UUID, data: DeleteEntity, context: OwnerDep, session: SessionDep):
    return commit(session, lambda: delete_entity(session, context, Goal, goal_id, data))


@router.patch("/{goal_id}", response_model=GoalResponse)
def update_goal(goal_id: UUID, data: GoalUpdate, context: WorkspaceDep, session: SessionDep):
    from sqlalchemy import select

    from app.models.v0 import GoalSkill
    from app.services.common import fail, space_lock

    try:
        space_lock(session, context.workspace_id)
        goal = GoalRepository(session, context.workspace_id).get(goal_id)
        if goal is None:
            fail("GOAL_NOT_ACCESSIBLE", "目标不存在或不可访问", 404)
        if goal.version != data.expected_version:
            fail("GOAL_VERSION_CONFLICT", "目标已变化，请重新加载", 409)
        if data.target_date is not None and data.target_date != goal.target_date:
            from datetime import datetime
            from zoneinfo import ZoneInfo

            from app.models import UserProfile

            profile = session.scalar(
                select(UserProfile).where(UserProfile.user_id == context.user_id)
            )
            timezone = profile.timezone if profile else "Asia/Shanghai"
            if data.target_date < datetime.now(ZoneInfo(timezone)).date():
                fail("INVALID_TARGET_DATE", "新设置的目标期限不能早于今天")
        if data.status == "completed":
            if not data.reason.strip():
                fail("GOAL_REASON_REQUIRED", "完成或提前结束目标需填写复核理由")
            if (
                session.scalar(
                    select(GoalSkill.id)
                    .where(
                        GoalSkill.workspace_id == context.workspace_id, GoalSkill.goal_id == goal_id
                    )
                    .limit(1)
                )
                is None
            ):
                fail("GOAL_SKILLS_REQUIRED", "请先关联至少一项目标技能")
        for key in ("title", "description", "target_date", "status"):
            setattr(goal, key, getattr(data, key))
        goal.version += 1
        # 复核理由保留在新的描述中，目标完成不改变技能评级。
        if data.status == "completed":
            goal.description = data.description + "\n完成复核：" + data.reason
            if len(goal.description) > 2000:
                fail("DESCRIPTION_TOO_LONG", "描述和复核理由合计不能超过2000字")
        session.flush()
        result = GoalResponse.model_validate(goal)
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise
