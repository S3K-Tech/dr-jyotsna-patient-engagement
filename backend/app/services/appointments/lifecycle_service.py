"""Send WhatsApp UTILITY notices for appointment lifecycle events.

Uses MetaWhatsAppService and Message delivery tracking. Does not use campaigns
and does not change reminder scheduling. Free-form session messages are not
used: a booked, confirmed, rescheduled, or cancelled visit is clinic-initiated
and needs an approved template outside the 24-hour service window.

Delivery runs only after the appointment transaction commits. Dry-run is the
default, including in production, until WHATSAPP_LIFECYCLE_DELIVERY=live.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings, get_settings
from app.models.appointment import Appointment
from app.models.appointment_notification import AppointmentNotification
from app.models.base import utcnow
from app.models.enums import (
    DeliveryStatus,
    LifecycleEvent,
    MessageDirection,
    MessageType,
    ReminderStatus,
)
from app.models.message import Message
from app.models.patient import Patient
from app.services.appointments.appointment_service import UPCOMING_STATUSES, _as_utc
from app.services.appointments.lifecycle_template import build_lifecycle_components, render_lifecycle_body
from app.services.audit import write_audit
from app.services.patients.patient_service import reminder_block_reason
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError, MetaWhatsAppService, SentMessage
from app.services.whatsapp.phone import PhoneNumberError, normalize_phone
from app.services.whatsapp.template_registry import UTILITY, TemplateLookup, resolve_template

logger = logging.getLogger(__name__)

_LOCAL_LOCKS: dict[str, threading.Lock] = {}
_LOCAL_LOCKS_GUARD = threading.Lock()

TERMINAL_APPOINTMENT_STATUSES = {"cancelled", "completed", "no_show"}

DISPLAY_PENDING = "Pending"
DISPLAY_SENT = "Sent"
DISPLAY_DELIVERED = "Delivered"
DISPLAY_FAILED = "Failed"
DISPLAY_NOT_APPLICABLE = "Not applicable"
DISPLAY_SUPPRESSED = "Suppressed"

_TEMPLATE_FIELDS = {
    LifecycleEvent.booked.value: "whatsapp_appointment_booked_template_name",
    LifecycleEvent.confirmed.value: "whatsapp_appointment_confirmed_template_name",
    LifecycleEvent.rescheduled.value: "whatsapp_appointment_rescheduled_template_name",
    LifecycleEvent.cancelled.value: "whatsapp_appointment_cancelled_template_name",
}
_TEMPLATE_ENV = {
    LifecycleEvent.booked.value: "WHATSAPP_APPOINTMENT_BOOKED_TEMPLATE_NAME",
    LifecycleEvent.confirmed.value: "WHATSAPP_APPOINTMENT_CONFIRMED_TEMPLATE_NAME",
    LifecycleEvent.rescheduled.value: "WHATSAPP_APPOINTMENT_RESCHEDULED_TEMPLATE_NAME",
    LifecycleEvent.cancelled.value: "WHATSAPP_APPOINTMENT_CANCELLED_TEMPLATE_NAME",
}
_EVENTS = {item.value for item in LifecycleEvent}


def queue_notification(
    db: Session,
    appointment: Appointment,
    event: str,
    *,
    previous_start: datetime | None = None,
    new_start: datetime | None = None,
) -> AppointmentNotification | None:
    """Reserve a notice in the current transaction. Does not send."""
    if event not in _EVENTS:
        return None
    key = idempotency_key(appointment.id, event, previous_start=previous_start, new_start=new_start)
    existing = (
        db.query(AppointmentNotification)
        .filter(AppointmentNotification.idempotency_key == key)
        .one_or_none()
    )
    if existing is not None:
        return None
    notice = AppointmentNotification(
        appointment_id=appointment.id,
        event=event,
        status=ReminderStatus.scheduled.value,
        idempotency_key=key,
        previous_start=_as_utc(previous_start) if previous_start is not None else None,
        new_start=_as_utc(new_start) if new_start is not None else None,
    )
    db.add(notice)
    db.flush()
    return notice


def deliver_scheduled_notifications(db: Session, appointment_id: str) -> None:
    """Deliver notices reserved by the transaction that just committed."""
    try:
        notice_ids = [
            row[0]
            for row in (
                db.query(AppointmentNotification.id)
                .filter(
                    AppointmentNotification.appointment_id == appointment_id,
                    AppointmentNotification.status == ReminderStatus.scheduled.value,
                )
                .order_by(AppointmentNotification.created_at.asc())
                .all()
            )
        ]
    except Exception:
        logger.exception("Could not list lifecycle notices for appointment %s", appointment_id)
        db.rollback()
        return
    for notice_id in notice_ids:
        try:
            deliver_notification(db, notice_id)
        except Exception:
            logger.exception("Appointment lifecycle notice %s failed before send", notice_id)
            db.rollback()


def deliver_notification(
    db: Session,
    notice_id: str,
    *,
    settings: Settings | None = None,
    whatsapp: MetaWhatsAppService | None = None,
) -> AppointmentNotification | None:
    settings = settings or get_settings()
    local_lock = _local_lock_for(notice_id)
    if not local_lock.acquire(blocking=False):
        return db.get(AppointmentNotification, notice_id)
    lock_key = _lock_key(notice_id)
    if not _try_lock(db, lock_key):
        local_lock.release()
        return db.get(AppointmentNotification, notice_id)

    try:
        notice = (
            db.query(AppointmentNotification)
            .options(joinedload(AppointmentNotification.message))
            .filter(AppointmentNotification.id == notice_id)
            .one_or_none()
        )
        if notice is None:
            return None
        if notice.status != ReminderStatus.scheduled.value:
            return notice

        appointment = (
            db.query(Appointment)
            .options(joinedload(Appointment.patient))
            .filter(Appointment.id == notice.appointment_id)
            .one_or_none()
        )
        if appointment is None or not _event_still_valid(appointment, notice):
            _close(db, notice, ReminderStatus.not_applicable.value, None)
            return notice

        patient = appointment.patient or db.get(Patient, appointment.patient_id)
        if patient is None or not (patient.phone_number or "").strip():
            _close(db, notice, ReminderStatus.failed.value, "Patient has no WhatsApp number on file.")
            return notice

        db.refresh(patient)
        blocked = reminder_block_reason(db, patient)
        if blocked:
            _suppress(db, notice, appointment, blocked)
            return notice
        limited = _test_recipient_block(settings, patient.phone_number)
        if limited:
            _suppress(db, notice, appointment, limited)
            return notice

        lookup = _resolve_template(db, settings, notice.event)
        template = lookup.template
        if template is None:
            _close(db, notice, ReminderStatus.failed.value, lookup.problem)
            return notice

        existing = db.query(Message).filter(Message.idempotency_key == notice.idempotency_key).one_or_none()
        if existing and existing.whatsapp_message_id:
            _mark_sent(db, notice, existing)
            return notice
        if existing and existing.status == DeliveryStatus.pending.value and not existing.whatsapp_message_id:
            _close(
                db,
                notice,
                ReminderStatus.failed.value,
                "A previous attempt did not confirm a WhatsApp message id. It was not retried automatically.",
            )
            return notice

        body_event = _body_event(notice.event, template.name, settings)
        try:
            body_text = render_lifecycle_body(
                template,
                body_event,
                patient_name=patient.name,
                clinic_name=settings.clinic_display_name,
                start=notice.new_start or appointment.start_time,
                previous_start=notice.previous_start,
                instructions=settings.clinic_visit_instructions,
                contact_phone=settings.clinic_contact_phone,
                appointment_type=appointment.appointment_type,
            )
        except MetaAPIError as exc:
            _close(db, notice, ReminderStatus.failed.value, str(exc)[:500])
            return notice

        if existing is None:
            existing = Message(
                patient_id=patient.id,
                campaign_id=None,
                direction=MessageDirection.outbound.value,
                message_type=MessageType.template.value,
                content=body_text,
                status=DeliveryStatus.pending.value,
                idempotency_key=notice.idempotency_key,
            )
            db.add(existing)
            db.flush()
            notice.message_id = existing.id
            db.commit()

        db.refresh(appointment)
        if not _event_still_valid(appointment, notice):
            _close(db, notice, ReminderStatus.not_applicable.value, None)
            return notice

        try:
            if settings.lifecycle_dry_run:
                sent = SentMessage(whatsapp_message_id=f"dry-run:{notice.id}")
                logger.info(
                    "Appointment %s lifecycle %s recorded as a dry run. WhatsApp was not contacted.",
                    appointment.id,
                    notice.event,
                )
            else:
                client = whatsapp or MetaWhatsAppService(settings)
                components = build_lifecycle_components(
                    template,
                    body_event,
                    patient_name=patient.name,
                    clinic_name=settings.clinic_display_name,
                    start=notice.new_start or appointment.start_time,
                    previous_start=notice.previous_start,
                    instructions=settings.clinic_visit_instructions,
                    contact_phone=settings.clinic_contact_phone,
                    appointment_type=appointment.appointment_type,
                )
                sent = client.send_template(
                    to_e164=patient.phone_number,
                    template_name=template.name,
                    language_code=template.language,
                    components=components or None,
                )
        except MetaAPIError as exc:
            existing.error_message = str(exc)[:500]
            if exc.error_code is not None:
                existing.error_code = str(exc.error_code)
            notice.error_message = str(exc)[:500]
            notice.status = ReminderStatus.failed.value
            if not exc.ambiguous:
                existing.status = DeliveryStatus.failed.value
                existing.failed_at = utcnow()
            logger.warning(
                "Appointment %s lifecycle %s was not sent: %s",
                appointment.id,
                notice.event,
                notice.error_message,
            )
            db.commit()
            return notice

        now = utcnow()
        existing.whatsapp_message_id = sent.whatsapp_message_id
        existing.status = DeliveryStatus.sent.value
        existing.sent_at = now
        existing.error_message = None
        existing.content = body_text
        _mark_sent(db, notice, existing, sent_at=now)
        db.refresh(notice)
        return notice
    finally:
        _unlock(db, lock_key)
        local_lock.release()


def list_notifications(db: Session, appointment_id: str) -> list[AppointmentNotification]:
    return (
        db.query(AppointmentNotification)
        .options(joinedload(AppointmentNotification.message))
        .filter(AppointmentNotification.appointment_id == appointment_id)
        .order_by(AppointmentNotification.created_at.asc(), AppointmentNotification.id.asc())
        .all()
    )


def display_status(notice: AppointmentNotification) -> str:
    if notice.status == ReminderStatus.not_applicable.value:
        return DISPLAY_NOT_APPLICABLE
    if notice.status == ReminderStatus.suppressed.value:
        return DISPLAY_SUPPRESSED
    if notice.status == ReminderStatus.failed.value:
        return DISPLAY_FAILED
    if notice.status == ReminderStatus.scheduled.value:
        return DISPLAY_PENDING
    message = notice.message
    if message is not None:
        if message.status in {DeliveryStatus.delivered.value, DeliveryStatus.read.value}:
            return DISPLAY_DELIVERED
        if message.status == DeliveryStatus.failed.value:
            return DISPLAY_FAILED
        if message.status == DeliveryStatus.pending.value:
            return DISPLAY_PENDING
        if message.status == DeliveryStatus.sent.value:
            return DISPLAY_SENT
    if notice.status == ReminderStatus.sent.value:
        return DISPLAY_SENT
    return DISPLAY_PENDING


def idempotency_key(
    appointment_id: str,
    event: str,
    *,
    previous_start: datetime | None = None,
    new_start: datetime | None = None,
) -> str:
    if event == LifecycleEvent.rescheduled.value:
        return (
            f"appointment:{appointment_id}:lifecycle:rescheduled:"
            f"{_stamp(previous_start)}:{_stamp(new_start)}"
        )
    return f"appointment:{appointment_id}:lifecycle:{event}"


def _event_still_valid(appointment: Appointment, notice: AppointmentNotification) -> bool:
    status = appointment.status
    if notice.event == LifecycleEvent.booked.value:
        return status in UPCOMING_STATUSES
    if notice.event == LifecycleEvent.confirmed.value:
        return status == "confirmed"
    if notice.event == LifecycleEvent.cancelled.value:
        return status == "cancelled"
    if notice.event == LifecycleEvent.rescheduled.value:
        if status not in UPCOMING_STATUSES or notice.new_start is None:
            return False
        return _as_utc(appointment.start_time) == _as_utc(notice.new_start)
    return False


def _stamp(value: datetime | None) -> str:
    if value is None:
        return "none"
    due = _as_utc(value).replace(microsecond=0)
    return due.strftime("%Y-%m-%dT%H:%M:%SZ")


def _resolve_template(db: Session, settings: Settings, event: str) -> TemplateLookup:
    field = _TEMPLATE_FIELDS.get(event)
    if field is None:
        return TemplateLookup(
            template=None,
            problem=f"The appointment {event} notice has no template mapping. No WhatsApp message was sent.",
        )
    configured = str(getattr(settings, field, "") or "").strip()
    lookup = _lookup_named_template(db, settings, event, configured, _TEMPLATE_ENV[event])
    if event != LifecycleEvent.booked.value or lookup.template is not None or not configured:
        return lookup
    # A blank booked name disables the notice. A name that has never been synced
    # can still use the approved confirmation template (appointment_confirm,
    # appointment_confirmed, or the configured confirmed name).
    if _template_name_exists(db, configured):
        return lookup
    seen = {configured}
    confirmed = str(settings.whatsapp_appointment_confirmed_template_name or "").strip()
    candidates = [name for name in (confirmed, "appointment_confirm", "appointment_confirmed") if name]
    for name in candidates:
        if name in seen:
            continue
        seen.add(name)
        env = (
            "WHATSAPP_APPOINTMENT_CONFIRMED_TEMPLATE_NAME"
            if name == confirmed
            else "WHATSAPP_APPOINTMENT_BOOKED_TEMPLATE_NAME"
        )
        alt = _lookup_named_template(db, settings, event, name, env)
        if alt.template is not None:
            logger.info("Appointment confirmation is using approved template %s.", name)
            return alt
    return lookup


_CONFIRMATION_TEMPLATE_NAMES = {"appointment_confirm", "appointment_confirmed"}


def _body_event(event: str, template_name: str, settings: Settings) -> str:
    """Fill appointment_confirm / appointment_confirmed with the confirmation variables.

    The creation notice is stored as booked. Its own template puts instructions in
    {{5}}. The confirmation template puts the appointment type there instead.
    """
    if event != LifecycleEvent.booked.value:
        return event
    name = (template_name or "").strip()
    confirmed = str(settings.whatsapp_appointment_confirmed_template_name or "").strip()
    if name in _CONFIRMATION_TEMPLATE_NAMES or (confirmed and name == confirmed and name != "appointment_booked"):
        return LifecycleEvent.confirmed.value
    return event


def _lookup_named_template(db: Session, settings: Settings, event: str, name: str, name_env: str) -> TemplateLookup:
    return resolve_template(
        db,
        purpose=f"appointment {event} notice",
        name=name,
        language=settings.whatsapp_appointment_lifecycle_template_language,
        name_env=name_env,
        language_env="WHATSAPP_APPOINTMENT_LIFECYCLE_TEMPLATE_LANGUAGE",
        category=UTILITY,
        body_only=True,
    )


def _template_name_exists(db: Session, name: str) -> bool:
    from app.models.whatsapp import WhatsAppTemplate

    return (
        db.query(WhatsAppTemplate.id).filter(WhatsAppTemplate.name == name).first() is not None
    )


def _test_recipient_block(settings: Settings, phone: str) -> str | None:
    """None when this number may be messaged. A reason when the test list excludes it."""
    raw = (settings.whatsapp_test_recipients or "").strip()
    if not raw:
        return None
    allowed: set[str] = set()
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            allowed.add(normalize_phone(part))
        except PhoneNumberError:
            logger.warning("WHATSAPP_TEST_RECIPIENTS contains a number that could not be read. It was ignored.")
    try:
        patient_phone = normalize_phone(phone)
    except PhoneNumberError:
        return (
            "This patient's number could not be checked against the test recipient list. "
            "No WhatsApp message was sent."
        )
    if patient_phone not in allowed:
        return (
            "WhatsApp confirmations in this environment are limited to the configured test number. "
            "This patient was not messaged."
        )
    return None


def _mark_sent(
    db: Session,
    notice: AppointmentNotification,
    message: Message,
    *,
    sent_at: datetime | None = None,
) -> None:
    notice.message_id = message.id
    notice.status = ReminderStatus.sent.value
    notice.sent_at = sent_at or message.sent_at or utcnow()
    notice.error_message = None
    db.commit()


def _close(db: Session, notice: AppointmentNotification, status: str, message: str | None) -> None:
    notice.status = status
    notice.error_message = message[:500] if message else None
    if status == ReminderStatus.failed.value and message:
        logger.warning(
            "Appointment %s lifecycle %s was not sent: %s",
            notice.appointment_id,
            notice.event,
            notice.error_message,
        )
    db.commit()


def _suppress(db: Session, notice: AppointmentNotification, appointment: Appointment, reason: str) -> None:
    notice.status = ReminderStatus.suppressed.value
    notice.error_message = reason[:500]
    write_audit(
        db,
        action="appointment.lifecycle_suppressed",
        entity_type="appointment",
        entity_id=appointment.id,
        details={"event": notice.event, "reason": reason},
    )
    logger.info(
        "Appointment %s lifecycle %s suppressed. WhatsApp was not contacted.",
        appointment.id,
        notice.event,
    )
    db.commit()


def _local_lock_for(notice_id: str) -> threading.Lock:
    with _LOCAL_LOCKS_GUARD:
        lock = _LOCAL_LOCKS.get(notice_id)
        if lock is None:
            lock = threading.Lock()
            _LOCAL_LOCKS[notice_id] = lock
        return lock


def _lock_key(notice_id: str) -> int:
    digest = hashlib.sha256(f"lifecycle:{notice_id}".encode("utf-8")).digest()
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
