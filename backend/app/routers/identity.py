from fastapi import APIRouter

from app.dependencies import CurrentUserDep, SessionDep, WorkspaceDep
from app.http_errors import ErrorResponse
from app.repositories.identity import IdentityRepository
from app.schemas.identity import MeResponse, WorkspaceSummary
from app.services.identity import IdentityService

router = APIRouter(
    prefix="/v1",
    tags=["identity"],
    responses={
        401: {
            "model": ErrorResponse,
            "description": "访问凭据无效",
        },
        404: {
            "model": ErrorResponse,
            "description": "对象不存在或不可访问",
        },
        422: {
            "model": ErrorResponse,
            "description": "请求参数校验失败",
        },
        500: {
            "model": ErrorResponse,
            "description": "未预期的服务异常",
        },
        503: {
            "model": ErrorResponse,
            "description": "服务配置或数据库暂不可用",
        },
    },
)


@router.get("/me", response_model=MeResponse)
def get_me(
    user: CurrentUserDep,
    session: SessionDep,
) -> MeResponse:
    service = IdentityService(IdentityRepository(session))
    return service.get_me(user)


@router.get(
    "/workspaces/{workspace_id}/context",
    response_model=WorkspaceSummary,
)
def get_context(context: WorkspaceDep) -> WorkspaceSummary:
    return WorkspaceSummary(
        id=context.workspace_id,
        name=context.workspace_name,
        role=context.role,
    )
