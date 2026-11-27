from collections.abc import Iterator
from secrets import compare_digest
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal, bind_workspace
from app.models import User
from app.repositories.identity import IdentityRepository
from app.services.access import active_session
from app.services.common import fail, space_lock
from app.services.identity import IdentityService, WorkspaceContext

bearer = HTTPBearer(auto_error=False)


def get_session() -> Iterator[Session]:
    # 本层只管理 Session 生命周期。
    # 业务写入事务以后由应用用例明确提交。
    with SessionLocal() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer),
    ],
    session: SessionDep,
) -> User:
    settings = get_settings()
    if credentials:
        record = active_session(session, credentials.credentials)
        if record is not None:
            return session.get(User, record.user_id)

    if (
        settings.app_env != "local"
        or settings.local_user_id is None
        or settings.local_access_token is None
        or not settings.local_access_token.get_secret_value()
    ):
        raise HTTPException(status_code=401, detail="请登录或提供有效凭据")

    expected_token = settings.local_access_token.get_secret_value()

    if credentials is None or not compare_digest(
        credentials.credentials.encode("utf-8"),
        expected_token.encode("utf-8"),
    ):
        raise HTTPException(
            status_code=401,
            detail="请提供有效的访问凭据",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = session.get(User, settings.local_user_id)

    if user is None:
        raise HTTPException(
            status_code=503,
            detail="本机用户尚未初始化",
        )

    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


def get_workspace_context(
    workspace_id: UUID,
    user: CurrentUserDep,
    session: SessionDep,
    request: Request,
) -> WorkspaceContext:
    service = IdentityService(IdentityRepository(session))

    context = service.require_workspace(
        user_id=user.id,
        workspace_id=workspace_id,
    )
    if context.role == "viewer" and request.method not in {"GET", "HEAD", "OPTIONS"}:
        fail("WORKSPACE_READ_ONLY", "当前空间角色只能查看资料和进度", 403)
    bind_workspace(session, workspace_id)
    return context


WorkspaceDep = Annotated[
    WorkspaceContext,
    Depends(get_workspace_context),
]


def require_owner(context: WorkspaceDep, session: SessionDep) -> WorkspaceContext:
    space_lock(session, context.workspace_id)
    record = IdentityRepository(session).find_membership(
        user_id=context.user_id,
        workspace_id=context.workspace_id,
    )
    if record is None or record[1].role != "owner":
        fail("OWNER_REQUIRED", "需要空间所有者权限", 403)
    return context


OwnerDep = Annotated[WorkspaceContext, Depends(require_owner)]
