from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models.admin_user import AdminUser
from app.models.campaign import Campaign
from app.schemas.dto import (
    AudiencePreviewRequest,
    CampaignCreate,
    CampaignDetail,
    CampaignRead,
    CampaignSchedule,
)
from app.services.campaigns.analytics import campaign_stats
from app.services.campaigns.audience import AudienceError, evaluate_audience, parse_audience_spec, preview_payload
from app.services.campaigns.campaign_service import (
    CampaignError,
    audience_count,
    cancel_campaign,
    create_campaign,
    mark_for_immediate_send,
    run_campaign_send,
    schedule_campaign,
)
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError

router = APIRouter()


def _detail(db: Session, campaign: Campaign) -> CampaignDetail:
    stats = campaign_stats(db, campaign.id)
    return CampaignDetail(
        id=campaign.id,
        name=campaign.name,
        campaign_type=campaign.campaign_type,
        message_text=campaign.message_text,
        content_id=campaign.content_id,
        whatsapp_template_id=campaign.whatsapp_template_id,
        audience_type=campaign.audience_type,
        scheduled_at=campaign.scheduled_at,
        status=campaign.status,
        created_by=campaign.created_by,
        created_at=campaign.created_at,
        started_at=campaign.started_at,
        completed_at=campaign.completed_at,
        failure_reason=campaign.failure_reason,
        **stats,
    )


@router.get("", response_model=list[CampaignRead])
def get_campaigns(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("campaigns.view")),
) -> list[Campaign]:
    return db.query(Campaign).order_by(Campaign.created_at.desc()).all()


@router.get("/audience-preview")
def preview_audience(
    audience_type: str = Query(...),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("campaigns.create")),
) -> dict:
    try:
        count = audience_count(db, audience_type)
    except CampaignError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return {"audience_type": audience_type, "eligible_patients": count}


@router.post("/audience-preview")
def preview_audience_selection(
    body: AudiencePreviewRequest,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("campaigns.create")),
) -> dict:
    try:
        spec = parse_audience_spec(body.model_dump())
        evaluation = evaluate_audience(db, spec, limit=body.limit, offset=body.offset)
    except AudienceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return preview_payload(evaluation, limit=body.limit, offset=body.offset)


@router.post("", response_model=CampaignRead, status_code=201)
def post_campaign(
    body: CampaignCreate,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("campaigns.create")),
) -> Campaign:
    try:
        return create_campaign(
            db,
            name=body.name,
            content_id=body.content_id,
            whatsapp_template_id=body.whatsapp_template_id,
            audience_type=body.audience_type.value,
            actor_id=user.id,
            campaign_type=body.campaign_type.value,
            message_text=body.message_text,
            patient_ids=body.patient_ids,
            audience=body.audience.model_dump() if body.audience is not None else None,
        )
    except (CampaignError, AudienceError) as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/{campaign_id}", response_model=CampaignDetail)
def get_campaign(
    campaign_id: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("campaigns.view")),
) -> CampaignDetail:
    campaign = db.get(Campaign, campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail="Campaign was not found")
    return _detail(db, campaign)


@router.post("/{campaign_id}/send", response_model=CampaignDetail)
def send_campaign_now(
    campaign_id: str,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("campaigns.send")),
) -> CampaignDetail:
    campaign = db.get(Campaign, campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail="Campaign was not found")
    try:
        campaign = mark_for_immediate_send(db, campaign, user.id)
    except CampaignError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    background.add_task(run_campaign_send, campaign.id)
    return _detail(db, campaign)


@router.post("/{campaign_id}/cancel", response_model=CampaignDetail)
def cancel(
    campaign_id: str,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("campaigns.cancel")),
) -> CampaignDetail:
    campaign = db.get(Campaign, campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail="Campaign was not found")
    try:
        campaign = cancel_campaign(db, campaign, user.id)
    except CampaignError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _detail(db, campaign)


@router.post("/{campaign_id}/schedule", response_model=CampaignDetail)
def schedule(
    campaign_id: str,
    body: CampaignSchedule,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("campaigns.send")),
) -> CampaignDetail:
    campaign = db.get(Campaign, campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail="Campaign was not found")
    try:
        campaign = schedule_campaign(db, campaign, body.scheduled_at, user.id)
    except (CampaignError, MetaAPIError) as exc:
        status = getattr(exc, "status_code", 400) or 400
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    return _detail(db, campaign)
