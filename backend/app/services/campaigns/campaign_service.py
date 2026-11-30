"""Campaign creation and delivery through approved WhatsApp templates.

Recipient selection always re-checks WhatsApp opt-in. Phone numbers alone are ignored.
"""

from __future__ import annotations

import hashlib
import logging
import time
from datetime import UTC, datetime

from sqlalchemy import false, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.base import utcnow
from app.models.campaign import Campaign, CampaignRecipient
from app.models.content import Content
from app.models.conversation import Conversation, ConversationMessage
from app.models.enums import (
    AudienceType,
    CampaignStatus,
    CampaignType,
    ConversationStatus,
    DeliveryStatus,
    MessageDirection,
    MessageSender,
    MessageType,
    TemplateStatus,
)
from app.models.message import Message
from app.models.patient import Patient
from app.models.whatsapp import WhatsAppTemplate
from app.services.audit import write_audit
from app.services.content.storage import get_storage
from app.services.campaigns.audience import (
    AudienceError,
    evaluate_audience,
    parse_audience_spec,
    spec_to_json,
    stored_spec,
)
from app.services.patients.patient_service import eligible_patients_query, send_eligibility
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError, MetaWhatsAppService
from app.services.whatsapp.template_payload import (
    body_variable_count,
    build_template_components,
    render_body,
    template_body_text,
    template_header_format,
)
from app.services.whatsapp.template_registry import (
    MARKETING,
    automated_workflow_template,
    campaign_unfillable_component,
)

logger = logging.getLogger(__name__)

SENDABLE = {CampaignStatus.draft.value, CampaignStatus.failed.value, CampaignStatus.scheduled.value}


class CampaignError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def create_campaign(
    db: Session,
    *,
    name: str,
    content_id: str | None,
    whatsapp_template_id: str,
    audience_type: str,
    actor_id: str,
    campaign_type: str = CampaignType.educational.value,
    message_text: str | None = None,
    patient_ids: list[str] | None = None,
    audience: dict | None = None,
) -> Campaign:
    _validate_audience(audience_type)
    if campaign_type not in {item.value for item in CampaignType}:
        raise CampaignError(
            "Unknown campaign type. Appointment reminders are sent to one patient, not as a campaign."
        )
    template = _approved_or_known_template(db, whatsapp_template_id)
    content = None
    if content_id is not None:
        content = db.get(Content, content_id)
        if content is None:
            raise CampaignError("Content was not found.", 404)
    message = (message_text or "").strip() or None
    _validate_template_fit(template, content, message)
    spec = None
    if audience is not None:
        spec = parse_audience_spec(audience)
        if spec.mode == "manual":
            selected = _validate_selected_patients(db, list(spec.patient_ids))
            evaluation = evaluate_audience(db, spec, limit=1, offset=0)
            dropped = [patient_id for patient_id in selected if patient_id not in evaluation.eligible_ids]
            if dropped:
                raise CampaignError(
                    "Some selected patients have a missing, invalid, or duplicate phone number and were not included. "
                    "Remove them and try again."
                )
            if not evaluation.eligible_ids:
                raise CampaignError("Choose at least one patient who can receive this campaign.")
        else:
            selected = None
            evaluation = evaluate_audience(db, spec, limit=1, offset=0)
            if not evaluation.eligible_ids:
                raise CampaignError("No eligible patients match these filters.")
        if spec.filters.segment:
            audience_type = spec.filters.segment
    else:
        selected = _validate_selected_patients(db, patient_ids) if patient_ids is not None else None
    campaign = Campaign(
        name=name.strip(),
        campaign_type=campaign_type,
        message_text=message,
        selected_patient_ids=selected,
        audience_spec=spec_to_json(spec) if spec is not None else None,
        content_id=content_id,
        whatsapp_template_id=template.id,
        audience_type=audience_type,
        status=CampaignStatus.draft.value,
        created_by=actor_id,
    )
    db.add(campaign)
    db.flush()
    write_audit(
        db,
        action="campaign.created",
        entity_type="campaign",
        entity_id=campaign.id,
        actor_id=actor_id,
        details={
            "name": campaign.name,
            "campaign_type": campaign_type,
            "audience_type": audience_type,
            "selected_patients": len(selected) if selected is not None else None,
            "audience_mode": spec.mode if spec is not None else None,
        },
    )
    db.commit()
    db.refresh(campaign)
    return campaign


def schedule_campaign(db: Session, campaign: Campaign, scheduled_at: datetime, actor_id: str) -> Campaign:
    if campaign.status not in {CampaignStatus.draft.value, CampaignStatus.failed.value, CampaignStatus.scheduled.value}:
        raise CampaignError("This campaign can no longer be scheduled.", 409)
    when = scheduled_at
    if when.tzinfo is None:
        raise CampaignError("scheduled_at must include a timezone.")
    if when <= utcnow():
        raise CampaignError("Choose a future date and time, or send the campaign now.")
    _require_sendable_template(db, campaign)
    ensure_recipient_snapshot(db, campaign)
    if _recipient_count(db, campaign.id) == 0:
        raise CampaignError("No eligible patients match this audience.")
    campaign.scheduled_at = when
    campaign.status = CampaignStatus.scheduled.value
    campaign.failure_reason = None
    campaign.updated_at = utcnow()
    write_audit(
        db,
        action="campaign.scheduled",
        entity_type="campaign",
        entity_id=campaign.id,
        actor_id=actor_id,
        details={"scheduled_at": when.isoformat()},
    )
    db.commit()
    db.refresh(campaign)
    return campaign


def mark_for_immediate_send(db: Session, campaign: Campaign, actor_id: str) -> Campaign:
    if campaign.status not in {CampaignStatus.draft.value, CampaignStatus.failed.value}:
        raise CampaignError("Only a draft or failed campaign can be sent.", 409)
    _require_sendable_template(db, campaign)
    campaign.status = CampaignStatus.sending.value
    campaign.failure_reason = None
    campaign.updated_at = utcnow()
    write_audit(
        db,
        action="campaign.send_requested",
        entity_type="campaign",
        entity_id=campaign.id,
        actor_id=actor_id,
    )
    db.commit()
    db.refresh(campaign)
    return campaign


def run_campaign_send(campaign_id: str) -> None:
    db = SessionLocal()
    try:
        send_campaign(db, campaign_id)
    finally:
        db.close()


def cancel_campaign(db: Session, campaign: Campaign, actor_id: str) -> Campaign:
    """Stop a campaign without changing recipient rows that already record a send."""
    if campaign.status == CampaignStatus.cancelled.value:
        return campaign
    if campaign.status not in {
        CampaignStatus.draft.value,
        CampaignStatus.scheduled.value,
        CampaignStatus.sending.value,
        CampaignStatus.failed.value,
    }:
        raise CampaignError("This campaign can no longer be cancelled.", 409)
    previous = campaign.status
    campaign.status = CampaignStatus.cancelled.value
    campaign.completed_at = utcnow()
    campaign.updated_at = utcnow()
    write_audit(
        db,
        action="campaign.cancelled",
        entity_type="campaign",
        entity_id=campaign.id,
        actor_id=actor_id,
        details={"previous_status": previous},
    )
    db.commit()
    db.refresh(campaign)
    return campaign


def send_campaign(db: Session, campaign_id: str) -> None:
    lock_key = _lock_key(campaign_id)
    locked = _try_lock(db, lock_key)
    if not locked:
        return
    try:
        campaign = db.get(Campaign, campaign_id)
        if campaign is None or not _claim_for_send(db, campaign):
            return

        template = db.get(WhatsAppTemplate, campaign.whatsapp_template_id) if campaign.whatsapp_template_id else None
        problem = None
        if template is None or template.status != TemplateStatus.approved.value:
            problem = "The selected WhatsApp template is not approved."
        else:
            problem = _campaign_category_problem(template)
        if problem:
            db.refresh(campaign)
            if campaign.status != CampaignStatus.cancelled.value:
                logger.warning("Campaign %s was not sent: %s", campaign.id, problem)
                _fail_campaign(db, campaign, problem)
            return

        ensure_recipient_snapshot(db, campaign)
        db.commit()

        content = db.get(Content, campaign.content_id) if campaign.content_id else None
        try:
            _validate_template_fit(template, content, campaign.message_text)
        except CampaignError as exc:
            db.refresh(campaign)
            if campaign.status != CampaignStatus.cancelled.value:
                logger.warning("Campaign %s was not sent: %s", campaign.id, exc)
                _fail_campaign(db, campaign, str(exc))
            return
        recipients = (
            db.query(CampaignRecipient)
            .filter(CampaignRecipient.campaign_id == campaign.id)
            .order_by(CampaignRecipient.created_at.asc(), CampaignRecipient.id.asc())
            .all()
        )
        settings = get_settings()
        whatsapp = MetaWhatsAppService(settings)
        storage = get_storage(settings)

        for recipient in recipients:
            db.refresh(campaign)
            if campaign.status == CampaignStatus.cancelled.value:
                return
            patient = db.get(Patient, recipient.patient_id)
            if patient is None:
                continue
            _send_to_patient(db, campaign, patient, template, content, whatsapp, storage)
            if settings.whatsapp_send_delay_ms > 0:
                time.sleep(settings.whatsapp_send_delay_ms / 1000)

        db.refresh(campaign)
        if campaign.status == CampaignStatus.cancelled.value:
            return
        _finalize(db, campaign)
    finally:
        _unlock(db, lock_key)


def campaign_patients_query(db: Session, campaign: Campaign):
    """Resolve who a campaign would send to. This does not send anything.

    An explicit patient list is the audience: topic preferences are not required.
    Opt-in, STOP/opt-out, inactive status, and primary-contact rules still apply.
    A stored audience spec uses the same selection as the preview. A campaign with
    neither an explicit list nor a spec still uses its stored audience, including a
    legacy preference audience.
    """
    if campaign.audience_spec:
        try:
            spec = stored_spec(campaign.audience_spec)
        except AudienceError:
            spec = None
        if spec is not None:
            ids = list(evaluate_audience(db, spec, limit=1, offset=0).eligible_ids)
            if not ids:
                return db.query(Patient).filter(false())
            return db.query(Patient).filter(Patient.id.in_(ids))
    if campaign.selected_patient_ids is None:
        return eligible_patients_query(db, campaign.audience_type)
    ids = [str(item) for item in campaign.selected_patient_ids]
    return eligible_patients_query(db, AudienceType.all_opted_in.value).filter(Patient.id.in_(ids))


def audience_count(db: Session, audience_type: str) -> int:
    _validate_audience(audience_type)
    return eligible_patients_query(db, audience_type).count()


def sync_templates(db: Session, actor_id: str) -> list[WhatsAppTemplate]:
    remote = MetaWhatsAppService().list_message_templates()
    saved: list[WhatsAppTemplate] = []
    for item in remote:
        name = str(item.get("name") or "").strip()
        language = str(item.get("language") or "").strip()
        if not name or not language:
            continue
        row = (
            db.query(WhatsAppTemplate)
            .filter(WhatsAppTemplate.name == name, WhatsAppTemplate.language == language)
            .one_or_none()
        )
        if row is None:
            row = WhatsAppTemplate(name=name, language=language)
            db.add(row)
        row.category = str(item.get("category") or "")
        row.status = _template_status(str(item.get("status") or ""))
        row.meta_template_id = str(item.get("id") or "") or None
        row.components = item.get("components")
        row.body_preview = _body_preview(item.get("components"))
        row.updated_at = utcnow()
        saved.append(row)
    write_audit(
        db,
        action="templates.synced",
        entity_type="whatsapp_template",
        actor_id=actor_id,
        details={"count": len(saved)},
    )
    db.commit()
    return saved


def register_template(
    db: Session,
    *,
    name: str,
    language: str,
    category: str,
    status: str,
    meta_template_id: str | None,
    body_preview: str,
    actor_id: str,
) -> WhatsAppTemplate:
    if status not in {item.value for item in TemplateStatus}:
        raise CampaignError("Unknown template status.")
    existing = (
        db.query(WhatsAppTemplate)
        .filter(WhatsAppTemplate.name == name.strip(), WhatsAppTemplate.language == language.strip())
        .one_or_none()
    )
    if existing:
        raise CampaignError("A template with this name and language already exists.", 409)
    row = WhatsAppTemplate(
        name=name.strip(),
        language=language.strip(),
        category=category.strip(),
        status=status,
        meta_template_id=meta_template_id,
        body_preview=body_preview.strip(),
    )
    db.add(row)
    write_audit(
        db,
        action="template.registered",
        entity_type="whatsapp_template",
        actor_id=actor_id,
        details={"name": row.name, "language": row.language},
    )
    db.commit()
    db.refresh(row)
    return row


def ensure_recipient_snapshot(db: Session, campaign: Campaign) -> None:
    """Freeze the eligible audience into recipient rows before any message is sent.

    A second call does not add people. Cancellation and a later worker poll both see this list.
    """
    existing = (
        db.query(CampaignRecipient.id)
        .filter(CampaignRecipient.campaign_id == campaign.id)
        .first()
    )
    if existing is not None:
        return
    patients = campaign_patients_query(db, campaign).all()
    seen: set[str] = set()
    for patient in patients:
        if patient.id in seen:
            continue
        seen.add(patient.id)
        db.add(
            CampaignRecipient(
                campaign_id=campaign.id,
                patient_id=patient.id,
                status=DeliveryStatus.pending.value,
            )
        )
    db.flush()


def _recipient_count(db: Session, campaign_id: str) -> int:
    return db.query(CampaignRecipient).filter(CampaignRecipient.campaign_id == campaign_id).count()


def _claim_for_send(db: Session, campaign: Campaign) -> bool:
    """Move a due or in-progress campaign to sending without reviving a cancelled one.

    The status check and the update run together so a cancel committed after the read
    is not overwritten.
    """
    if campaign.status in {CampaignStatus.sent.value, CampaignStatus.cancelled.value}:
        return False
    if campaign.status == CampaignStatus.scheduled.value:
        if campaign.scheduled_at and _as_utc(campaign.scheduled_at) > _as_utc(utcnow()):
            return False
    elif campaign.status != CampaignStatus.sending.value:
        return False
    now = utcnow()
    claimed = (
        db.query(Campaign)
        .filter(
            Campaign.id == campaign.id,
            Campaign.status.in_([CampaignStatus.scheduled.value, CampaignStatus.sending.value]),
        )
        .update({Campaign.status: CampaignStatus.sending.value, Campaign.updated_at: now}, synchronize_session=False)
    )
    db.commit()
    if not claimed:
        return False
    db.refresh(campaign)
    if campaign.started_at is None:
        campaign.started_at = utcnow()
        db.commit()
    return campaign.status == CampaignStatus.sending.value


