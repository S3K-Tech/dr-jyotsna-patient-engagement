"""Appointment records for patients already on file.

Timestamps are stored in UTC, matching the rest of the clinic database.
Day filters such as "today" use the clinic timezone so a calendar day matches
the hospital's clock. Google Calendar is not called unless a CalendarGateway
is supplied by a later integration.
"""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session, joinedload

from app.models.appointment import Appointment
from app.models.base import utcnow
from app.models.enums import AppointmentStatus, AppointmentType
from app.models.patient import Patient
from app.services.appointments.calendar import CalendarGateway
from app.services.audit import write_audit

CLINIC_TZ = ZoneInfo("Asia/Kolkata")

TYPE_LABELS = {
    AppointmentType.ent_consultation.value: "ENT consultation",
    AppointmentType.rhinoplasty_consultation.value: "Rhinoplasty consultation",
    AppointmentType.follow_up.value: "Follow-up",
    AppointmentType.other.value: "Other",
}

UPCOMING_STATUSES = {
    AppointmentStatus.scheduled.value,
    AppointmentStatus.confirmed.value,
    AppointmentStatus.rescheduled.value,
}


class AppointmentError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def create_appointment(
    db: Session,
    *,
    patient_id: str,
    appointment_type: str,
    start_time: datetime,
    end_time: datetime,
    notes: str,
    status: str,
    actor_id: str | None,
    calendar: CalendarGateway | None = None,
) -> Appointment:
    patient = _patient(db, patient_id)
    kind = _appointment_type(appointment_type)
    visit_status = _status(status)
    start = _require_aware(start_time, "start time")
    end = _require_aware(end_time, "end time")
    _check_order(start, end)
    cleaned_notes = notes.strip()
    appointment = Appointment(
        patient_id=patient.id,
        appointment_type=kind,
        start_time=start,
        end_time=end,
        status=visit_status,
        notes=cleaned_notes,
        calendar_event_id=None,
    )
    db.add(appointment)
    db.flush()
    if calendar is not None:
        appointment.calendar_event_id = calendar.create_event(
            appointment_id=appointment.id,
            summary=_summary(kind, patient.name),
            start_time=start,
            end_time=end,
            description=cleaned_notes,
        )
    write_audit(
        db,
        action="appointment.created",
        entity_type="appointment",
        entity_id=appointment.id,
        actor_id=actor_id,
        details={"patient_id": patient.id, "status": visit_status, "appointment_type": kind},
    )
    from app.services.appointments.reminder_service import ensure_reminders

    ensure_reminders(db, appointment)
    db.commit()
    return _reload(db, appointment.id)


def list_appointments(
    db: Session,
    *,
    view: str | None = None,
    status: str | None = None,
    patient_id: str | None = None,
    on_date: date | None = None,
    limit: int = 200,
    offset: int = 0,
) -> tuple[list[Appointment], int]:
    query = db.query(Appointment)
    if patient_id:
        query = query.filter(Appointment.patient_id == patient_id)
    if status:
        query = query.filter(Appointment.status == _status(status))
    if on_date is not None:
        start, end = _day_bounds(on_date)
        query = query.filter(Appointment.start_time >= start, Appointment.start_time < end)
    elif view == "today":
        start, end = _day_bounds(utcnow().astimezone(CLINIC_TZ).date())
        query = query.filter(Appointment.start_time >= start, Appointment.start_time < end)
    if view == "upcoming":
        query = query.filter(
            Appointment.start_time >= utcnow(),
            Appointment.status.in_(tuple(UPCOMING_STATUSES)),
        )
    elif view == "completed":
        query = query.filter(Appointment.status == AppointmentStatus.completed.value)
    elif view == "cancelled":
        query = query.filter(Appointment.status == AppointmentStatus.cancelled.value)

    total = query.count()
    if view in {"completed", "cancelled"}:
        query = query.order_by(Appointment.start_time.desc(), Appointment.id.asc())
    else:
        query = query.order_by(Appointment.start_time.asc(), Appointment.id.asc())
    rows = query.options(joinedload(Appointment.patient)).offset(offset).limit(limit).all()
    return rows, int(total)


def get_appointment(db: Session, appointment_id: str) -> Appointment | None:
    return (
        db.query(Appointment)
        .options(joinedload(Appointment.patient))
        .filter(Appointment.id == appointment_id)
        .one_or_none()
    )


def update_appointment(
    db: Session,
    appointment: Appointment,
    changes: dict,
    actor_id: str | None,
    calendar: CalendarGateway | None = None,
) -> Appointment:
    if "patient_id" in changes and changes["patient_id"] is not None:
        appointment.patient_id = _patient(db, str(changes["patient_id"])).id
    if "appointment_type" in changes and changes["appointment_type"] is not None:
        appointment.appointment_type = _appointment_type(_enum_text(changes["appointment_type"]))
    if "status" in changes and changes["status"] is not None:
        appointment.status = _status(_enum_text(changes["status"]))
    if "notes" in changes and changes["notes"] is not None:
        appointment.notes = str(changes["notes"]).strip()

    previous_start = _as_utc(appointment.start_time)
    start = appointment.start_time
    end = appointment.end_time
    if "start_time" in changes and changes["start_time"] is not None:
        start = _require_aware(changes["start_time"], "start time")
    else:
        start = _as_utc(start)
    if "end_time" in changes and changes["end_time"] is not None:
        end = _require_aware(changes["end_time"], "end time")
    else:
        end = _as_utc(end)
    _check_order(start, end)
    appointment.start_time = start
    appointment.end_time = end
    appointment.updated_at = utcnow()
    start_changed = previous_start != start

    if calendar is not None and appointment.calendar_event_id:
        patient = _patient(db, appointment.patient_id)
        calendar.update_event(
            calendar_event_id=appointment.calendar_event_id,
            summary=_summary(appointment.appointment_type, patient.name),
            start_time=start,
            end_time=end,
            description=appointment.notes,
        )
    write_audit(
        db,
        action="appointment.updated",
        entity_type="appointment",
        entity_id=appointment.id,
        actor_id=actor_id,
        details={"status": appointment.status},
    )
    from app.services.appointments.reminder_service import ensure_reminders, mark_reminders_not_applicable

    if appointment.status in {"cancelled", "completed", "no_show"}:
        mark_reminders_not_applicable(db, appointment.id)
    else:
        ensure_reminders(db, appointment, start_changed=start_changed)
    db.commit()
    return _reload(db, appointment.id)


def cancel_appointment(
    db: Session,
    appointment: Appointment,
    actor_id: str | None,
    calendar: CalendarGateway | None = None,
) -> Appointment:
    if appointment.status == AppointmentStatus.cancelled.value:
        raise AppointmentError("This appointment is already cancelled.", 409)
    if calendar is not None and appointment.calendar_event_id:
        calendar.cancel_event(calendar_event_id=appointment.calendar_event_id)
    appointment.status = AppointmentStatus.cancelled.value
    appointment.updated_at = utcnow()
    write_audit(
        db,
        action="appointment.cancelled",
        entity_type="appointment",
        entity_id=appointment.id,
        actor_id=actor_id,
    )
    from app.services.appointments.reminder_service import mark_reminders_not_applicable

    mark_reminders_not_applicable(db, appointment.id)
    db.commit()
    return _reload(db, appointment.id)


def _reload(db: Session, appointment_id: str) -> Appointment:
    appointment = get_appointment(db, appointment_id)
    if appointment is None:
        raise AppointmentError("That appointment was not found.", 404)
    return appointment


def _patient(db: Session, patient_id: str) -> Patient:
    patient = db.get(Patient, patient_id.strip())
    if patient is None:
        raise AppointmentError("Choose a patient who is already on file.", 404)
    return patient


def _appointment_type(value: str) -> str:
    allowed = {item.value for item in AppointmentType}
    if value not in allowed:
        raise AppointmentError("Choose an appointment type.")
    return value


def _status(value: str) -> str:
    allowed = {item.value for item in AppointmentStatus}
    if value not in allowed:
        raise AppointmentError("Choose a valid appointment status.")
    return value


def _enum_text(value: object) -> str:
    raw = getattr(value, "value", value)
    return str(raw)


def _require_aware(value: datetime, label: str) -> datetime:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        raise AppointmentError(f"Enter a {label}.")
    return value.astimezone(UTC)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _check_order(start: datetime, end: datetime) -> None:
    if start >= end:
        raise AppointmentError("The end time must be after the start time.")


def _day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, tzinfo=CLINIC_TZ)
    return start, start + timedelta(days=1)


def _summary(appointment_type: str, patient_name: str) -> str:
    label = TYPE_LABELS.get(appointment_type, appointment_type)
    return f"{label} — {patient_name}"
