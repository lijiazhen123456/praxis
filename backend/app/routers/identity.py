from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.dependencies import CurrentUserDep, OwnerDep, SessionDep, WorkspaceDep, bearer
from app.http_errors import ErrorResponse
from app.models import Membership, User, Workspace
from app.models.access import Invitation
from app.repositories.identity import IdentityRepository
from app.schemas.identity import MeResponse, WorkspaceSummary
from app.services import access
from app.services.common import fail, space_lock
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


class EmailInput(BaseModel):
    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        value = value.strip().lower()
        if value.count("@") != 1 or not all(value.split("@")) or any(c.isspace() for c in value):
            raise ValueError("请输入有效邮箱")
        return value


class Login(EmailInput):
    password: str = Field(min_length=1, max_length=128)


class MemberRoleInput(BaseModel):
    role: Literal["member", "viewer"]


class InviteInput(EmailInput):
    role: Literal["member", "viewer"] = "member"


class Registration(Login):
    password: str = Field(min_length=12, max_length=128)
    display_name: str = Field(min_length=1, max_length=80)


class SpaceInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    kind: Literal["personal", "team"] = "personal"


class InviteDecision(BaseModel):
    token: str = Field(min_length=43, max_length=43)
    accept: bool = True


SessionToken = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


@router.post("/auth/register", status_code=201)
def register(body: Registration, session: SessionDep):
    name = body.display_name.strip()
    if not name:
        fail("NAME_REQUIRED", "请输入昵称")
    user_id = session.scalar(
        insert(User)
        .values(
            email=body.email, display_name=name, password_hash=access.password_hash(body.password)
        )
        .on_conflict_do_nothing(index_elements=[User.email])
        .returning(User.id)
    )
    if user_id is None:
        fail("EMAIL_EXISTS", "该邮箱已登记，请使用现有账号", 409)
    access.create_workspace(session, user_id, "个人空间", True)
    result = access.issue_session(session, user_id)
    session.commit()
    return result


@router.post("/auth/login")
def login(body: Login, session: SessionDep):
    result = access.issue_session(
        session, access.authenticate(session, body.email, body.password).id
    )
    session.commit()
    return result


@router.post("/auth/rotate")
def rotate(credentials: SessionToken, session: SessionDep):
    record = (
        access.active_session(session, credentials.credentials, lock=True) if credentials else None
    )
    if record is None:
        raise HTTPException(401, "会话已过期或撤销")
    result = access.issue_session(session, record.user_id, record)
    session.commit()
    return result


@router.post("/auth/logout", status_code=204)
def logout(credentials: SessionToken, session: SessionDep):
    record = (
        access.active_session(session, credentials.credentials, lock=True) if credentials else None
    )
    if record is not None:
        session.delete(record)
        session.commit()


@router.post("/workspaces", status_code=201)
def create_workspace(body: SpaceInput, user: CurrentUserDep, session: SessionDep):
    if not body.name.strip():
        fail("NAME_REQUIRED", "请输入空间名称")
    result = access.create_workspace(session, user.id, body.name.strip(), body.kind == "personal")
    session.commit()
    return result


@router.patch("/workspaces/{workspace_id}")
def rename_workspace(body: SpaceInput, context: OwnerDep, session: SessionDep):
    if not body.name.strip():
        fail("NAME_REQUIRED", "请输入空间名称")
    space_lock(session, context.workspace_id)
    space = session.get(Workspace, context.workspace_id)
    space.name = body.name.strip()
    session.commit()
    return {"id": space.id, "name": space.name}


@router.get("/workspaces/{workspace_id}/members")
def members(context: OwnerDep, session: SessionDep):
    records = session.execute(
        select(Membership, User.email)
        .join(User, User.id == Membership.user_id)
        .where(Membership.workspace_id == context.workspace_id)
    )
    return [{"id": item.id, "email": email, "role": item.role} for item, email in records]


@router.delete("/workspaces/{workspace_id}/members/{member_id}", status_code=204)
def remove_member(member_id: UUID, context: OwnerDep, session: SessionDep):
    space_lock(session, context.workspace_id)
    removed = session.execute(
        delete(Membership).where(
            Membership.workspace_id == context.workspace_id,
            Membership.id == member_id,
            Membership.role != "owner",
        )
    )
    if not removed.rowcount:
        fail("MEMBER_NOT_REMOVABLE", "成员不存在或是空间所有者", 404)
    session.commit()