def _send_to_patient(
    db: Session,
    campaign: Campaign,
    patient: Patient,
    template: WhatsAppTemplate,
    content: Content | None,
    whatsapp: MetaWhatsAppService,
    storage,
) -> None:
    db.refresh(campaign)
    if campaign.status == CampaignStatus.cancelled.value:
        return
    key = f"campaign:{campaign.id}:patient:{patient.id}"
    existing = db.query(Message).filter(Message.idempotency_key == key).one_or_none()
    recipient = (
        db.query(CampaignRecipient)
        .filter(
            CampaignRecipient.campaign_id == campaign.id,
            CampaignRecipient.patient_id == patient.id,
        )
        .one_or_none()
    )
    if recipient is None:
        recipient = CampaignRecipient(
            campaign_id=campaign.id,
            patient_id=patient.id,
            status=DeliveryStatus.pending.value,
        )
        db.add(recipient)
        db.flush()

    if existing and existing.whatsapp_message_id:
        _mirror_message(recipient, existing)
        db.commit()
        return

    if existing and not existing.whatsapp_message_id and existing.status in {
        DeliveryStatus.pending.value,
        DeliveryStatus.sending.value,
    }:
        note = (
            "A previous attempt did not confirm a WhatsApp message id. "
            "It was not retried automatically, and it was not marked delivered."
        )
        existing.status = DeliveryStatus.uncertain.value
        existing.error_message = note
        recipient.status = DeliveryStatus.uncertain.value
        recipient.message_id = existing.id
        recipient.error_message = note
        db.commit()
        return

    blocks = send_eligibility(db, patient).campaign_blocks
    if blocks and not (existing and existing.whatsapp_message_id):
        if existing and existing.status == DeliveryStatus.failed.value:
            return
        if recipient.status in {
            DeliveryStatus.sent.value,
            DeliveryStatus.delivered.value,
            DeliveryStatus.read.value,
            DeliveryStatus.failed.value,
        }:
            return
        recipient.status = DeliveryStatus.skipped.value
        recipient.error_message = blocks[0].message
        db.commit()
        return

    if existing is None:
        existing = Message(
            patient_id=patient.id,
            campaign_id=campaign.id,
            direction=MessageDirection.outbound.value,
            message_type=MessageType.template.value,
            content=_rendered_text(template, patient, campaign.message_text),
            status=DeliveryStatus.pending.value,
            idempotency_key=key,
        )
        db.add(existing)
        db.flush()
        recipient.message_id = existing.id
        db.commit()

    existing.status = DeliveryStatus.sending.value
    recipient.status = DeliveryStatus.sending.value
    recipient.message_id = existing.id
    db.commit()

    try:
        components = build_template_components(template, patient, content, storage, campaign.message_text)
        sent = whatsapp.send_template(
            to_e164=patient.phone_number,
            template_name=template.name,
            language_code=template.language,
            components=components or None,
        )
    except MetaAPIError as exc:
        now = utcnow()
        existing.error_message = str(exc)[:500]
        recipient.error_message = str(exc)[:500]
        recipient.message_id = existing.id
        if exc.ambiguous:
            existing.status = DeliveryStatus.uncertain.value
            recipient.status = DeliveryStatus.uncertain.value
        else:
            existing.status = DeliveryStatus.failed.value
            existing.failed_at = now
            recipient.status = DeliveryStatus.failed.value
            recipient.failed_at = now
        db.commit()
        return

    now = utcnow()
    existing.whatsapp_message_id = sent.whatsapp_message_id
    recipient.message_id = existing.id
    if sent.message_status == "held_for_quality_assessment":
        note = (
            "WhatsApp accepted the request but is holding it for a quality review. "
            "It has not been delivered."
        )
        existing.status = DeliveryStatus.uncertain.value
        existing.error_message = note
        recipient.status = DeliveryStatus.uncertain.value
        recipient.error_message = note
    else:
        # The send API returned a message id. That is acceptance, not handset delivery.
        existing.status = DeliveryStatus.sent.value
        existing.sent_at = now
        existing.error_message = None
        recipient.status = DeliveryStatus.sent.value
        recipient.sent_at = now
        recipient.error_message = None
    db.commit()
    _record_campaign_thread(db, patient, existing, template)
    _apply_buffered_delivery(db, existing)
    db.commit()


def _record_campaign_thread(db: Session, patient: Patient, message: Message, template: WhatsAppTemplate) -> None:
    conversation = db.query(Conversation).filter(Conversation.patient_id == patient.id).one_or_none()
    if conversation is None:
        conversation = Conversation(
            patient_id=patient.id,
            status=ConversationStatus.open.value,
            ai_enabled=True,
        )
        db.add(conversation)
        db.flush()
    message.conversation_id = conversation.id
    conversation.last_message_at = utcnow()
    patient.last_interaction_at = conversation.last_message_at
    db.add(
        ConversationMessage(
            conversation_id=conversation.id,
            message_id=message.id,
            sender=MessageSender.system.value,
            message_type=MessageType.template.value,
            content=message.content or template.name,
            ai_generated=False,
        )
    )


def _finalize(db: Session, campaign: Campaign) -> None:
    refresh_campaign_outcome(db, campaign)
    campaign.completed_at = utcnow()
    db.commit()


