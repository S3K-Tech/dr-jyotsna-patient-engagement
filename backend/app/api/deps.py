from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.core.permissions import has_permission, is_doctor
from app.models.admin_user import AdminUser

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> AdminUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        payload = decode_access_token(credentials.credentials)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc
    user = db.get(AdminUser, payload.get("sub"))
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return user


def require_doctor(user: AdminUser = Depends(get_current_user)) -> AdminUser:
    """Doctor-only. Receptionist permission settings cannot grant this."""
    if not is_doctor(user.role):
        raise HTTPException(status_code=403, detail="Only the doctor can do this.")
    return user


# Existing imports. The doctor is the only unrestricted account; the old admin role maps to it.
require_admin = require_doctor


def deny() -> HTTPException:
    return HTTPException(status_code=403, detail="You do not have access to this.")


def ensure_permission(user: AdminUser, permission: str) -> None:
    if not has_permission(user, permission):
        raise deny()


def ensure_permissions(user: AdminUser, permissions: list[str]) -> None:
    for permission in permissions:
        ensure_permission(user, permission)


def require_permission(permission: str):
    def dependency(user: AdminUser = Depends(get_current_user)) -> AdminUser:
        ensure_permission(user, permission)
        return user

    return dependency


def require_any(*permissions: str):
    def dependency(user: AdminUser = Depends(get_current_user)) -> AdminUser:
        if is_doctor(user.role) or any(has_permission(user, permission) for permission in permissions):
            return user
        raise deny()

    return dependency
