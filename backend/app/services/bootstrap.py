from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Membership, User, Workspace


@dataclass(frozen=True)
class BootstrapResult:
    user_id: UUID
    workspace_id: UUID
    membership_id: UUID


def bootstrap_personal(
    session: Session,
    *,
    email: str,
    display_name: str,
    workspace_name: str,
) -> BootstrapResult:
    """初始化个人空间；事务由调用者管理。"""

    email = email.strip().lower()
    display_name = display_name.strip()
    workspace_name = workspace_name.strip()

    if not email or len(email) > 254 or "@" not in email:
        raise ValueError("请输入有效邮箱，长度不能超过 254 个字符")

    if not display_name or len(display_name) > 80:
        raise ValueError("昵称不能为空，且不能超过 80 个字符")

    if not workspace_name or len(workspace_name) > 100:
        raise ValueError("空间名称不能为空，且不能超过 100 个字符")

    # 邮箱唯一约束负责防止并发创建重复用户。
    # 已存在时不修改昵称，避免重复初始化覆盖用户后续编辑。
    statement = (
        insert(User)
        .values(
            email=email,
            display_name=display_name,
        )
        .on_conflict_do_nothing(index_elements=[User.email])
    )
    session.execute(statement)

    # 同一用户的初始化串行执行，锁持续到事务结束。
    user = session.scalars(select(User).where(User.email == email).with_for_update()).one()

    workspace = session.scalar(
        select(Workspace)
        .where(
            Workspace.personal_owner_id == user.id,
        )
        .order_by(Workspace.created_at, Workspace.id)
        .limit(1)
    )

    if workspace is None:
        workspace = Workspace(
            name=workspace_name,
            personal_owner_id=user.id,
        )
        session.add(workspace)
        session.flush()

    membership = session.scalar(
        select(Membership).where(
            Membership.workspace_id == workspace.id,
            Membership.user_id == user.id,
        )
    )

    if membership is None:
        membership = Membership(
            user_id=user.id,
            workspace_id=workspace.id,
            role="owner",
        )
        session.add(membership)
        session.flush()
    elif membership.role != "owner":
        raise ValueError("个人空间成员角色不是 owner，请先检查数据；初始化不会自动提升权限")

    return BootstrapResult(
        user_id=user.id,
        workspace_id=workspace.id,
        membership_id=membership.id,
    )
