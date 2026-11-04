from fastapi import APIRouter

from app.dependencies import CurrentUserDep, SessionDep, WorkspaceDep
from app.http_errors import ErrorResponse
from app.schemas.profile import ProfileInput, ProfileResponse, SetupInput
from app.services.profile import ProfileService

router = APIRouter(
    prefix="/v1",
    tags=["profile"],
    responses={code: {"model": ErrorResponse} for code in (401, 404, 422, 500, 503)},
)


@router.get("/profile", response_model=ProfileResponse)
def get_profile(user: CurrentUserDep, session: SessionDep):
    return ProfileService(session, user).read()


@router.put("/profile", response_model=ProfileResponse)
def update_profile(
    data: ProfileInput,
    user: CurrentUserDep,
    session: SessionDep,
):
    try:
        result = ProfileService(session, user).update(data)
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise


@router.post(
    "/workspaces/{workspace_id}/setup",
    response_model=ProfileResponse,
)
def initialize(
    data: SetupInput,
    context: WorkspaceDep,
    user: CurrentUserDep,
    session: SessionDep,
):
    try:
        result = ProfileService(session, user).initialize(
            data,
            context.workspace_id,
        )
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise
