"""Collect post-appointment feedback.

The request is sent when a receptionist marks the visit completed. It does not
wait for the visit's end time or for the background worker. The worker only
retries a request that was saved as due and not yet sent. A second completion
does not send again. Cancelled and no-show visits are not asked.

Dry-run is the default, including in production, until
WHATSAPP_FEEDBACK_DELIVERY=live. The public link is a random token.
"""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
import threading
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import case, func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.models.appointment import Appointment
from app.models.appointment_feedback import AppointmentFeedback
from app.models.base import utcnow
from app.models.conversation import Conversation, ConversationMessage
from app.models.enums import (
    AppointmentStatus,
    DeliveryStatus,
    FeedbackRequestStatus,
    MessageDirection,
    MessageSender,
    MessageType,
)
from app.models.message import Message
from app.models.patient import Patient
from app.services.appointments.availability import type_timing
from app.services.appointments.feedback_template import (
    build_feedback_components,
    render_feedback_body,
)
from app.services.audit import write_audit
from app.services.patients.patient_service import reminder_block_reason, reply_block_reason
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError, MetaWhatsAppService, SentMessage
from app.services.whatsapp.template_registry import TemplateLookup, resolve_template
from app.services.whatsapp.test_recipients import test_recipient_block

logger = logging.getLogger(__name__)

_LOCAL_LOCKS: dict[str, threading.Lock] = {}
_LOCAL_LOCKS_GUARD = threading.Lock()

COMMENT_PROMPT = (
    "Thank you for the rating. "
    "If you would like to add a comment, reply with it. "
    "Reply SKIP if you prefer not to."
)
ACKNOWLEDGEMENT = "Thank you for sharing your feedback. It helps the clinic."
SKIP_BUTTON_ID = "feedback-skip"
_RATING_TEXT = re.compile(r"^([1-5])(?:\s*stars?)?$", re.IGNORECASE)
_RATING_SELECTION = re.compile(r"^feedback-rate-([1-5])$")
_SKIP_TEXT = {"skip", "no comment"}
_OPEN_REPLY = {
    FeedbackRequestStatus.sent.value,
    FeedbackRequestStatus.awaiting_comment.value,
}
_ASKABLE_STATUSES = {
    AppointmentStatus.scheduled.value,
    AppointmentStatus.confirmed.value,
    AppointmentStatus.rescheduled.value,
    AppointmentStatus.completed.value,
}
_SILENT_STATUSES = {
    AppointmentStatus.cancelled.value,
    AppointmentStatus.no_show.value,
}
_MAX_COMMENT = 2000

NOT_VALID = "This feedback link is not valid."
EXPIRED = "This feedback link has expired."
UNAVAILABLE = "This feedback link is no longer available."
ALREADY = "Thank you. This feedback was already received."
BAD_RATING = "Choose a rating from 1 to 5."
RECEIVED = "Your feedback has been received. It helps the clinic."


class FeedbackError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def feedback_moment(db: Session, appointment: Appointment) -> datetime:
    """When the feedback message is due, as an absolute instant.

    The appointment end is that instant. Scheduling compares instants, so the
    clinic timezone does not shift the moment. Asia/Kolkata is used only when
    a message prints the visit time. A missing or empty duration uses the
    appointment type's saved duration, or the built-in default.
    """
    start = _as_utc(appointment.start_time)
    end = _as_utc(appointment.end_time) if appointment.end_time is not None else None
    if end is not None and end > start:
        return end
    minutes, _, _ = type_timing(db, appointment.appointment_type)
    return start + timedelta(minutes=minutes)


def ensure_visit_feedback(db: Session, appointment: Appointment) -> AppointmentFeedback | None:
    """Reserve one request when a visit is marked completed. Does not send.

    A cancelled or missed visit is not asked. A request that already went out,
    failed, or was suppressed is left in place so a later edit cannot send again.
    """
    if appointment.status in _SILENT_STATUSES:
        return withdraw_feedback(db, appointment)
    existing = _for_appointment(db, appointment.id)
    if appointment.status != AppointmentStatus.completed.value:
        return existing
    due = utcnow()
    if existing is None:
        return _insert_feedback(db, appointment, due)
    if _feedback_already_sent(existing):
        return existing
    existing.patient_id = appointment.patient_id
    existing.scheduled_for = due
    existing.status = FeedbackRequestStatus.scheduled.value
    existing.error_message = None
    existing.token_expires_at = None
    return existing


def send_due_feedback_for_appointment(db: Session, appointment_id: str) -> None:
    """Send the completed visit's request now. Other statuses are left alone."""
    appointment = db.get(Appointment, appointment_id)
    if appointment is None or appointment.status != AppointmentStatus.completed.value:
        return
    now = utcnow()
    rows = (
        db.query(AppointmentFeedback)
        .filter(
            AppointmentFeedback.appointment_id == appointment_id,
            AppointmentFeedback.status == FeedbackRequestStatus.scheduled.value,
        )
        .all()
    )
    feedback_ids: list[str] = []
    moved = False
    for row in rows:
        if _as_utc(row.scheduled_for) > now:
            row.scheduled_for = now
            moved = True
        feedback_ids.append(row.id)
    if moved:
        db.commit()
    for feedback_id in feedback_ids:
        try:
            send_feedback(db, feedback_id)
        except Exception:
            logger.exception("Immediate feedback request failed for %s", feedback_id)
            db.rollback()


def _feedback_already_sent(row: AppointmentFeedback) -> bool:
    """True when this visit must not be asked again.

    A failed or suppressed attempt counts. Repeating "Mark completed" must not
    send a second template message.
    """
    if row.sent_at is not None or row.submitted_at is not None or row.message_id is not None:
        return True
    return row.status in {
        FeedbackRequestStatus.sent.value,
        FeedbackRequestStatus.awaiting_comment.value,
        FeedbackRequestStatus.submitted.value,
        FeedbackRequestStatus.sending.value,
        FeedbackRequestStatus.failed.value,
        FeedbackRequestStatus.suppressed.value,
    }


def _insert_feedback(db: Session, appointment: Appointment, due: datetime) -> AppointmentFeedback:
    row = AppointmentFeedback(
        appointment_id=appointment.id,
        patient_id=appointment.patient_id,
        status=FeedbackRequestStatus.scheduled.value,
        idempotency_key=idempotency_key(appointment.id),
        token=_new_token(),
        scheduled_for=due,
    )
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
    except IntegrityError:
        existing = _for_appointment(db, appointment.id)
        if existing is None:
            raise
        return existing
    return row


def schedule_feedback(db: Session, appointment: Appointment) -> AppointmentFeedback | None:
    """Reserve one request for a completed visit. Does not send."""
    if appointment.status != AppointmentStatus.completed.value:
        return None
    existing = _for_appointment(db, appointment.id)
    if existing is not None:
        return _rearm_if_withdrawn(existing, appointment)
    row = AppointmentFeedback(
        appointment_id=appointment.id,
        patient_id=appointment.patient_id,
        status=FeedbackRequestStatus.scheduled.value,
        idempotency_key=idempotency_key(appointment.id),
        token=_new_token(),
        scheduled_for=utcnow(),
    )
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
    except IntegrityError:
        existing = _for_appointment(db, appointment.id)
        if existing is None:
            raise
        return _rearm_if_withdrawn(existing, appointment)
    return row


def withdraw_feedback(db: Session, appointment: Appointment) -> AppointmentFeedback | None:
    """Stop a request when the visit is no longer completed."""
    row = _for_appointment(db, appointment.id)
    if row is None or row.status in {
        FeedbackRequestStatus.submitted.value,
        FeedbackRequestStatus.not_applicable.value,
        FeedbackRequestStatus.failed.value,
        FeedbackRequestStatus.suppressed.value,
    }:
        return row
    if row.sent_at is None:
        row.error_message = "The appointment changed before the feedback request was sent."
    else:
        row.error_message = (
            "The appointment changed after the feedback request was sent. The link can no longer be used."
        )
    row.status = FeedbackRequestStatus.not_applicable.value
    return row


def process_due_feedback() -> None:
    db = SessionLocal()
    try:
        now = utcnow()
        # Visits booked before this scheduling existed still need one request.
        # Older history is left alone so a deploy does not message past patients.
        recent = (
            db.query(Appointment)
            .filter(
                Appointment.status == AppointmentStatus.completed.value,
                Appointment.end_time >= now - timedelta(hours=2),
            )
            .limit(200)
            .all()
        )
        for appointment in recent:
            if _for_appointment(db, appointment.id) is None:
                ensure_visit_feedback(db, appointment)
        db.commit()

        due_ids = [
            row[0]
            for row in (
                db.query(AppointmentFeedback.id)
                .join(Appointment, Appointment.id == AppointmentFeedback.appointment_id)
                .filter(
                    Appointment.status == AppointmentStatus.completed.value,
                    AppointmentFeedback.status.in_(
                        (
                            FeedbackRequestStatus.scheduled.value,
                            FeedbackRequestStatus.sending.value,
                        )
                    ),
                    AppointmentFeedback.scheduled_for <= now,
                )
                .order_by(AppointmentFeedback.scheduled_for.asc())
                .limit(100)
                .all()
            )
        ]
    finally:
        db.close()

    for feedback_id in due_ids:
        try:
            run_feedback_send(feedback_id)
        except Exception:
            logger.exception("Feedback request send failed for %s", feedback_id)


def run_feedback_send(feedback_id: str) -> None:
    db = SessionLocal()
    try:
        send_feedback(db, feedback_id)
    finally:
        db.close()


def send_feedback(
    db: Session,
    feedback_id: str,
    *,
    settings: Settings | None = None,
    whatsapp: MetaWhatsAppService | None = None,
) -> AppointmentFeedback | None:
    settings = settings or get_settings()
    local_lock = _local_lock_for(feedback_id)
    if not local_lock.acquire(blocking=False):
        return db.get(AppointmentFeedback, feedback_id)
    lock_key = _lock_key(feedback_id)
    if not _try_lock(db, lock_key):
        local_lock.release()
        return db.get(AppointmentFeedback, feedback_id)

    try:
        row = (
            db.query(AppointmentFeedback)
            .options(joinedload(AppointmentFeedback.message))
            .filter(AppointmentFeedback.id == feedback_id)
            .one_or_none()
        )
        if row is None:
            return None
        if row.status == FeedbackRequestStatus.sending.value:
            return _close_unconfirmed(db, row)
        if row.status != FeedbackRequestStatus.scheduled.value:
            return row
        if _as_utc(row.scheduled_for) > utcnow():
            return row

        appointment = (
            db.query(Appointment)
            .options(joinedload(Appointment.patient))
            .filter(Appointment.id == row.appointment_id)
            .one_or_none()
        )
        if appointment is None or appointment.status in _SILENT_STATUSES:
            _close(db, row, FeedbackRequestStatus.not_applicable.value, "The appointment is not eligible for feedback.")
            return row
        if appointment.status != AppointmentStatus.completed.value:
            return row

        patient = appointment.patient or db.get(Patient, appointment.patient_id)
        if patient is None or not (patient.phone_number or "").strip():
            _close(db, row, FeedbackRequestStatus.failed.value, "Patient has no WhatsApp number on file.")
            return row
        row.patient_id = patient.id
        db.refresh(patient)
        blocked = reminder_block_reason(db, patient)
        if blocked:
            row.status = FeedbackRequestStatus.suppressed.value
            row.error_message = blocked[:500]
            write_audit(
                db,
                action="appointment.feedback_suppressed",
                entity_type="appointment",
                entity_id=appointment.id,
                details={"reason": blocked},
            )
            logger.info(
                "Appointment %s feedback request suppressed. WhatsApp was not contacted.",
                appointment.id,
            )
            db.commit()
            return row
        limited = test_recipient_block(settings, patient.phone_number)
        if limited:
            row.status = FeedbackRequestStatus.suppressed.value
            row.error_message = limited[:500]
            write_audit(
                db,
                action="appointment.feedback_suppressed",
                entity_type="appointment",
                entity_id=appointment.id,
                details={"reason": limited},
            )
            logger.info(
                "Appointment %s feedback request suppressed. WhatsApp was not contacted.",
                appointment.id,
            )
            db.commit()
            return row

        lookup = _resolve_template(db, settings)
        template = lookup.template
        if template is None:
            _close(db, row, FeedbackRequestStatus.failed.value, lookup.problem)
            return row

        existing = db.query(Message).filter(Message.idempotency_key == row.idempotency_key).one_or_none()
        if existing and existing.whatsapp_message_id:
            _mark_sent(db, row, existing, settings)
            return row
        if existing and existing.status == DeliveryStatus.pending.value and not existing.whatsapp_message_id:
            row.message_id = existing.id
            _close(
                db,
                row,
                FeedbackRequestStatus.failed.value,
                "A previous attempt did not confirm a WhatsApp message id. It was not retried automatically.",
            )
            return row

        try:
            body_text = render_feedback_body(template, patient.name)
            components = build_feedback_components(template, patient_name=patient.name, token=row.token)
        except MetaAPIError as exc:
            _close(db, row, FeedbackRequestStatus.failed.value, str(exc)[:500])
            return row

        if existing is None:
            existing = Message(
                patient_id=patient.id,
                campaign_id=None,
                direction=MessageDirection.outbound.value,
                message_type=MessageType.template.value,
                content=body_text,
                status=DeliveryStatus.pending.value,
                idempotency_key=row.idempotency_key,
            )
            db.add(existing)
            db.flush()
        row.message_id = existing.id
        row.status = FeedbackRequestStatus.sending.value
        row.patient_id = patient.id
        db.commit()

        db.refresh(appointment)
        db.refresh(row)
        if row.status != FeedbackRequestStatus.sending.value or appointment.status != AppointmentStatus.completed.value:
            if row.status == FeedbackRequestStatus.sending.value:
                existing.status = DeliveryStatus.failed.value
                existing.failed_at = utcnow()
                existing.error_message = "The appointment changed before the feedback request was sent."
                _close(
                    db,
                    row,
                    FeedbackRequestStatus.not_applicable.value,
                    "The appointment changed before the feedback request was sent.",
                )
            return row

        try:
            if settings.feedback_dry_run:
                sent = SentMessage(whatsapp_message_id=f"dry-run:{row.id}")
                logger.info(
                    "Appointment %s feedback request recorded as a dry run. WhatsApp was not contacted.",
                    appointment.id,
                )
            else:
                client = whatsapp or MetaWhatsAppService(settings)
                sent = client.send_template(
                    to_e164=patient.phone_number,
                    template_name=template.name,
                    language_code=template.language,
                    components=components,
                )
        except MetaAPIError as exc:
            existing.error_message = str(exc)[:500]
            if exc.error_code is not None:
                existing.error_code = str(exc.error_code)
            row.error_message = str(exc)[:500]
            row.status = FeedbackRequestStatus.failed.value
            if not exc.ambiguous:
                existing.status = DeliveryStatus.failed.value
                existing.failed_at = utcnow()
            logger.warning(
                "Appointment %s feedback request was not sent: %s",
                appointment.id,
                row.error_message,
            )
            db.commit()
            return row

        db.refresh(appointment)
        now = utcnow()
        existing.whatsapp_message_id = sent.whatsapp_message_id
        existing.status = DeliveryStatus.sent.value
        existing.sent_at = now
        existing.error_message = None
        existing.content = body_text
        row.message_id = existing.id
        row.sent_at = now
        row.token_expires_at = now + timedelta(hours=settings.feedback_link_valid_hours)
        row.error_message = None
        if appointment.status != AppointmentStatus.completed.value:
            row.status = FeedbackRequestStatus.not_applicable.value
            row.error_message = (
                "The appointment changed after the feedback request was sent. The link can no longer be used."
            )
        else:
            row.status = FeedbackRequestStatus.sent.value
        db.commit()
        db.refresh(row)
        return row
    finally:
        _unlock(db, lock_key)
        local_lock.release()