def refresh_campaign_outcome(db: Session, campaign: Campaign) -> None:
    """Derive campaign status from its recipients. Meta can report a failure after it accepted the send."""
    if campaign.status == CampaignStatus.cancelled.value:
        return
    recipients = db.query(CampaignRecipient).filter(CampaignRecipient.campaign_id == campaign.id).all()
    attempted = [row for row in recipients if row.status != DeliveryStatus.skipped.value]
    if not attempted:
        campaign.status = CampaignStatus.failed.value
        campaign.failure_reason = "No eligible opted-in patients for this audience."
    else:
        failed = [row for row in attempted if row.status == DeliveryStatus.failed.value]
        pending = [row for row in attempted if row.status == DeliveryStatus.pending.value]
        if len(failed) == len(attempted):
            campaign.status = CampaignStatus.failed.value
            campaign.failure_reason = "Every recipient failed."
            error = next((row.error_message for row in failed if row.error_message), None)
            if error:
                campaign.failure_reason += f" WhatsApp reported: {error}"
        else:
            campaign.status = CampaignStatus.sent.value
            problems = []
            if failed:
                problems.append(f"{len(failed)} of {len(attempted)} recipients failed.")
            if pending:
                problems.append("Some recipients were not confirmed as sent.")
            unconfirmed = [row for row in attempted if row.status == DeliveryStatus.uncertain.value]
            if unconfirmed:
                problems.append(
                    f"{len(unconfirmed)} of {len(attempted)} recipients have no delivery confirmation."
                )
            campaign.failure_reason = " ".join(problems) or None
    campaign.updated_at = utcnow()


def _fail_campaign(db: Session, campaign: Campaign, reason: str) -> None:
    campaign.status = CampaignStatus.failed.value
    campaign.failure_reason = reason
    campaign.completed_at = utcnow()
    db.commit()


def _apply_buffered_delivery(db: Session, message: Message) -> None:
    from app.webhooks.whatsapp_webhook_service import apply_recorded_status

    apply_recorded_status(db, message)


def _mirror_message(recipient: CampaignRecipient, message: Message) -> None:
    recipient.message_id = message.id
    recipient.status = message.status
    recipient.sent_at = message.sent_at
    recipient.delivered_at = message.delivered_at
    recipient.read_at = message.read_at
    recipient.failed_at = message.failed_at
    recipient.error_message = message.error_message


def _rendered_text(template: WhatsAppTemplate, patient: Patient, message_text: str | None) -> str:
    try:
        return render_body(template, patient.name, message_text) or template.name
    except MetaAPIError:
        return template.body_preview or template.name


def _validate_template_fit(template: WhatsAppTemplate, content: Content | None, message_text: str | None) -> None:
    try:
        variables = body_variable_count(template_body_text(template))
    except MetaAPIError as exc:
        raise CampaignError(str(exc)) from exc
    if variables >= 2 and not message_text:
        raise CampaignError("This WhatsApp message format includes your campaign message. Write the message text.")
    header = template_header_format(template)
    if header is None:
        return
    if header == "DOCUMENT":
        raise CampaignError(
            "This WhatsApp message format needs a document. Campaigns can attach a JPG, PNG, or MP4 only."
        )
    if content is None or not content.storage_key:
        raise CampaignError(f"This WhatsApp message format needs an attached {header.lower()}.")
    mime = (content.mime_type or "").lower()
    if header == "IMAGE" and mime not in {"image/jpeg", "image/png"}:
        raise CampaignError("This WhatsApp message format needs a JPG or PNG image.")
    if header == "VIDEO" and mime != "video/mp4":
        raise CampaignError(
            "This WhatsApp message format needs an MP4 video. Other video types are not sent."
        )


