from datetime import UTC, datetime, timedelta
from hashlib import scrypt, sha256
from secrets import compare_digest, token_bytes, token_urlsafe

from sqlalchemy import select

from app.models import Membership, User, Workspace
from app.models.access import AuthSession
from app.services.common import fail


def token_hash(token):
    return sha256(token.encode()).hexdigest()


def password_hash(password, salt=None):
    salt = token_bytes(16) if salt is None else salt
    digest = scrypt(
        password.encode(), salt=salt, n=32768, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024
    )
    return f"{salt.hex()}:{digest.hex()}"


def authenticate(session, email, password):
    user = session.scalar(select(User).where(User.email == email))
    saved = user.password_hash if user else None
    salt = bytes.fromhex(saved.split(":")[0]) if saved else bytes(16)
    candidate = password_hash(password, salt)
    if not saved or not compare_digest(saved, candidate):
        fail("INVALID_LOGIN", "邮箱或密码不正确", 401)
    return user


def active_session(session, token, *, lock=False):
    if not token.startswith("pxs_") or len(token) != 47:
        return None
    query = select(AuthSession).where(
        AuthSession.token_hash == token_hash(token),
        AuthSession.expires_at > datetime.now(UTC),
    )
    return session.scalar(query.with_for_update() if lock else query)


def issue_session(session, user_id, existing=None):
    token = "pxs_" + token_urlsafe(32)
    record = existing or AuthSession(user_id=user_id)
    record.token_hash = token_hash(token)
    record.expires_at = datetime.now(UTC) + timedelta(hours=12)
    session.add(record)
    return {"token": token, "expires_at": record.expires_at}


def create_workspace(session, user_id, name, personal):
    space = Workspace(name=name, personal_owner_id=user_id if personal else None)
    session.add(space)
    session.flush()
    session.add(Membership(user_id=user_id, workspace_id=space.id, role="owner"))
    return {
        "id": space.id,
        "name": name,
        "role": "owner",
        "kind": "personal" if personal else "team",
    }