def submit_feedback(db: Session, token: str, rating: object, comments: object) -> str:
    """Store one rating for a private link. Raises FeedbackError with a public message."""
    row = _row_for_token(db, token)
    _ensure_submittable(row)
    parsed = parse_rating(rating)
    text_value = clean_comments(comments, strict=True)
    now = utcnow()
    updated = (
        db.query(AppointmentFeedback)
        .filter(
            AppointmentFeedback.id == row.id,
            AppointmentFeedback.status.in_(tuple(_OPEN_REPLY)),
        )
        .update(
            {
                AppointmentFeedback.rating: parsed,
                AppointmentFeedback.comments: text_value,
                AppointmentFeedback.status: FeedbackRequestStatus.submitted.value,
                AppointmentFeedback.submitted_at: now,
                AppointmentFeedback.updated_at: now,
            },
            synchronize_session=False,
        )
    )
    if updated != 1:
        db.rollback()
        raise FeedbackError(ALREADY, 409)
    write_audit(
        db,
        action="appointment.feedback_submitted",
        entity_type="appointment",
        entity_id=row.appointment_id,
        details={"rating": parsed, "channel": "link"},
    )
    db.commit()
    return RECEIVED


def feedback_page_state(db: Session, token: str) -> tuple[int, str, str | None]:
    """Return an HTTP status, a page kind, and a public error for a token.

    Kinds are ``form``, ``thanks``, and ``message``. The error is safe to show.
    """
    try:
        row = _row_for_token(db, token)
        _ensure_submittable(row)
    except FeedbackError as exc:
        if exc.status_code == 409:
            return 200, "thanks", None
        return exc.status_code, "message", str(exc)
    return 200, "form", None


def handle_inbound_feedback(
    db: Session,
    patient: Patient,
    conversation: Conversation,
    text_value: str,
    selection_id: str | None,
    wamid: str,
    *,
    allow_reply: bool,
) -> bool:
    """Capture a rating or comment when this patient has an open request.

    Returns True when the inbound message belongs to that request. A normal
    clinic question is left for the FAQ flow.
    """
    row = _open_reply_row(db, patient.id)
    if row is None:
        return False
    if wamid and wamid in {row.rating_message_id, row.comment_message_id}:
        _ensure_follow_up(db, patient, conversation, row, allow_reply=allow_reply)
        return True

    if row.status == FeedbackRequestStatus.sent.value:
        rating = _parse_rating(text_value, selection_id)
        if rating is None:
            return False
        row.rating = rating
        row.status = FeedbackRequestStatus.awaiting_comment.value
        row.rating_message_id = wamid or None
        db.commit()
        if allow_reply:
            _send_follow_up(db, patient, conversation, row, COMMENT_PROMPT, "prompt", interactive=True)
        return True

    if _is_skip(text_value, selection_id):
        _store_whatsapp_submission(db, row, patient, conversation, None, wamid, allow_reply=allow_reply)
        return True
    if _parse_rating(text_value, selection_id) is not None and _looks_like_rating(text_value, selection_id):
        rating = _parse_rating(text_value, selection_id)
        row.rating = rating
        row.rating_message_id = wamid or row.rating_message_id
        db.commit()
        if allow_reply:
            _send_follow_up(db, patient, conversation, row, COMMENT_PROMPT, "prompt", interactive=True)
        return True
    comment = clean_comments(text_value, strict=False)
    if comment is None:
        return True
    _store_whatsapp_submission(db, row, patient, conversation, comment, wamid, allow_reply=allow_reply)
    return True


