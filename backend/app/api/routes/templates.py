from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import require_any, require_permission
from app.core.database import get_db
from app.models.admin_user import AdminUser
from app.models.whatsapp import WhatsAppTemplate
from app.schemas.dto import TemplateCreate, TemplateRead
from app.services.campaigns.campaign_service import CampaignError, register_template, sync_templates
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError
from app.services.whatsapp.template_registry import campaign_picker_problem

router = APIRouter()


@router.get("", response_model=list[TemplateRead])
def get_templates(
    purpose: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_any("settings.access", "campaigns.view", "campaigns.create", "chatbot.configure")),
) -> list[TemplateRead]:
    rows = db.query(WhatsAppTemplate).order_by(WhatsAppTemplate.name.asc()).all()
    if purpose == "campaign":
        rows = [row for row in rows if campaign_picker_problem(row) is None]
    return [TemplateRead.from_orm_with_header(row) for row in rows]


@router.post("", response_model=TemplateRead, status_code=201)
def post_template(
    body: TemplateCreate,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("settings.access")),
) -> TemplateRead:
    try:
        row = register_template(
            db,
            name=body.name,
            language=body.language,
            category=body.category,
            status=body.status.value,
            meta_template_id=body.meta_template_id,
            body_preview=body.body_preview,
            actor_id=user.id,
        )
        return TemplateRead.from_orm_with_header(row)
    except CampaignError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc



@router.post("/sync", response_model=list[TemplateRead])
def post_sync(
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("settings.access")),
) -> list[TemplateRead]:
    try:
        rows = sync_templates(db, user.id)
        return [TemplateRead.from_orm_with_header(row) for row in rows]
    except MetaAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
