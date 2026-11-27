from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Goal, Project, Task, Workspace


class ProjectService:
    def __init__(self, session: Session, workspace_id: UUID):
        self.session = session
        self.workspace_id = workspace_id

    def list(self) -> list[Project]:
        return list(
            self.session.scalars(
                select(Project)
                .where(Project.workspace_id == self.workspace_id, Project.deleted_at.is_(None))
                .order_by(Project.updated_at.desc(), Project.id.desc())
            )
        )

    def get(self, project_id: UUID) -> Project:
        project = self.session.scalar(
            select(Project).where(
                Project.workspace_id == self.workspace_id,
                Project.id == project_id,
                Project.deleted_at.is_(None),
            )
        )
        if project is None:
            raise AppError(
                code="PROJECT_NOT_ACCESSIBLE", message="项目不存在或不可访问", status_code=404
            )
        return project

    def import_system_template(self, goal_id: UUID | None) -> Project:
        self.session.execute(
            select(Workspace).where(Workspace.id == self.workspace_id).with_for_update()
        )
        if goal_id is not None:
            goal = self.session.scalar(
                select(Goal).where(
                    Goal.workspace_id == self.workspace_id,
                    Goal.id == goal_id,
                    Goal.deleted_at.is_(None),
                )
            )
            if goal is None:
                raise AppError(
                    code="GOAL_NOT_ACCESSIBLE", message="目标不存在或不可访问", status_code=404
                )
        existing = self.session.scalar(
            select(Project).where(
                Project.workspace_id == self.workspace_id,
                Project.template_key == "praxis-v1",
                Project.deleted_at.is_(None),
            )
        )
        if existing:
            if existing.goal_id != goal_id:
                raise AppError(
                    code="TEMPLATE_ALREADY_IMPORTED",
                    message="已导入该模板，关联目标不同，请查看已有项目",
                    status_code=409,
                )
            return existing
        project = Project(
            workspace_id=self.workspace_id,
            goal_id=goal_id,
            template_key="praxis-v1",
            title="成长实践台 V0",
            business_problem="学习资料、任务和实践证据分散，难以持续复盘。",
            value_hypothesis="联结计划、执行和证据，降低组织学习的成本。",
            acceptance="无模型完成目标、任务、计划、证据、复盘和恢复闭环。",
        )
        self.session.add(project)
        self.session.flush()
        self.session.add(
            Task(
                workspace_id=self.workspace_id,
                project_id=project.id,
                goal_id=goal_id,
                title="完成一次计划到验收的演示",
                estimate_minutes=60,
                remaining_minutes=60,
                priority=2,
                acceptance=["保存操作记录", "确认刷新后数据仍存在"],
            )
        )
        self.session.flush()
        return project