def _validate_selected_patients(db: Session, patient_ids: list[str]) -> list[str]:
    wanted = list(dict.fromkeys(str(item) for item in patient_ids if str(item).strip()))
    if not wanted:
        raise CampaignError("Choose at least one patient.")
    eligible = {
        row[0]
        for row in eligible_patients_query(db, AudienceType.all_opted_in.value)
        .filter(Patient.id.in_(wanted))
        .with_entities(Patient.id)
        .all()
    }
    skipped = [item for item in wanted if item not in eligible]
    if skipped:
        found = {row.id: row for row in db.query(Patient).filter(Patient.id.in_(skipped)).all()}
        reasons = []
        for patient_id in skipped[:5]:
            patient = found.get(patient_id)
            if patient is None:
                reasons.append("a patient that no longer exists")
                continue
            blocks = send_eligibility(db, patient).campaign_blocks
            reasons.append(f"{patient.name}: {' '.join(block.message for block in blocks)}")
        more = f" (and {len(skipped) - 5} more)" if len(skipped) > 5 else ""
        raise CampaignError(
            f"{len(skipped)} selected patient{'s' if len(skipped) != 1 else ''} cannot receive campaigns. "
            + " ".join(reasons)
            + more
            + " Remove them and try again."
        )
    return wanted


def _require_sendable_template(db: Session, campaign: Campaign) -> WhatsAppTemplate:
    if not campaign.whatsapp_template_id:
        raise CampaignError("Select an approved WhatsApp template.")
    template = db.get(WhatsAppTemplate, campaign.whatsapp_template_id)
    if template is None:
        raise CampaignError("Template was not found.", 404)
    if template.status != TemplateStatus.approved.value:
        raise CampaignError("Only a Meta-approved WhatsApp template can be sent.")
    problem = _campaign_category_problem(template)
    if problem:
        raise CampaignError(problem)
    return template


def _approved_or_known_template(db: Session, template_id: str) -> WhatsAppTemplate:
    template = db.get(WhatsAppTemplate, template_id)
    if template is None:
        raise CampaignError("Template was not found.", 404)
    problem = _campaign_category_problem(template)
    if problem:
        raise CampaignError(problem)
    return template


def _campaign_category_problem(template: WhatsAppTemplate) -> str | None:
    """Broadcasts are promotional in Meta's terms, so only MARKETING templates may carry them.

    UTILITY templates such as appointment notices must stay tied to one patient's visit.
    Catalog, authentication, and other formats this product cannot fill are refused too.
    """
    category = (template.category or "").strip().upper()
    if category != MARKETING:
        return (
            f"The WhatsApp template '{template.name}' is a {category or 'uncategorised'} template. "
            "Campaigns can only use a MARKETING template."
        )
    if automated_workflow_template(template.name):
        return (
            f"The WhatsApp template '{template.name}' is reserved for automated appointment or feedback "
            "messages and cannot be used for a campaign."
        )
    extra = campaign_unfillable_component(template)
    if extra:
        return (
            f"The WhatsApp template '{template.name}' has {extra}, which campaigns cannot fill."
        )
    return None


def _validate_audience(audience_type: str) -> None:
    if audience_type not in {item.value for item in AudienceType}:
        raise CampaignError("Unknown audience.")


def _template_status(value: str) -> str:
    mapping = {
        "APPROVED": TemplateStatus.approved.value,
        "PENDING": TemplateStatus.pending.value,
        "REJECTED": TemplateStatus.rejected.value,
        "PAUSED": TemplateStatus.paused.value,
    }
    return mapping.get(value.upper(), TemplateStatus.unknown.value)


def _body_preview(components) -> str:
    if not isinstance(components, list):
        return ""
    for item in components:
        if isinstance(item, dict) and str(item.get("type") or "").upper() == "BODY":
            return str(item.get("text") or "")
    return ""


def _as_utc(value: datetime) -> datetime:
    """Compare due times in UTC. SQLite may hand back a naive clock; production Postgres does not."""
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _lock_key(campaign_id: str) -> int:
    digest = hashlib.sha256(campaign_id.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") & 0x7FFFFFFFFFFFFFFF


def _try_lock(db: Session, key: int) -> bool:
    bind = db.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return True
    return bool(db.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": key}).scalar())


def _unlock(db: Session, key: int) -> None:
    bind = db.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return
    db.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": key})
    db.commit()
