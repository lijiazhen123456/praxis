from uuid import UUID

from fastapi import APIRouter

from app.dependencies import SessionDep, WorkspaceDep
from app.http_errors import ErrorResponse
from app.schemas.projects import ProjectImport, ProjectResponse
from app.services.projects import ProjectService

router = APIRouter(
    prefix="/v1/workspaces/{workspace_id}/projects",
    tags=["projects"],
    responses={c: {"model": ErrorResponse} for c in (401, 404, 409, 422, 503)},
)


@router.get("", response_model=list[ProjectResponse])
def list_projects(context: WorkspaceDep, session: SessionDep):
    return ProjectService(session, context.workspace_id).list()


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(project_id: UUID, context: WorkspaceDep, session: SessionDep):
    return ProjectService(session, context.workspace_id).get(project_id)


@router.post("/import-system", response_model=ProjectResponse)
def import_project(data: ProjectImport, context: WorkspaceDep, session: SessionDep):
    try:
        project = ProjectService(session, context.workspace_id).import_system_template(data.goal_id)
        result = ProjectResponse.model_validate(project)
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise
