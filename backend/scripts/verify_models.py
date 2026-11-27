from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db import BackgroundSession
from app.models import Goal, Membership, Task, User, Workspace


def main() -> None:
    with BackgroundSession() as session:
        try:
            user = User(
                email="learner@example.com",
                display_name="学习者",
            )
            workspace = Workspace(name="个人成长空间")
            other_workspace = Workspace(name="另一个空间")

            session.add_all([user, workspace, other_workspace])
            session.flush()

            membership = Membership(
                user_id=user.id,
                workspace_id=workspace.id,
                role="owner",
            )

            goal = Goal(
                workspace_id=workspace.id,
                title="完成成长实践台 V0",
            )

            session.add_all([membership, goal])
            session.flush()

            task = Task(
                workspace_id=workspace.id,
                goal_id=goal.id,
                title="完成首个数据库迁移",
                estimate_minutes=60,
                remaining_minutes=60,
                acceptance=[
                    "迁移成功",
                    "应用账号可写入",
                    "跨空间关联被拒绝",
                ],
            )

            session.add(task)
            session.flush()

            saved_task = session.scalar(
                select(Task).where(
                    Task.workspace_id == workspace.id,
                    Task.id == task.id,
                )
            )

            assert saved_task is not None
            assert saved_task.status == "todo"
            assert saved_task.goal_id == goal.id
            assert saved_task.version == 1

            print("通过：用户、空间、成员、目标和任务可正常写入查询")

            try:
                with session.begin_nested():
                    invalid_task = Task(
                        workspace_id=other_workspace.id,
                        goal_id=goal.id,
                        title="不允许的跨空间关联",
                        estimate_minutes=30,
                        remaining_minutes=30,
                    )

                    session.add(invalid_task)
                    session.flush()
            except IntegrityError as exc:
                constraint_name = getattr(
                    getattr(exc.orig, "diag", None),
                    "constraint_name",
                    None,
                )

                if constraint_name != "fk_tasks_workspace_goal":
                    raise

                print("通过：组合外键拒绝跨空间目标关联")
            else:
                raise AssertionError("失败：跨空间关联未被阻止")
        finally:
            session.rollback()
            print("验证事务已回滚，不保留验证数据")


if __name__ == "__main__":
    main()