@router.patch("/workspaces/{workspace_id}/members/{member_id}")
def update_member_role(
    member_id: UUID, body: MemberRoleInput, context: OwnerDep, session: SessionDep
):
    target = session.scalar(
        select(Membership).where(
            Membership.workspace_id == context.workspace_id,
            Membership.id == member_id,
            Membership.role != "owner",
        )
    )
    if target is None:
        fail("MEMBER_NOT_EDITABLE", "成员不存在或是空间所有者", 404)
    if target.role != body.role:
        target.role = body.role
        target.version += 1
    session.commit()
    return {"id": target.id, "role": target.role}


@router.post("/workspaces/{workspace_id}/members/{member_id}/transfer")
def transfer_owner(member_id: UUID, context: OwnerDep, session: SessionDep):
    space_lock(session, context.workspace_id)
    space = session.get(Workspace, context.workspace_id)
    if space.personal_owner_id is not None:
        fail("TEAM_REQUIRED", "只有团队空间可转让")
    actor = session.scalar(
        select(Membership).where(
            Membership.workspace_id == space.id,
            Membership.user_id == context.user_id,
            Membership.role == "owner",
        )
    )
    target = session.scalar(
        select(Membership).where(
            Membership.workspace_id == space.id,
            Membership.id == member_id,
            Membership.role == "member",
        )
    )
    if actor is None or target is None:
        fail("TRANSFER_CONFLICT", "所有者或目标成员已变化", 409)
    actor.role, target.role = "member", "owner"
    session.commit()
    return {"owner_member_id": target.id}


@router.post("/workspaces/{workspace_id}/invitations", status_code=201)
def invite(body: InviteInput, context: OwnerDep, session: SessionDep):
    space_lock(session, context.workspace_id)
    if session.get(Workspace, context.workspace_id).personal_owner_id is not None:
        fail("TEAM_REQUIRED", "只有团队空间可以邀请成员")
    token = token_urlsafe(32)
    record = Invitation(
        workspace_id=context.workspace_id,
        email=body.email,
        role=body.role,
        token_hash=access.token_hash(token),
        expires_at=datetime.now(UTC) + timedelta(days=2),
    )
    session.add(record)
    session.commit()
    return {"id": record.id, "token": token, "expires_at": record.expires_at}


@router.delete("/workspaces/{workspace_id}/invitations/{invite_id}", status_code=204)
def revoke_invite(invite_id: UUID, context: OwnerDep, session: SessionDep):
    record = session.scalar(
        select(Invitation)
        .where(
            Invitation.id == invite_id,
            Invitation.workspace_id == context.workspace_id,
            Invitation.status == "pending",
        )
        .with_for_update()
    )
    if record is None:
        fail("INVITATION_UNAVAILABLE", "邀请不可用", 404)
    record.status = "revoked"
    session.commit()


@router.get("/workspaces/{workspace_id}/invitations")
def invitations(context: OwnerDep, session: SessionDep):
    records = session.scalars(
        select(Invitation)
        .where(
            Invitation.workspace_id == context.workspace_id,
            Invitation.status == "pending",
            Invitation.expires_at > datetime.now(UTC),
        )
        .order_by(Invitation.created_at.desc())
    )
    return [
        {"id": row.id, "email": row.email, "role": row.role, "expires_at": row.expires_at}
        for row in records
    ]


@router.post("/invitations/respond")
def respond(body: InviteDecision, user: CurrentUserDep, session: SessionDep):
    record = session.scalar(
        select(Invitation)
        .where(
            Invitation.token_hash == access.token_hash(body.token),
            Invitation.email == user.email,
        )
        .with_for_update()
    )
    if record is None or record.status != "pending" or record.expires_at <= datetime.now(UTC):
        fail("INVITATION_UNAVAILABLE", "邀请不可用", 404)
    if body.accept:
        session.execute(
            insert(Membership)
            .values(
                workspace_id=record.workspace_id,
                user_id=user.id,
                role=record.role,
            )
            .on_conflict_do_nothing(index_elements=[Membership.workspace_id, Membership.user_id])
        )
    record.status = "accepted" if body.accept else "declined"
    session.commit()
    return {"workspace_id": record.workspace_id, "status": record.status}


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
