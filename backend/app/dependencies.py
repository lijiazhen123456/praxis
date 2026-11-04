from collections.abc import Iterator
from secrets import compare_digest
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal
from app.models import User
from app.repositories.identity import IdentityRepository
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

    if (
        settings.app_env != "local"
        or settings.local_user_id is None
        or settings.local_access_token is None
        or not settings.local_access_token.get_secret_value()
    ):
        raise HTTPException(
            status_code=503,
            detail="本机身份配置未就绪",
        )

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
) -> WorkspaceContext:
    service = IdentityService(IdentityRepository(session))

    return service.require_workspace(
        user_id=user.id,
        workspace_id=workspace_id,
    )


WorkspaceDep = Annotated[
    WorkspaceContext,
    Depends(get_workspace_context),
]