def list_feedback(
    db: Session,
    *,
    rating: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    unanswered: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[AppointmentFeedback], int, dict]:
    moment = case(
        (
            AppointmentFeedback.status == FeedbackRequestStatus.submitted.value,
            AppointmentFeedback.submitted_at,
        ),
        else_=AppointmentFeedback.created_at,
    )
    query = db.query(AppointmentFeedback)
    if rating is not None:
        query = query.filter(AppointmentFeedback.rating == rating)
    if unanswered:
        query = query.filter(AppointmentFeedback.status.in_(tuple(_OPEN_REPLY)))
    if date_from is not None:
        query = query.filter(moment >= _day_start(date_from))
    if date_to is not None:
        query = query.filter(moment < _day_start(date_to + timedelta(days=1)))

    total = query.count()
    rows = (
        query.options(
            joinedload(AppointmentFeedback.patient),
            joinedload(AppointmentFeedback.appointment),
            joinedload(AppointmentFeedback.message),
        )
        .order_by(AppointmentFeedback.created_at.desc(), AppointmentFeedback.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    summary = _summary(db, date_from=date_from, date_to=date_to)
    return rows, total, summary


def notice_status(row: AppointmentFeedback) -> str:
    """Status shown on the appointment. A later webhook can move Sent to Failed."""
    if row.status == FeedbackRequestStatus.suppressed.value:
        return "Suppressed"
    if row.status == FeedbackRequestStatus.failed.value:
        return "Failed"
    if row.status == FeedbackRequestStatus.not_applicable.value and row.sent_at is None:
        return "Not applicable"
    message = row.message
    if message is not None:
        if message.status in {DeliveryStatus.delivered.value, DeliveryStatus.read.value}:
            return "Delivered"
        if message.status == DeliveryStatus.failed.value:
            return "Failed"
        if message.status == DeliveryStatus.pending.value:
            return "Pending"
        if message.status == DeliveryStatus.sent.value:
            return "Sent"
    if row.status in _OPEN_REPLY | {FeedbackRequestStatus.submitted.value}:
        return "Sent"
    if row.status == FeedbackRequestStatus.sending.value:
        return "Pending"
    return "Pending"


def feedback_notice(row: AppointmentFeedback) -> dict:
    message = row.message
    error = row.error_message
    if message is not None and message.error_message and (
        not error or message.status == DeliveryStatus.failed.value
    ):
        error = message.error_message
    return {
        "status": notice_status(row),
        "sent_at": row.sent_at,
        "error_message": error,
        "whatsapp_message_id": message.whatsapp_message_id if message is not None else None,
    }


def feedback_for_appointment(db: Session, appointment_id: str) -> AppointmentFeedback | None:
    return (
        db.query(AppointmentFeedback)
        .options(joinedload(AppointmentFeedback.message))
        .filter(AppointmentFeedback.appointment_id == appointment_id)
        .one_or_none()
    )


def delivery_status(row: AppointmentFeedback) -> str:
    if row.status == FeedbackRequestStatus.suppressed.value:
        return "Not sent"
    if row.status == FeedbackRequestStatus.scheduled.value:
        return "Not sent"
    if row.status == FeedbackRequestStatus.sending.value:
        return "Sending"
    if row.status == FeedbackRequestStatus.failed.value and row.message is None:
        return "Failed"
    if row.status == FeedbackRequestStatus.not_applicable.value and row.sent_at is None:
        return "Not sent"
    message = row.message
    if message is None:
        if row.sent_at is not None or row.status in _OPEN_REPLY | {FeedbackRequestStatus.submitted.value}:
            return "Sent"
        return "Not sent"
    if message.status == DeliveryStatus.read.value:
        return "Read"
    if message.status == DeliveryStatus.delivered.value:
        return "Delivered"
    if message.status == DeliveryStatus.failed.value:
        return "Failed"
    if message.status in {DeliveryStatus.sent.value, DeliveryStatus.pending.value}:
        return "Sent"
    return "Not sent"


def parse_rating(value: object) -> int:
    if isinstance(value, bool) or value is None:
        raise FeedbackError(BAD_RATING, 422)
    if isinstance(value, int) and value in {1, 2, 3, 4, 5}:
        return value
    text_value = str(value).strip()
    if text_value in {"1", "2", "3", "4", "5"}:
        return int(text_value)
    raise FeedbackError(BAD_RATING, 422)


def clean_comments(value: object, *, strict: bool) -> str | None:
    if value is None:
        return None
    cleaned = str(value).replace("\x00", "").strip()
    if not cleaned:
        return None
    if len(cleaned) > _MAX_COMMENT:
        if strict:
            raise FeedbackError("Comments must be 2000 characters or fewer.", 422)
        cleaned = cleaned[:_MAX_COMMENT].rstrip()
    return cleaned


def idempotency_key(appointment_id: str) -> str:
    return f"appointment:{appointment_id}:feedback"


def _summary(db: Session, *, date_from: date | None, date_to: date | None) -> dict:
    submitted = db.query(AppointmentFeedback.rating, func.count()).filter(
        AppointmentFeedback.status == FeedbackRequestStatus.submitted.value,
        AppointmentFeedback.rating.is_not(None),
    )
    unanswered = db.query(func.count()).select_from(AppointmentFeedback).filter(
        AppointmentFeedback.status.in_(tuple(_OPEN_REPLY))
    )
    if date_from is not None:
        start = _day_start(date_from)
        submitted = submitted.filter(AppointmentFeedback.submitted_at >= start)
        unanswered = unanswered.filter(AppointmentFeedback.sent_at >= start)
    if date_to is not None:
        end = _day_start(date_to + timedelta(days=1))
        submitted = submitted.filter(AppointmentFeedback.submitted_at < end)
        unanswered = unanswered.filter(AppointmentFeedback.sent_at < end)
    counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    total_score = 0
    total = 0
    for rating, count in submitted.group_by(AppointmentFeedback.rating).all():
        if rating in counts:
            counts[int(rating)] = int(count)
            total += int(count)
            total_score += int(rating) * int(count)
    average = None
    if total:
        average = float(
            (Decimal(total_score) / Decimal(total)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        )
    return {
        "total_responses": total,
        "average_rating": average,
        "distribution": {str(star): counts[star] for star in range(1, 6)},
        "unanswered": int(unanswered.scalar() or 0),
    }


def _store_whatsapp_submission(
    db: Session,
    row: AppointmentFeedback,
    patient: Patient,
    conversation: Conversation,
    comments: str | None,
    wamid: str,
    *,
    allow_reply: bool,
) -> None:
    now = utcnow()
    updated = (
        db.query(AppointmentFeedback)
        .filter(
            AppointmentFeedback.id == row.id,
            AppointmentFeedback.status.in_(tuple(_OPEN_REPLY)),
        )
        .update(
            {
                AppointmentFeedback.comments: comments,
                AppointmentFeedback.status: FeedbackRequestStatus.submitted.value,
                AppointmentFeedback.submitted_at: now,
                AppointmentFeedback.comment_message_id: wamid or None,
                AppointmentFeedback.updated_at: now,
            },
            synchronize_session=False,
        )
    )
    if updated != 1:
        db.rollback()
        return
    write_audit(
        db,
        action="appointment.feedback_submitted",
        entity_type="appointment",
        entity_id=row.appointment_id,
        details={"rating": row.rating, "channel": "whatsapp"},
    )
    db.commit()
    if allow_reply:
        db.refresh(row)
        _send_follow_up(db, patient, conversation, row, ACKNOWLEDGEMENT, "ack", interactive=False)


def _ensure_follow_up(
    db: Session,
    patient: Patient,
    conversation: Conversation,
    row: AppointmentFeedback,
    *,
    allow_reply: bool,
) -> None:
    if not allow_reply:
        return
    if row.status == FeedbackRequestStatus.awaiting_comment.value:
        _send_follow_up(db, patient, conversation, row, COMMENT_PROMPT, "prompt", interactive=True)
    elif row.status == FeedbackRequestStatus.submitted.value:
        _send_follow_up(db, patient, conversation, row, ACKNOWLEDGEMENT, "ack", interactive=False)


def _send_follow_up(
    db: Session,
    patient: Patient,
    conversation: Conversation,
    row: AppointmentFeedback,
    body: str,
    kind: str,
    *,
    interactive: bool,
) -> None:
    if reply_block_reason(db, patient):
        return
    key = f"feedback:{row.id}:{kind}"
    existing = db.query(Message).filter(Message.idempotency_key == key).one_or_none()
    if existing is not None:
        return
    settings = get_settings()
    message_type = MessageType.text.value
    try:
        if settings.feedback_dry_run:
            wamid = f"dry-run:{row.id}:{kind}"
            logger.info(
                "Appointment %s feedback %s recorded as a dry run. WhatsApp was not contacted.",
                row.appointment_id,
                kind,
            )
        elif interactive:
            sent = MetaWhatsAppService(settings).send_interactive(
                to_e164=patient.phone_number,
                body=body,
                kind="buttons",
                sections=[{"title": "Options", "rows": [{"id": SKIP_BUTTON_ID, "title": "Skip"}]}],
            )
            wamid = sent.whatsapp_message_id
            message_type = MessageType.interactive.value
        else:
            sent = MetaWhatsAppService(settings).send_text(to_e164=patient.phone_number, body=body)
            wamid = sent.whatsapp_message_id
    except MetaAPIError as exc:
        logger.warning("Feedback follow-up was not sent: %s", exc)
        return

    now = utcnow()
    transport = Message(
        patient_id=patient.id,
        conversation_id=conversation.id,
        direction=MessageDirection.outbound.value,
        message_type=message_type,
        whatsapp_message_id=wamid,
        content=body,
        status=DeliveryStatus.sent.value,
        idempotency_key=key,
        sent_at=now,
    )
    db.add(transport)
    db.flush()
    db.add(
        ConversationMessage(
            conversation_id=conversation.id,
            message_id=transport.id,
            sender=MessageSender.system.value,
            message_type=message_type,
            content=body,
            ai_generated=False,
        )
    )
    conversation.last_message_at = now
    conversation.updated_at = now
    db.commit()


def _open_reply_row(db: Session, patient_id: str) -> AppointmentFeedback | None:
    rows = (
        db.query(AppointmentFeedback)
        .join(Appointment, Appointment.id == AppointmentFeedback.appointment_id)
        .filter(
            AppointmentFeedback.patient_id == patient_id,
            AppointmentFeedback.status.in_(tuple(_OPEN_REPLY)),
            Appointment.status.in_(tuple(_ASKABLE_STATUSES)),
        )
        .order_by(AppointmentFeedback.sent_at.desc(), AppointmentFeedback.created_at.desc())
        .all()
    )
    now = utcnow()
    for row in rows:
        if row.token_expires_at is not None and _as_utc(row.token_expires_at) <= now:
            continue
        return row
    return None


def _row_for_token(db: Session, token: str) -> AppointmentFeedback:
    cleaned = (token or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", cleaned):
        raise FeedbackError(NOT_VALID, 404)
    row = (
        db.query(AppointmentFeedback)
        .options(joinedload(AppointmentFeedback.appointment))
        .filter(AppointmentFeedback.token == cleaned)
        .one_or_none()
    )
    if row is None:
        raise FeedbackError(NOT_VALID, 404)
    return row


def _ensure_submittable(row: AppointmentFeedback) -> None:
    if row.status == FeedbackRequestStatus.submitted.value:
        raise FeedbackError(ALREADY, 409)
    if row.status == FeedbackRequestStatus.not_applicable.value:
        raise FeedbackError(UNAVAILABLE, 410)
    if row.status not in _OPEN_REPLY:
        raise FeedbackError(NOT_VALID, 404)
    appointment = row.appointment
    if appointment is None or appointment.status not in _ASKABLE_STATUSES:
        raise FeedbackError(UNAVAILABLE, 410)
    if row.token_expires_at is not None and _as_utc(row.token_expires_at) <= utcnow():
        raise FeedbackError(EXPIRED, 410)


def _for_appointment(db: Session, appointment_id: str) -> AppointmentFeedback | None:
    return (
        db.query(AppointmentFeedback)
        .filter(AppointmentFeedback.appointment_id == appointment_id)
        .one_or_none()
    )


def _rearm_if_withdrawn(row: AppointmentFeedback, appointment: Appointment) -> AppointmentFeedback:
    if row.status != FeedbackRequestStatus.not_applicable.value:
        return row
    if row.sent_at is not None or row.message_id is not None or row.submitted_at is not None:
        return row
    if appointment.status != AppointmentStatus.completed.value:
        return row
    row.status = FeedbackRequestStatus.scheduled.value
    row.patient_id = appointment.patient_id
    row.scheduled_for = utcnow()
    row.token_expires_at = None
    row.error_message = None
    return row


def _resolve_template(db: Session, settings: Settings) -> TemplateLookup:
    return resolve_template(
        db,
        purpose="feedback request",
        name=settings.whatsapp_appointment_feedback_template_name,
        language=settings.whatsapp_appointment_feedback_template_language,
        name_env="WHATSAPP_APPOINTMENT_FEEDBACK_TEMPLATE_NAME",
        language_env="WHATSAPP_APPOINTMENT_FEEDBACK_TEMPLATE_LANGUAGE",
        category=None,
        body_only=False,
    )


def _mark_sent(db: Session, row: AppointmentFeedback, message: Message, settings: Settings) -> None:
    now = message.sent_at or utcnow()
    row.message_id = message.id
    row.status = FeedbackRequestStatus.sent.value
    row.sent_at = now
    row.token_expires_at = row.token_expires_at or (now + timedelta(hours=settings.feedback_link_valid_hours))
    row.error_message = None
    db.commit()


def _close(db: Session, row: AppointmentFeedback, status: str, message: str | None) -> None:
    row.status = status
    row.error_message = message[:500] if message else None
    if status == FeedbackRequestStatus.failed.value and message:
        logger.warning(
            "Appointment %s feedback request was not sent: %s",
            row.appointment_id,
            row.error_message,
        )
    db.commit()


def _close_unconfirmed(db: Session, row: AppointmentFeedback) -> AppointmentFeedback:
    message = row.message or (db.get(Message, row.message_id) if row.message_id else None)
    if message is not None and message.whatsapp_message_id:
        _mark_sent(db, row, message, get_settings())
        return row
    row.message_id = message.id if message is not None else row.message_id
    _close(
        db,
        row,
        FeedbackRequestStatus.failed.value,
        "A previous attempt did not confirm a WhatsApp message id. It was not retried automatically.",
    )
    return row


def _parse_rating(text_value: str, selection_id: str | None) -> int | None:
    if selection_id:
        selected = selection_id.strip()
        match = _RATING_SELECTION.fullmatch(selected)
        if match:
            return int(match.group(1))
        if selected in {"1", "2", "3", "4", "5"}:
            return int(selected)
    match = _RATING_TEXT.fullmatch(" ".join((text_value or "").split()))
    if match:
        return int(match.group(1))
    return None


def _looks_like_rating(text_value: str, selection_id: str | None) -> bool:
    if selection_id and (
        _RATING_SELECTION.fullmatch(selection_id.strip()) or selection_id.strip() in {"1", "2", "3", "4", "5"}
    ):
        return True
    return _RATING_TEXT.fullmatch(" ".join((text_value or "").split())) is not None


def _is_skip(text_value: str, selection_id: str | None) -> bool:
    if selection_id and selection_id.strip() == SKIP_BUTTON_ID:
        return True
    return " ".join((text_value or "").split()).lower() in _SKIP_TEXT


def _new_token() -> str:
    return secrets.token_urlsafe(32)


def _day_start(value: date) -> datetime:
    return datetime.combine(value, time.min, tzinfo=UTC)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _local_lock_for(feedback_id: str) -> threading.Lock:
    with _LOCAL_LOCKS_GUARD:
        lock = _LOCAL_LOCKS.get(feedback_id)
        if lock is None:
            lock = threading.Lock()
            _LOCAL_LOCKS[feedback_id] = lock
        return lock


def _lock_key(feedback_id: str) -> int:
    digest = hashlib.sha256(f"feedback:{feedback_id}".encode("utf-8")).digest()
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
