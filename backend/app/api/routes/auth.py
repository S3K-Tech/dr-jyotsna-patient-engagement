from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import create_access_token, verify_password
from app.models.admin_user import AdminUser
from app.core.permissions import public_profile
from app.schemas.dto import AdminRead, LoginRequest, TokenResponse
from app.services.audit import write_audit

router = APIRouter()


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.query(AdminUser).filter(AdminUser.email == body.email.lower()).one_or_none()
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    write_audit(db, action="auth.login", entity_type="admin_user", entity_id=user.id, actor_id=user.id)
    db.commit()
    return TokenResponse(access_token=create_access_token(user.id, user.role))


@router.get("/me", response_model=AdminRead)
def me(user: AdminUser = Depends(get_current_user)) -> AdminRead:
    return AdminRead(**public_profile(user))
