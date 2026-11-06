"""Consultation requests the clinic reviews before anyone books a visit.

Creating or updating a request does not send WhatsApp, create an appointment,
or arm a reminder. Those stay on the appointment services.

A WhatsApp booking intent reuses one open request per conversation. Open means
the clinic has not finished with it (`new` or `contacted`). A request that is
`scheduled`, `declined`, or `withdrawn` is finished, so a later booking message
starts a new request. Marking a request scheduled does not create an appointment.
"""

import re

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.appointment import Appointment
from app.models.base import utcnow
from app.models.consultation_request import ConsultationRequest
from app.models.conversation import Conversation
from app.models.enums import AppointmentType, ConsultationSource, ConsultationStatus
from app.models.patient import Patient
from app.services.audit import write_audit
from app.services.patients.patient_service import get_patient_by_phone
from app.services.whatsapp.phone import normalize_phone


class ConsultationError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


# Still waiting on the clinic. A second booking message must not open another row.
OPEN_REQUEST_STATUSES = frozenset({ConsultationStatus.new.value, ConsultationStatus.contacted.value})
# Finished for this enquiry. A later booking message may start a new request.
CLOSED_REQUEST_STATUSES = frozenset(
    {
        ConsultationStatus.scheduled.value,
        ConsultationStatus.declined.value,
        ConsultationStatus.withdrawn.value,
    }
)

_TIMING_TOKEN = re.compile(
    r"\b(?:today|tonight|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"\d{1,2}(?::\d{2})?\s*(?:am|pm))\b",
    re.IGNORECASE,
)


def create_consultation_request(
    db: Session,
    *,
    patient_id: str | None,
    name: str | None,
    phone_number: str | None,
    email: str | None,
    service: str | None,
    concern: str,
    preferred_timing: str,
    source: str,
    status: str,
    conversation_id: str | None,
    appointment_id: str | None,
    notes: str,
    actor_id: str | None,
) -> ConsultationRequest:
    row = insert_consultation_request(
        db,
        patient_id=patient_id,
        name=name,
        phone_number=phone_number,
        email=email,
        service=service,
        concern=concern,
        preferred_timing=preferred_timing,
        source=source,
        status=status,
        conversation_id=conversation_id,
        appointment_id=appointment_id,
        notes=notes,
        actor_id=actor_id,
    )
    db.commit()
    return _reload(db, row.id)


def insert_consultation_request(
    db: Session,
    *,
    patient_id: str | None,
    name: str | None,
    phone_number: str | None,
    email: str | None,
    service: str | None,
    concern: str,
    preferred_timing: str,
    source: str,
    status: str,
    conversation_id: str | None,
    appointment_id: str | None,
    notes: str,
    actor_id: str | None,
) -> ConsultationRequest:
    """Add a request and its audit row. The caller commits."""
    resolved = _resolve(
        db,
        patient_id=patient_id,
        name=name,
        phone_number=phone_number,
        email=email,
        conversation_id=conversation_id,
        appointment_id=appointment_id,
    )
    row = ConsultationRequest(
        patient_id=resolved.patient.id if resolved.patient is not None else None,
        name=resolved.name,
        phone_number=resolved.phone_number,
        email=resolved.email,
        service=_service(service) if service else None,
        concern=_concern(concern),
        preferred_timing=_timing(preferred_timing),
        source=_source(source),
        status=_status(status),
        conversation_id=resolved.conversation.id if resolved.conversation is not None else None,
        appointment_id=resolved.appointment.id if resolved.appointment is not None else None,
        notes=_notes(notes),
    )
    db.add(row)
    db.flush()
    write_audit(
        db,
        action="consultation_request.created",
        entity_type="consultation_request",
        entity_id=row.id,
        actor_id=actor_id,
        details={
            "patient_id": row.patient_id,
            "status": row.status,
            "source": row.source,
            "appointment_id": row.appointment_id,
        },
    )
    return row


def record_whatsapp_appointment_request(
    db: Session,
    *,
    patient: Patient | None,
    conversation: Conversation,
    message: str,
    concern: str | None = None,
    preferred_timing: str | None = None,
) -> ConsultationRequest:
    """Record a booking the FAQ detector already classified as an appointment request.

    Does not send WhatsApp, create an appointment, arm a reminder, or change consent.
    An open request already linked to this conversation is returned unchanged.
    Explicit concern and timing are used when the menu collected them. Otherwise the
    patient's message is stored, and a time is taken from it when one was written.
    """
    existing = open_consultation_request(db, conversation.id)
    if existing is not None:
        return existing

    linked = patient
    if linked is None and conversation.patient_id:
        linked = db.get(Patient, conversation.patient_id)
    stored_concern = _message_concern(message) if concern is None else _concern(concern[:4000])
    if preferred_timing is None:
        stored_timing = preferred_timing_from_message(message)
    else:
        stored_timing = _timing(preferred_timing[:255])
    return insert_consultation_request(
        db,
        patient_id=linked.id if linked is not None else None,
        name=linked.name if linked is not None else None,
        phone_number=linked.phone_number if linked is not None else None,
        email=linked.email if linked is not None else None,
        service=None,
        concern=stored_concern,
        preferred_timing=stored_timing,
        source=ConsultationSource.whatsapp.value,
        status=ConsultationStatus.new.value,
        conversation_id=conversation.id,
        appointment_id=None,
        notes="",
        actor_id=None,
    )


