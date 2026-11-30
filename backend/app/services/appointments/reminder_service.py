"""Schedule and send WhatsApp UTILITY appointment reminders.

Uses MetaWhatsAppService and Message delivery tracking. Does not use campaigns.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.models.appointment import Appointment
from app.models.appointment_reminder import AppointmentReminder
from app.models.base import utcnow
from app.models.enums import (
    DeliveryStatus,
    MessageDirection,
    MessageType,
    ReminderStatus,
    ReminderWindow,
)
from app.models.message import Message
from app.models.patient import Patient
from app.services.appointments.appointment_service import UPCOMING_STATUSES, _as_utc
from app.services.appointments.reminder_template import build_reminder_components, render_reminder_body
from app.services.audit import write_audit
from app.services.patients.patient_service import reminder_block_reason
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError, MetaWhatsAppService, SentMessage
from app.services.whatsapp.template_registry import UTILITY, TemplateLookup, resolve_template
from app.services.whatsapp.test_recipients import test_recipient_block

logger = logging.getLogger(__name__)

REMINDER_OFFSETS = {
    ReminderWindow.hours_24.value: timedelta(hours=24),
    ReminderWindow.hours_1.value: timedelta(hours=1),
}
_WINDOW_TEMPLATE_FIELDS = {
    ReminderWindow.hours_24.value: (
        "whatsapp_appointment_reminder_24h_template_name",
        "WHATSAPP_APPOINTMENT_REMINDER_24H_TEMPLATE_NAME",
    ),
    ReminderWindow.hours_1.value: (
        "whatsapp_appointment_reminder_1h_template_name",
        "WHATSAPP_APPOINTMENT_REMINDER_1H_TEMPLATE_NAME",
    ),
}
# Unsent rows from the previous short window are moved onto the 1-hour reminder.
LEGACY_SHORT_WINDOW = "2h"
_LOCAL_LOCKS: dict[str, threading.Lock] = {}
_LOCAL_LOCKS_GUARD = threading.Lock()

TERMINAL_APPOINTMENT_STATUSES = {
    "cancelled",
    "completed",
    "no_show",
}

DISPLAY_SCHEDULED = "Scheduled"
DISPLAY_SENT = "Sent"
DISPLAY_DELIVERED = "Delivered"
DISPLAY_FAILED = "Failed"
DISPLAY_NOT_APPLICABLE = "Not applicable"
DISPLAY_SUPPRESSED = "Suppressed"


class ReminderError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def ensure_reminders(
    db: Session,
    appointment: Appointment,
    *,
    start_changed: bool = False,
) -> list[AppointmentReminder]:
    """Create or refresh the 24-hour and 1-hour rows for an appointment.

    A window whose due time is already past when first armed (or after the visit
    time moves) becomes ``not_applicable``. Rows already ``scheduled`` and due
    stay armed so the worker can send them.

    A window already sent for this start time is left alone. If the visit moves
    and that window is still open for the new start, the same row is armed again
    for the new due time. The previous WhatsApp message stays in history, and the
    idempotency key includes the due time so the new send is not treated as a
    duplicate of the old one. A window that has already closed for the new start
    is not sent again.
    """
    _adopt_legacy_short_window(db, appointment)
    start = _as_utc(appointment.start_time)
    now = utcnow()
    rows: list[AppointmentReminder] = []
    for window, offset in REMINDER_OFFSETS.items():
        row = (
            db.query(AppointmentReminder)
            .filter(
                AppointmentReminder.appointment_id == appointment.id,
                AppointmentReminder.window == window,
            )
            .one_or_none()
        )
        created = row is None
        new_due = start - offset
        if row is None:
            row = AppointmentReminder(
                appointment_id=appointment.id,
                window=window,
                scheduled_for=new_due,
                status=ReminderStatus.scheduled.value,
            )
            db.add(row)
            db.flush()
        rows.append(row)

        if _sent_for_this_start(db, row, start, offset):
            continue

        if _already_sent(db, row) and not start_changed:
            continue

        visit_open = _visit_still_open(appointment, start, now)
        # The 1-hour reminder still goes out when the visit is booked inside that hour.
        # The 24-hour reminder does not: that window has already closed.
        send_even_if_due = window == ReminderWindow.hours_1.value and visit_open

        if _already_sent(db, row) and start_changed:
            if visit_open and (new_due > now or send_even_if_due):
                _rearm(row, new_due)
            else:
                row.scheduled_for = new_due
                row.status = ReminderStatus.not_applicable.value
                row.error_message = None
            continue

        row.scheduled_for = new_due
        due = _as_utc(row.scheduled_for)

        if not visit_open:
            row.status = ReminderStatus.not_applicable.value
            row.error_message = None
            continue

        if due > now or send_even_if_due:
            # A failed or suppressed row stays that way until the visit time changes.
            # Otherwise every worker poll would send the 1-hour reminder again.
            if not start_changed and row.status in {
                ReminderStatus.failed.value,
                ReminderStatus.suppressed.value,
            }:
                continue
            row.status = ReminderStatus.scheduled.value
            row.error_message = None
            continue

        # Due time already passed for this start_time.
        if created or start_changed:
            row.status = ReminderStatus.not_applicable.value
            row.error_message = None
        elif row.status in {
            ReminderStatus.scheduled.value,
            ReminderStatus.failed.value,
            ReminderStatus.suppressed.value,
        }:
            # Still waiting on the worker or a manual retry, or suppressed with its reason kept.
            pass
        else:
            row.status = ReminderStatus.not_applicable.value
            row.error_message = None

    db.flush()
    return rows


def _visit_still_open(appointment: Appointment, start: datetime, now: datetime) -> bool:
    return appointment.status not in TERMINAL_APPOINTMENT_STATUSES and start > now


def _sent_for_this_start(db: Session, row: AppointmentReminder, start: datetime, offset: timedelta) -> bool:
    if not _already_sent(db, row):
        return False
    covered = _as_utc(row.scheduled_for) + offset
    return abs((covered - start).total_seconds()) < 2


def _rearm(row: AppointmentReminder, new_due: datetime) -> None:
    """Point this window at a new visit time without dropping the old message row."""
    row.scheduled_for = new_due
    row.status = ReminderStatus.scheduled.value
    row.message_id = None
    row.sent_at = None
    row.error_message = None


def _adopt_legacy_short_window(db: Session, appointment: Appointment) -> None:
    """Retire an unsent 2-hour row so it cannot fire after the window change."""
    legacy = (
        db.query(AppointmentReminder)
        .filter(
            AppointmentReminder.appointment_id == appointment.id,
            AppointmentReminder.window == LEGACY_SHORT_WINDOW,
        )
        .one_or_none()
    )
    if legacy is None or _already_sent(db, legacy):
        return
    current = (
        db.query(AppointmentReminder)
        .filter(
            AppointmentReminder.appointment_id == appointment.id,
            AppointmentReminder.window == ReminderWindow.hours_1.value,
        )
        .one_or_none()
    )
    if current is not None:
        legacy.status = ReminderStatus.not_applicable.value
        legacy.error_message = None
        db.flush()
        return
    start = _as_utc(appointment.start_time)
    now = utcnow()
    due = start - REMINDER_OFFSETS[ReminderWindow.hours_1.value]
    legacy.window = ReminderWindow.hours_1.value
    legacy.scheduled_for = due
    if appointment.status in TERMINAL_APPOINTMENT_STATUSES or start <= now:
        legacy.status = ReminderStatus.not_applicable.value
    else:
        legacy.status = ReminderStatus.scheduled.value
    legacy.error_message = None
    db.flush()


def _already_sent(db: Session, row: AppointmentReminder) -> bool:
    if row.status != ReminderStatus.sent.value or not row.message_id:
        return False
    message = row.message or db.get(Message, row.message_id)
    return bool(message and message.whatsapp_message_id)


def mark_reminders_not_applicable(db: Session, appointment_id: str) -> None:
    rows = (
        db.query(AppointmentReminder)
        .filter(
            AppointmentReminder.appointment_id == appointment_id,
            AppointmentReminder.status.in_(
                (
                    ReminderStatus.scheduled.value,
                    ReminderStatus.failed.value,
                    ReminderStatus.suppressed.value,
                )
            ),
        )
        .all()
    )
    for row in rows:
        if _already_sent(db, row):
            continue
        row.status = ReminderStatus.not_applicable.value
        row.error_message = None
    db.flush()


def list_reminders(db: Session, appointment_id: str) -> list[AppointmentReminder]:
    return (
        db.query(AppointmentReminder)
        .options(joinedload(AppointmentReminder.message))
        .filter(AppointmentReminder.appointment_id == appointment_id)
        .order_by(AppointmentReminder.scheduled_for.asc())
        .all()
    )


def display_status(reminder: AppointmentReminder) -> str:
    if reminder.status == ReminderStatus.not_applicable.value:
        return DISPLAY_NOT_APPLICABLE
    if reminder.status == ReminderStatus.suppressed.value:
        return DISPLAY_SUPPRESSED
    if reminder.status == ReminderStatus.failed.value:
        return DISPLAY_FAILED
    if reminder.status == ReminderStatus.scheduled.value:
        return DISPLAY_SCHEDULED
    message = reminder.message
    if message is not None:
        if message.status in {DeliveryStatus.delivered.value, DeliveryStatus.read.value}:
            return DISPLAY_DELIVERED
        if message.status == DeliveryStatus.failed.value:
            return DISPLAY_FAILED
        if message.status in {DeliveryStatus.sent.value, DeliveryStatus.pending.value}:
            return DISPLAY_SENT
    if reminder.status == ReminderStatus.sent.value:
        return DISPLAY_SENT
    return DISPLAY_SCHEDULED


def process_due_reminders() -> None:
    db = SessionLocal()
    try:
        now = utcnow()
        # Arm reminders for upcoming appointments that predate this feature.
        upcoming = (
            db.query(Appointment)
            .filter(
                Appointment.start_time > now,
                Appointment.status.in_(tuple(UPCOMING_STATUSES)),
            )
            .limit(200)
            .all()
        )
        for appointment in upcoming:
            ensure_reminders(db, appointment)
        db.commit()

        due_ids = [
            row[0]
            for row in (
                db.query(AppointmentReminder.id)
                .join(Appointment, Appointment.id == AppointmentReminder.appointment_id)
                .filter(
                    AppointmentReminder.status == ReminderStatus.scheduled.value,
                    AppointmentReminder.window.in_(tuple(REMINDER_OFFSETS)),
                    AppointmentReminder.scheduled_for <= now,
                    Appointment.start_time > now,
                    Appointment.status.in_(tuple(UPCOMING_STATUSES)),
                )
                .order_by(AppointmentReminder.scheduled_for.asc())
                .limit(100)
                .all()
            )
        ]
    finally:
        db.close()

    for reminder_id in due_ids:
        try:
            run_reminder_send(reminder_id)
        except Exception:
            logger.exception("Appointment reminder send failed for %s", reminder_id)


def run_reminder_send(reminder_id: str) -> None:
    db = SessionLocal()
    try:
        send_reminder(db, reminder_id)
    finally:
        db.close()


def send_reminder(
    db: Session,
    reminder_id: str,
    *,
    force: bool = False,
    settings: Settings | None = None,
    whatsapp: MetaWhatsAppService | None = None,
) -> AppointmentReminder:
    settings = settings or get_settings()
    local_lock = _local_lock_for(reminder_id)
    if not local_lock.acquire(blocking=False):
        reminder = db.get(AppointmentReminder, reminder_id)
        if reminder is None:
            raise ReminderError("That reminder was not found.", 404)
        return reminder
    lock_key = _lock_key(reminder_id)
    if not _try_lock(db, lock_key):
        local_lock.release()
        reminder = db.get(AppointmentReminder, reminder_id)
        if reminder is None:
            raise ReminderError("That reminder was not found.", 404)
        return reminder

    try:
        reminder = (
            db.query(AppointmentReminder)
            .options(joinedload(AppointmentReminder.message))
            .filter(AppointmentReminder.id == reminder_id)
            .one_or_none()
        )
        if reminder is None:
            raise ReminderError("That reminder was not found.", 404)

        appointment = (
            db.query(Appointment)
            .options(joinedload(Appointment.patient))
            .filter(Appointment.id == reminder.appointment_id)
            .one_or_none()
        )
        if appointment is None:
            raise ReminderError("That appointment was not found.", 404)

        if appointment.status in TERMINAL_APPOINTMENT_STATUSES:
            reminder.status = ReminderStatus.not_applicable.value
            reminder.error_message = None
            db.commit()
            return reminder

        now = utcnow()
        start = _as_utc(appointment.start_time)
        due = _as_utc(reminder.scheduled_for)
        if start <= now:
            reminder.status = ReminderStatus.not_applicable.value
            reminder.error_message = None
            db.commit()
            return reminder

        if reminder.status == ReminderStatus.sent.value and reminder.message_id:
            message = reminder.message or db.get(Message, reminder.message_id)
            if message and message.whatsapp_message_id:
                return reminder

        if reminder.status == ReminderStatus.not_applicable.value and not force:
            return reminder

        if not force and due > now:
            return reminder

        patient = appointment.patient
        if patient is None:
            patient = db.get(Patient, appointment.patient_id)
        if patient is None or not (patient.phone_number or "").strip():
            _fail_reminder(db, reminder, "Patient has no WhatsApp number on file.")
            return reminder

        # Checked on every send, including manual (force) sends, against fresh patient state.
        db.refresh(patient)
        blocked = reminder_block_reason(db, patient)
        if blocked:
            _suppress_reminder(db, reminder, appointment, blocked)
            return reminder
        limited = test_recipient_block(settings, patient.phone_number)
        if limited:
            _suppress_reminder(db, reminder, appointment, limited)
            return reminder

        lookup = _resolve_template(db, settings, reminder.window)
        template = lookup.template
        if template is None:
            _fail_reminder(db, reminder, lookup.problem or "Appointment reminder template is not available.")
            return reminder

        if _reminder_no_longer_due(db, reminder, appointment, force=force):
            return reminder

        key = idempotency_key(appointment.id, reminder.window, reminder.scheduled_for)
        existing = db.query(Message).filter(Message.idempotency_key == key).one_or_none()
        if existing is None and reminder.message_id:
            linked = db.get(Message, reminder.message_id)
            legacy_key = f"appointment:{appointment.id}:reminder:{reminder.window}"
            if linked is not None and linked.idempotency_key == legacy_key:
                existing = linked
        if existing and existing.whatsapp_message_id:
            reminder.message_id = existing.id
            reminder.status = ReminderStatus.sent.value
            reminder.sent_at = existing.sent_at or utcnow()
            reminder.error_message = None
            db.commit()
            return reminder

        if existing and existing.status == DeliveryStatus.pending.value and not existing.whatsapp_message_id:
            reminder.message_id = existing.id
            reminder.status = ReminderStatus.failed.value
            reminder.error_message = (
                "A previous attempt did not confirm a WhatsApp message id. "
                "It was not retried automatically."
            )
            db.commit()
            return reminder

        try:
            body_text = render_reminder_body(
                template,
                patient=patient,
                appointment=appointment,
                clinic_name=settings.clinic_display_name,
                window=reminder.window,
            )
        except MetaAPIError as exc:
            _fail_reminder(db, reminder, f"{exc} No WhatsApp message was sent.")
            return reminder
        if existing is None:
            existing = Message(
                patient_id=patient.id,
                campaign_id=None,
                direction=MessageDirection.outbound.value,
                message_type=MessageType.template.value,
                content=body_text,
                status=DeliveryStatus.pending.value,
                idempotency_key=key,
            )
            db.add(existing)
            db.flush()
            reminder.message_id = existing.id
            db.commit()

        # Cancel or reschedule may have committed after the message row was reserved.
        if _reminder_no_longer_due(db, reminder, appointment, force=force):
            return reminder

        try:
            if settings.reminder_dry_run:
                stamp = _as_utc(reminder.scheduled_for).strftime("%Y%m%dT%H%M%SZ")
                sent = SentMessage(whatsapp_message_id=f"dry-run:{reminder.id}:{stamp}")
                logger.info(
                    "Appointment reminder %s (%s) recorded as a dry run. WhatsApp was not contacted.",
                    reminder.id,
                    reminder.window,
                )
            else:
                client = whatsapp or MetaWhatsAppService(settings)
                components = build_reminder_components(
                    template,
                    patient=patient,
                    appointment=appointment,
                    clinic_name=settings.clinic_display_name,
                    window=reminder.window,
                )
                sent = client.send_template(
                    to_e164=patient.phone_number,
                    template_name=template.name,
                    language_code=template.language,
                    components=components or None,
                )
        except MetaAPIError as exc:
            existing.error_message = str(exc)[:500]
            if exc.ambiguous:
                reminder.status = ReminderStatus.failed.value
                reminder.error_message = str(exc)[:500]
            else:
                existing.status = DeliveryStatus.failed.value
                existing.failed_at = utcnow()
                reminder.status = ReminderStatus.failed.value
                reminder.error_message = str(exc)[:500]
            db.commit()
            return reminder

        now = utcnow()
        existing.whatsapp_message_id = sent.whatsapp_message_id
        existing.status = DeliveryStatus.sent.value
        existing.sent_at = now
        existing.error_message = None
        existing.content = body_text
        reminder.message_id = existing.id
        reminder.status = ReminderStatus.sent.value
        reminder.sent_at = now
        reminder.error_message = None
        db.commit()
        db.refresh(reminder)
        return reminder
    finally:
        _unlock(db, lock_key)
        local_lock.release()


def send_due_one_hour_reminders(db: Session, appointment_id: str) -> None:
    """Send a 1-hour reminder that is already due and still before the visit.

    Booking inside the hour leaves the row scheduled with a due time in the past.
    This runs after the appointment commit so the patient is not waiting on the
    worker poll. The worker still sends any row this call does not finish.
    """
    now = utcnow()
    reminder_ids = [
        row[0]
        for row in (
            db.query(AppointmentReminder.id)
            .filter(
                AppointmentReminder.appointment_id == appointment_id,
                AppointmentReminder.window == ReminderWindow.hours_1.value,
                AppointmentReminder.status == ReminderStatus.scheduled.value,
                AppointmentReminder.scheduled_for <= now,
            )
            .all()
        )
    ]
    for reminder_id in reminder_ids:
        try:
            send_reminder(db, reminder_id)
        except Exception:
            logger.exception("Immediate 1-hour reminder failed for %s", reminder_id)
            db.rollback()


def send_reminder_now(
    db: Session,
    appointment: Appointment,
    window: str,
    *,
    settings: Settings | None = None,
    whatsapp: MetaWhatsAppService | None = None,
) -> AppointmentReminder:
    if window not in REMINDER_OFFSETS:
        raise ReminderError("Choose a 24h or 1h reminder.")
    ensure_reminders(db, appointment)
    db.commit()
    reminder = (
        db.query(AppointmentReminder)
        .filter(
            AppointmentReminder.appointment_id == appointment.id,
            AppointmentReminder.window == window,
        )
        .one_or_none()
    )
    if reminder is None:
        raise ReminderError("That reminder was not found.", 404)
    if appointment.status in TERMINAL_APPOINTMENT_STATUSES:
        raise ReminderError("Reminders are not sent for cancelled, completed, or no-show appointments.")
    if _as_utc(appointment.start_time) <= utcnow():
        raise ReminderError("Reminders are not sent after the appointment start time.")
    patient = appointment.patient or db.get(Patient, appointment.patient_id)
    if patient is not None:
        db.refresh(patient)
    blocked = reminder_block_reason(db, patient)
    if blocked:
        raise ReminderError(blocked, 409)
    if reminder.status == ReminderStatus.sent.value and reminder.message_id:
        message = db.get(Message, reminder.message_id)
        if message and message.whatsapp_message_id:
            raise ReminderError("That reminder was already sent.", 409)
    # Re-open a clean session path for locking/send after the pre-checks above.
    return send_reminder(db, reminder.id, force=True, settings=settings, whatsapp=whatsapp)


def idempotency_key(appointment_id: str, window: str, scheduled_for: datetime) -> str:
    """One send per appointment, window, and due instant.

    Moving the visit changes the due instant, so a later reminder can be sent
    without repeating the message that already went out for the old time.
    """
    due = _as_utc(scheduled_for).replace(microsecond=0)
    stamp = due.strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"appointment:{appointment_id}:reminder:{window}:{stamp}"


def _reminder_no_longer_due(
    db: Session,
    reminder: AppointmentReminder,
    appointment: Appointment,
    *,
    force: bool,
) -> bool:
    """Re-read the visit so a cancel or reschedule wins over a send already in progress."""
    db.refresh(appointment)
    db.refresh(reminder)
    now = utcnow()
    start = _as_utc(appointment.start_time)
    if appointment.status in TERMINAL_APPOINTMENT_STATUSES or start <= now:
        if reminder.status != ReminderStatus.sent.value:
            reminder.status = ReminderStatus.not_applicable.value
            reminder.error_message = None
            db.commit()
        return True
    if not force and _as_utc(reminder.scheduled_for) > now:
        return True
    if reminder.status == ReminderStatus.not_applicable.value and not force:
        return True
    return False


def _local_lock_for(reminder_id: str) -> threading.Lock:
    with _LOCAL_LOCKS_GUARD:
        lock = _LOCAL_LOCKS.get(reminder_id)
        if lock is None:
            lock = threading.Lock()
            _LOCAL_LOCKS[reminder_id] = lock
        return lock


def reminder_template_setting(settings: Settings, window: str) -> tuple[str, str]:
    """Return the template name and the env var it came from for a reminder window."""
    override = _WINDOW_TEMPLATE_FIELDS.get(window)
    if override is not None:
        field, env_name = override
        name = str(getattr(settings, field, "") or "").strip()
        if name:
            return name, env_name
    return settings.whatsapp_appointment_reminder_template_name, "WHATSAPP_APPOINTMENT_REMINDER_TEMPLATE_NAME"


def _resolve_template(db: Session, settings: Settings, window: str) -> TemplateLookup:
    name, env_name = reminder_template_setting(settings, window)
    return resolve_template(
        db,
        purpose=f"appointment {window} reminder",
        name=name,
        language=settings.whatsapp_appointment_reminder_template_language,
        name_env=env_name,
        language_env="WHATSAPP_APPOINTMENT_REMINDER_TEMPLATE_LANGUAGE",
        category=UTILITY,
        body_only=True,
    )


def _fail_reminder(db: Session, reminder: AppointmentReminder, message: str) -> None:
    reminder.status = ReminderStatus.failed.value
    reminder.error_message = message[:500]
    logger.warning(
        "Appointment reminder %s (%s) was not sent: %s",
        reminder.id,
        reminder.window,
        reminder.error_message,
    )
    db.commit()


def _suppress_reminder(db: Session, reminder: AppointmentReminder, appointment: Appointment, reason: str) -> None:
    reminder.status = ReminderStatus.suppressed.value
    reminder.error_message = reason[:500]
    write_audit(
        db,
        action="appointment.reminder_suppressed",
        entity_type="appointment",
        entity_id=appointment.id,
        details={"window": reminder.window, "reason": reason},
    )
    db.commit()


def _lock_key(reminder_id: str) -> int:
    digest = hashlib.sha256(f"reminder:{reminder_id}".encode("utf-8")).digest()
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
