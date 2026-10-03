from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.admin_user import AdminUser
from app.services.campaigns.analytics import overview

router = APIRouter()


@router.get("/overview")
def get_overview(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_user),
) -> dict:
    return overview(db)
