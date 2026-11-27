from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import require_doctor
from app.core.database import get_db
from app.core.permissions import permission_groups
from app.models.admin_user import AdminUser
from app.schemas.dto import AdminRead, StaffCreate, StaffList, StaffUpdate
from app.services.staff.staff_service import StaffError, create_staff, get_staff, list_staff, profile, update_staff

router = APIRouter()


def _fail(exc: StaffError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/permission-catalog")
def get_permission_catalog(_: AdminUser = Depends(require_doctor)) -> dict:
    return {"groups": permission_groups()}


@router.get("", response_model=StaffList)
def get_staff_accounts(
    search: str | None = None,
    status: str | None = Query(default=None, pattern="^(active|inactive)$"),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_doctor),
) -> StaffList:
    rows = list_staff(db, search=search, status=status)
    return StaffList(items=[AdminRead(**profile(row)) for row in rows], total=len(rows))


@router.post("", response_model=AdminRead, status_code=201)
def post_staff(
    body: StaffCreate,
    db: Session = Depends(get_db),
    actor: AdminUser = Depends(require_doctor),
) -> AdminRead:
    try:
        user = create_staff(
            db,
            actor=actor,
            email=body.email,
            full_name=body.full_name,
            password=body.password,
            permissions=body.permissions,
            is_active=body.is_active,
        )
    except StaffError as exc:
        db.rollback()
        raise _fail(exc) from exc
    return AdminRead(**profile(user))


@router.get("/{user_id}", response_model=AdminRead)
def get_one(
    user_id: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_doctor),
) -> AdminRead:
    try:
        return AdminRead(**profile(get_staff(db, user_id)))
    except StaffError as exc:
        raise _fail(exc) from exc


@router.patch("/{user_id}", response_model=AdminRead)
def patch_staff(
    user_id: str,
    body: StaffUpdate,
    db: Session = Depends(get_db),
    actor: AdminUser = Depends(require_doctor),
) -> AdminRead:
    try:
        user = update_staff(db, actor=actor, user_id=user_id, changes=body.model_dump(exclude_unset=True))
    except StaffError as exc:
        db.rollback()
        raise _fail(exc) from exc
    return AdminRead(**profile(user))
