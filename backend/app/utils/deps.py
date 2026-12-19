from datetime import datetime, timezone
import secrets
from typing import Callable, Iterable, Optional
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.core import Role, RolePermission, User
from app.models.personal import UserSession
from app.utils.security import decode_token

bearer_scheme = HTTPBearer(auto_error=False)

SESSION_TERMINATED_MESSAGE = "Your session has been terminated by the administrator. Please login again."


def validate_active_session(db: Session, session_id: Optional[str], user_id: int) -> UserSession:
    if not session_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session identifier missing. Please login again.",
            headers={"X-Session-Status": "invalid"},
        )
    sess = (
        db.query(UserSession)
        .filter(UserSession.session_id == session_id, UserSession.user_id == user_id)
        .first()
    )
    if not sess:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session is no longer valid. Please login again.",
            headers={"X-Session-Status": "invalid"},
        )
    if sess.is_revoked:
        if sess.revoked_reason == "admin_terminated":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=SESSION_TERMINATED_MESSAGE,
                headers={"X-Session-Status": "terminated"},
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has ended. Please login again.",
            headers={"X-Session-Status": "revoked"},
        )
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    exp = sess.expires_at
    if exp.tzinfo is not None:
        exp = exp.astimezone(timezone.utc).replace(tzinfo=None)
    if exp <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired. Please login again.",
            headers={"X-Session-Status": "expired"},
        )
    return sess


def _extract_auth_token_and_enforce_csrf(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials],
) -> Optional[str]:
    if credentials and credentials.credentials:
        return credentials.credentials
    cookie_token = request.cookies.get("eg_access_token")
    if not cookie_token:
        return None
    if request.method.upper() in {"POST", "PUT", "PATCH", "DELETE"}:
        csrf_cookie = request.cookies.get("eg_csrf_token") or ""
        csrf_header = request.headers.get("X-CSRF-Token") or ""
        if not csrf_cookie or not csrf_header or not secrets.compare_digest(csrf_cookie, csrf_header):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF validation failed for cookie-authenticated request",
            )
    return cookie_token


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    token = _extract_auth_token_and_enforce_csrf(request, credentials)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided",
        )
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject")

    session = validate_active_session(db, payload.get("sid"), int(user_id))
    request.state.session_id = session.session_id
    request.state.session = session

    user = (
        db.query(User)
        .options(joinedload(User.role).joinedload(Role.permissions).joinedload(RolePermission.permission))
        .filter(User.id == int(user_id))
        .first()
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account not found")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated")
    if not user.is_verified:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Email verification pending")
    if not user.is_approved:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is pending admin approval")
    if not getattr(user, "is_permanent_active", True) and getattr(user, "access_expires_at", None):
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        exp = user.access_expires_at
        if exp.tzinfo is not None:
            exp = exp.astimezone(timezone.utc).replace(tzinfo=None)
        if exp <= now:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your 24-hour / timed access has expired. Contact Library Admin to activate your account.",
            )
    return user


def get_optional_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Optional[User]:
    try:
        return get_current_user(request, credentials, db)
    except HTTPException:
        return None


def get_user_permissions(user: User) -> set[str]:
    if not user or not user.role:
        return set()
    return {rp.permission.code for rp in user.role.permissions if rp.permission}


def require_roles(allowed_roles: Iterable[str]) -> Callable:
    allowed = set(allowed_roles)

    def _checker(user: User = Depends(get_current_user)) -> User:
        role_code = user.role.code if user.role else ""
        if role_code not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required role: {', '.join(sorted(allowed))}",
            )
        return user

    return _checker


def require_permission(permission_code: str) -> Callable:
    def _checker(user: User = Depends(get_current_user)) -> User:
        role_code = user.role.code if user.role else ""
        if role_code == "super_admin":
            return user
        perms = get_user_permissions(user)
        if permission_code not in perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission_code}",
            )
        return user

    return _checker


STAFF_ROLES = ("super_admin", "library_admin", "librarian", "assistant_librarian")
ADMIN_ROLES = ("super_admin", "library_admin")