def finished_request_status(status: str) -> bool:
    """A finished request does not block a later booking from the same conversation."""
    return status in CLOSED_REQUEST_STATUSES


def open_consultation_request(db: Session, conversation_id: str) -> ConsultationRequest | None:
    return (
        db.query(ConsultationRequest)
        .filter(
            ConsultationRequest.conversation_id == conversation_id,
            ConsultationRequest.status.in_(OPEN_REQUEST_STATUSES),
        )
        .order_by(ConsultationRequest.created_at.asc(), ConsultationRequest.id.asc())
        .first()
    )


def preferred_timing_from_message(message: str) -> str:
    tokens = [match.group(0).lower() for match in _TIMING_TOKEN.finditer(message or "")]
    return " ".join(tokens)[:255]


def list_consultation_requests(
    db: Session,
    *,
    status: str | None = None,
    source: str | None = None,
    patient_id: str | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[ConsultationRequest], int]:
    query = db.query(ConsultationRequest)
    if status:
        query = query.filter(ConsultationRequest.status == _status(status))
    if source:
        query = query.filter(ConsultationRequest.source == _source(source))
    if patient_id:
        query = query.filter(ConsultationRequest.patient_id == patient_id.strip())
    if search and search.strip():
        like = f"%{search.strip()}%"
        query = query.filter(
            or_(
                ConsultationRequest.name.ilike(like),
                ConsultationRequest.phone_number.ilike(like),
                ConsultationRequest.concern.ilike(like),
            )
        )
    total = query.with_entities(func.count(ConsultationRequest.id)).scalar() or 0
    rows = (
        query.order_by(ConsultationRequest.created_at.desc(), ConsultationRequest.id.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return rows, int(total)


def get_consultation_request(db: Session, request_id: str) -> ConsultationRequest | None:
    return db.get(ConsultationRequest, request_id)


def update_consultation_request(
    db: Session,
    row: ConsultationRequest,
    changes: dict,
    actor_id: str | None,
) -> ConsultationRequest:
    if not changes:
        return row

    patient_id = row.patient_id if "patient_id" not in changes else changes["patient_id"]
    name = row.name if "name" not in changes else changes["name"]
    phone_number = row.phone_number if "phone_number" not in changes else changes["phone_number"]
    email = row.email if "email" not in changes else changes["email"]
    conversation_id = row.conversation_id if "conversation_id" not in changes else changes["conversation_id"]
    appointment_id = row.appointment_id if "appointment_id" not in changes else changes["appointment_id"]

    resolved = _resolve(
        db,
        patient_id=patient_id,
        name=name,
        phone_number=phone_number,
        email=email,
        conversation_id=conversation_id,
        appointment_id=appointment_id,
        keep_explicit_name="name" in changes and bool(name),
        keep_explicit_email="email" in changes,
    )
    row.patient_id = resolved.patient.id if resolved.patient is not None else None
    row.name = resolved.name
    row.phone_number = resolved.phone_number
    row.email = resolved.email
    row.conversation_id = resolved.conversation.id if resolved.conversation is not None else None
    row.appointment_id = resolved.appointment.id if resolved.appointment is not None else None

    if "service" in changes:
        row.service = _service(changes["service"]) if changes["service"] else None
    if "concern" in changes:
        row.concern = _concern(changes["concern"])
    if "preferred_timing" in changes:
        row.preferred_timing = _timing(changes["preferred_timing"] or "")
    if "source" in changes and changes["source"] is not None:
        row.source = _source(_enum_text(changes["source"]))
    if "status" in changes and changes["status"] is not None:
        row.status = _status(_enum_text(changes["status"]))
    if "notes" in changes and changes["notes"] is not None:
        row.notes = _notes(changes["notes"])
    row.updated_at = utcnow()

    write_audit(
        db,
        action="consultation_request.updated",
        entity_type="consultation_request",
        entity_id=row.id,
        actor_id=actor_id,
        details={"status": row.status, "patient_id": row.patient_id, "appointment_id": row.appointment_id},
    )
    db.commit()
    return _reload(db, row.id)


class _Resolved:
    def __init__(
        self,
        *,
        patient: Patient | None,
        name: str,
        phone_number: str,
        email: str | None,
        conversation: Conversation | None,
        appointment: Appointment | None,
    ) -> None:
        self.patient = patient
        self.name = name
        self.phone_number = phone_number
        self.email = email
        self.conversation = conversation
        self.appointment = appointment


def _resolve(
    db: Session,
    *,
    patient_id: str | None,
    name: str | None,
    phone_number: str | None,
    email: str | None,
    conversation_id: str | None,
    appointment_id: str | None,
    keep_explicit_name: bool = False,
    keep_explicit_email: bool = False,
) -> _Resolved:
    conversation = _conversation(db, conversation_id) if conversation_id else None
    appointment = _appointment(db, appointment_id) if appointment_id else None
    patient = _patient(db, patient_id) if patient_id else None

    if patient is None and conversation is not None:
        patient = _patient(db, conversation.patient_id)
    if patient is None and appointment is not None:
        patient = _patient(db, appointment.patient_id)

    phone = normalize_phone(phone_number) if phone_number else None
    if patient is not None and phone is not None and phone != patient.phone_number:
        raise ConsultationError("That phone number does not match the selected patient.", 409)
    if phone is None:
        if patient is None:
            raise ConsultationError("Enter a phone number.", 422)
        phone = patient.phone_number
    elif patient is None:
        patient = get_patient_by_phone(db, phone)

    if conversation is not None and patient is not None and conversation.patient_id != patient.id:
        raise ConsultationError("That conversation belongs to a different patient.", 409)
    if appointment is not None and patient is not None and appointment.patient_id != patient.id:
        raise ConsultationError("That appointment belongs to a different patient.", 409)
    if appointment is not None and patient is None:
        patient = _patient(db, appointment.patient_id)
        if phone != patient.phone_number:
            raise ConsultationError("That phone number does not match the selected patient.", 409)

    cleaned_name = " ".join((name or "").split())
    if patient is not None and not cleaned_name and not keep_explicit_name:
        cleaned_name = patient.name
    if not cleaned_name:
        raise ConsultationError("Enter the person's name.", 422)
    if len(cleaned_name) > 255:
        raise ConsultationError("Name is too long.", 422)

    if keep_explicit_email:
        cleaned_email = _email(email) if email else None
    elif email:
        cleaned_email = _email(email)
    elif patient is not None:
        cleaned_email = patient.email
    else:
        cleaned_email = None

    return _Resolved(
        patient=patient,
        name=cleaned_name,
        phone_number=phone,
        email=cleaned_email,
        conversation=conversation,
        appointment=appointment,
    )


def _reload(db: Session, request_id: str) -> ConsultationRequest:
    row = get_consultation_request(db, request_id)
    if row is None:
        raise ConsultationError("That consultation request was not found.", 404)
    return row


def _patient(db: Session, patient_id: str) -> Patient:
    patient = db.get(Patient, patient_id.strip())
    if patient is None:
        raise ConsultationError("Choose a patient who is already on file.", 404)
    return patient


def _conversation(db: Session, conversation_id: str) -> Conversation:
    conversation = db.get(Conversation, conversation_id.strip())
    if conversation is None:
        raise ConsultationError("That conversation was not found.", 404)
    return conversation


def _appointment(db: Session, appointment_id: str) -> Appointment:
    appointment = db.get(Appointment, appointment_id.strip())
    if appointment is None:
        raise ConsultationError("That appointment was not found.", 404)
    return appointment


def _service(value: object | None) -> str:
    text = _enum_text(value)
    if text not in {item.value for item in AppointmentType}:
        raise ConsultationError("Choose a consultation type.")
    return text


def _status(value: object) -> str:
    text = _enum_text(value)
    if text not in {item.value for item in ConsultationStatus}:
        raise ConsultationError("Choose a valid request status.")
    return text


def _source(value: object) -> str:
    text = _enum_text(value)
    if text not in {item.value for item in ConsultationSource}:
        raise ConsultationError("Choose where this request was recorded.")
    return text


def _message_concern(message: str | None) -> str:
    cleaned = " ".join((message or "").split())
    if not cleaned:
        cleaned = "Appointment request"
    return cleaned[:4000]


def _concern(value: str | None) -> str:
    cleaned = " ".join((value or "").split())
    if not cleaned:
        raise ConsultationError("Describe the concern or requested service.", 422)
    if len(cleaned) > 4000:
        raise ConsultationError("The concern is too long.", 422)
    return cleaned


def _timing(value: str | None) -> str:
    cleaned = " ".join((value or "").split())
    if len(cleaned) > 255:
        raise ConsultationError("Preferred timing is too long.", 422)
    return cleaned


def _notes(value: str | None) -> str:
    cleaned = (value or "").strip()
    if len(cleaned) > 4000:
        raise ConsultationError("Notes are too long.", 422)
    return cleaned


def _email(value: str | None) -> str | None:
    cleaned = (value or "").strip().lower()
    if not cleaned:
        return None
    if "@" not in cleaned or cleaned.startswith("@") or cleaned.endswith("@") or " " in cleaned:
        raise ConsultationError("Enter a valid email address.", 422)
    return cleaned


def _enum_text(value: object) -> str:
    raw = getattr(value, "value", value)
    return str(raw)
