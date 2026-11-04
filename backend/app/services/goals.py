from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.errors import AppError
from app.models import UserProfile
from app.repositories.goals import GoalRepository
from app.schemas.goals import GoalCreate, GoalPage, GoalResponse


class GoalService:
    def __init__(self, repository: GoalRepository):
        self.repository = repository

    def create(self, data: GoalCreate, user_id: UUID | None = None) -> GoalResponse:
        profile = (
            self.repository.session.scalar(
                select(UserProfile).where(UserProfile.user_id == user_id)
            )
            if user_id
            else None
        )
        timezone = profile.timezone if profile else "Asia/Shanghai"
        if (
            data.target_date is not None
            and data.target_date < datetime.now(ZoneInfo(timezone)).date()
        ):
            raise AppError(
                code="INVALID_TARGET_DATE", message="目标日期不能早于今天", status_code=422
            )
        goal = self.repository.add(
            title=data.title,
            description=data.description,
            target_date=data.target_date,
        )
        from app.models.v0 import GoalSkill

        self.repository.session.add(
            GoalSkill(
                workspace_id=self.repository.workspace_id,
                goal_id=goal.id,
                skill_code="C04",
                target_level=1,
            )
        )
        self.repository.session.flush()
        return GoalResponse.model_validate(goal)

    def get(self, goal_id: UUID) -> GoalResponse:
        goal = self.repository.get(goal_id)

        if goal is None:
            raise AppError(
                code="GOAL_NOT_ACCESSIBLE",
                message="目标不存在或不可访问",
                status_code=404,
            )

        return GoalResponse.model_validate(goal)

    def list_page(self, *, page: int, page_size: int, status: str | None = None) -> GoalPage:
        items, total = self.repository.list_page(
            page=page,
            page_size=page_size,
            status=status,
        )

        return GoalPage(
            items=[GoalResponse.model_validate(item) for item in items],
            total=total,
            page=page,
            page_size=page_size,
        )
