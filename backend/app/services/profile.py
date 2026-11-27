from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Goal, User, UserProfile
from app.schemas.profile import ProfileInput, ProfileResponse, SetupInput

DEFAULT_WEEKLY_MINUTES = 600


class ProfileService:
    def __init__(self, session: Session, user: User):
        self.session = session
        self.user = user

    def read(self) -> ProfileResponse:
        profile = self.session.scalar(
            select(UserProfile).where(
                UserProfile.user_id == self.user.id,
            )
        )

        return ProfileResponse(
            display_name=self.user.display_name,
            timezone=profile.timezone if profile else "Asia/Shanghai",
            background=profile.background if profile else "",
            direction=profile.direction if profile else "自主学习",
            weekly_minutes=profile.weekly_minutes if profile else DEFAULT_WEEKLY_MINUTES,
            initialized=profile.initialized if profile else False,
        )

    def _lock_and_get(self) -> UserProfile:
        # 初始化与设置更新都先锁同一用户，防止并发创建两条资料。
        self.session.execute(select(User).where(User.id == self.user.id).with_for_update())

        profile = self.session.scalar(
            select(UserProfile).where(
                UserProfile.user_id == self.user.id,
            )
        )

        if profile is None:
            profile = UserProfile(user_id=self.user.id)
            self.session.add(profile)
            self.session.flush()

        return profile

    def _apply(self, profile: UserProfile, data: ProfileInput) -> None:
        self.user.display_name = data.display_name
        profile.timezone = data.timezone
        profile.background = data.background
        profile.direction = data.direction
        profile.weekly_minutes = int(data.weekly_hours * 60)
        profile.version += 1

    def initialize(self, data: SetupInput, workspace_id) -> ProfileResponse:
        profile = self._lock_and_get()

        # 首次成功后，重放请求只返回结果，不再创建首个目标。
        if profile.initialized:
            return self.read()

        today = datetime.now(ZoneInfo(data.timezone)).date()

        if data.first_goal_date is not None and data.first_goal_date < today:
            raise AppError(
                code="INVALID_TARGET_DATE",
                message="目标日期不能早于今天",
                status_code=422,
            )

        self._apply(profile, data)

        goal = Goal(
            workspace_id=workspace_id,
            title=data.first_goal_title,
            target_date=data.first_goal_date,
            description="初始化时创建的首个目标",
        )
        self.session.add(goal)
        self.session.flush()
        from app.models.v0 import GoalSkill

        self.session.add(
            GoalSkill(workspace_id=workspace_id, goal_id=goal.id, skill_code="C04", target_level=1)
        )

        profile.initialized = True
        self.session.flush()
        return self.read()

    def update(self, data: ProfileInput) -> ProfileResponse:
        profile = self._lock_and_get()
        self._apply(profile, data)
        self.session.flush()
        return self.read()
