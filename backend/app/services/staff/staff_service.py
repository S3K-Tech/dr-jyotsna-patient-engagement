"""Receptionist accounts. Only the doctor may call these operations."""

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.permissions import (
    RECEPTIONIST_ROLE,
    canonical_role,
    is_doctor,
    is_receptionist,
    normalize_permissions,
    public_profile,
    DEFAULT_RECEPTIONIST_PERMISSIONS,
)
from app.core.security import hash_password
from app.models.admin_user import AdminUser
from app.services.audit import write_audit


class StaffError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _receptionist_query(db: Session):
    return db.query(AdminUser).filter(AdminUser.role.in_([RECEPTIONIST_ROLE, "staff"]))


def list_staff(
    db: Session,
    *,
    search: str | None = None,
    status: str | None = None,
) -> list[AdminUser]:
    query = _receptionist_query(db)
    if status == "active":
        query = query.filter(AdminUser.is_active.is_(True))
    elif status == "inactive":
        query = query.filter(AdminUser.is_active.is_(False))
    if search and search.strip():
        term = f"%{search.strip().lower()}%"
        query = query.filter(
            or_(func.lower(AdminUser.full_name).like(term), func.lower(AdminUser.email).like(term))
        )
    return query.order_by(AdminUser.full_name.asc()).all()


def get_staff(db: Session, user_id: str) -> AdminUser:
    user = db.get(AdminUser, user_id)
    if user is None:
        raise StaffError("That staff account was not found.", 404)
    if is_doctor(user.role):
        raise StaffError("The doctor account cannot be changed here.", 403)
    if not is_receptionist(user.role):
        raise StaffError("That account is not a receptionist.", 404)
    return user


def _unused_email(db: Session, email: str, *, except_id: str | None = None) -> None:
    existing = db.query(AdminUser).filter(AdminUser.email == email).one_or_none()
    if existing is not None and existing.id != except_id:
        raise StaffError("An account with that email already exists.", 409)


def create_staff(
    db: Session,
    *,
    actor: AdminUser,
    email: str,
    full_name: str,
    password: str,
    permissions: list[str] | None,
    is_active: bool,
) -> AdminUser:
    _unused_email(db, email)
    try:
        granted = normalize_permissions(
            list(DEFAULT_RECEPTIONIST_PERMISSIONS) if permissions is None else permissions
        )
    except ValueError as exc:
        raise StaffError(str(exc), 400) from exc
    try:
        password_hash = hash_password(password)
    except ValueError as exc:
        raise StaffError(str(exc), 400) from exc
    user = AdminUser(
        email=email,
        full_name=full_name.strip(),
        password_hash=password_hash,
        role=RECEPTIONIST_ROLE,
        is_active=is_active,
        permissions=granted,
    )
    db.add(user)
    db.flush()
    write_audit(
        db,
        action="staff.created",
        entity_type="admin_user",
        entity_id=user.id,
        actor_id=actor.id,
        details={"permissions": granted, "is_active": is_active},
    )
    db.commit()
    db.refresh(user)
    return user


def update_staff(db: Session, *, actor: AdminUser, user_id: str, changes: dict) -> AdminUser:
    if "role" in changes and changes["role"] is not None and canonical_role(changes["role"]) != RECEPTIONIST_ROLE:
        raise StaffError("A receptionist cannot be given the doctor role.", 403)
    user = get_staff(db, user_id)
    if "email" in changes and changes["email"] is not None:
        _unused_email(db, changes["email"], except_id=user.id)
        user.email = changes["email"]
    if "full_name" in changes and changes["full_name"] is not None:
        cleaned = changes["full_name"].strip()
        if not cleaned:
            raise StaffError("Enter the receptionist's name.", 400)
        user.full_name = cleaned
    if "password" in changes and changes["password"] is not None:
        try:
            user.password_hash = hash_password(changes["password"])
        except ValueError as exc:
            raise StaffError(str(exc), 400) from exc
    if "is_active" in changes and changes["is_active"] is not None:
        user.is_active = changes["is_active"]
    if "permissions" in changes and changes["permissions"] is not None:
        try:
            user.permissions = normalize_permissions(changes["permissions"])
        except ValueError as exc:
            raise StaffError(str(exc), 400) from exc
    write_audit(
        db,
        action="staff.updated",
        entity_type="admin_user",
        entity_id=user.id,
        actor_id=actor.id,
        details={
            "fields": sorted(key for key in changes if key != "password"),
            "password_reset": "password" in changes and changes["password"] is not None,
            "permissions": user.permissions,
            "is_active": user.is_active,
        },
    )
    db.commit()
    db.refresh(user)
    return user


def profile(user: AdminUser) -> dict:
    return public_profile(user)
