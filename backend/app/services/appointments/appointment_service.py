"""Appointment records for patients already on file.

Timestamps are stored in UTC, matching the rest of the clinic database.
Day filters such as "today" use the clinic timezone so a calendar day matches
the hospital's clock. Google Calendar is not called unless a CalendarGateway
is supplied by a later integration.
"""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session, joinedload

from app.models.appointment import Appointment
from app.models.appointment_notification import AppointmentNotification
from app.models.base import utcnow
from app.models.enums import AppointmentStatus, AppointmentType, ClinicLocation, ConsultationStatus
from app.models.patient import Patient
from app.services.appointments.calendar import CalendarGateway
from app.services.appointments.type_catalog import clean_custom_type_name, display_label
from app.services.audit import write_audit

CLINIC_TZ = ZoneInfo("Asia/Kolkata")

UPCOMING_STATUSES = {
    AppointmentStatus.scheduled.value,
    AppointmentStatus.confirmed.value,
    AppointmentStatus.rescheduled.value,
}
# Cancelled visits release the slot. A completed visit or a no-show still occupies it.
BLOCKING_STATUSES = UPCOMING_STATUSES | {
    AppointmentStatus.completed.value,
    AppointmentStatus.no_show.value,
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
    consultation_request_id: str | None = None,
    custom_type_name: str = "",
    clinic_location: str = ClinicLocation.new_clinic.value,
) -> Appointment:
    from app.services.appointments.availability import assert_slot_available, lock_schedule
    from app.services.appointments.clinic_hours import CLINIC_HOURS_MESSAGE, is_valid_clinic_visit

    lock_schedule(db)
    patient = _patient(db, patient_id)
    kind = _appointment_type(appointment_type)
    custom_name = _custom_name(kind, custom_type_name, required=True)
    visit_status = _status(status)
    start = _require_aware(start_time, "start time")
    end = _require_aware(end_time, "end time")
    _check_order(start, end)
    if not is_valid_clinic_visit(start, end):
        raise AppointmentError(CLINIC_HOURS_MESSAGE, 400)
    site = _clinic_location(clinic_location)
    request = _request_ready_to_link(db, consultation_request_id, patient.id)
    assert_slot_available(
        db,
        start=start,
        end=end,
        appointment_type=kind,
        status=visit_status,
        already_locked=True,
    )
    cleaned_notes = notes.strip()
    appointment = Appointment(
        patient_id=patient.id,
        appointment_type=kind,
        custom_type_name=custom_name,
        start_time=start,
        end_time=end,
        status=visit_status,
        notes=cleaned_notes,
        clinic_location=site,
        calendar_event_id=None,
    )
    db.add(appointment)
    db.flush()
    if calendar is not None:
        appointment.calendar_event_id = calendar.create_event(
            appointment_id=appointment.id,
            summary=_summary(kind, patient.name, custom_name),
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
    if request is not None:
        _link_request(db, request, appointment, actor_id)
    _queue_booked(db, appointment)
    _sync_feedback(db, appointment, previous_status=None)
    _commit_and_notify(db, appointment.id)
    return _reload(db, appointment.id)


def _former_slot_ids(db: Session, start: datetime, end: datetime):
    """Visits whose previous time still falls in this window after a reschedule.

    The live row keeps the new time. The old time stays available so the calendar
    can show it as cancelled history without deleting or copying the appointment.
    """
    return (
        db.query(AppointmentNotification.appointment_id)
        .filter(
            AppointmentNotification.event == "rescheduled",
            AppointmentNotification.previous_start.is_not(None),
            AppointmentNotification.previous_start >= start,
            AppointmentNotification.previous_start < end,
        )
    )


def list_appointments(
    db: Session,
    *,
    view: str | None = None,
    status: str | None = None,
    patient_id: str | None = None,
    on_date: date | None = None,
    range_start: datetime | None = None,
    range_end: datetime | None = None,
    limit: int = 200,
    offset: int = 0,
) -> tuple[list[Appointment], int]:
    query = db.query(Appointment)
    if patient_id:
        query = query.filter(Appointment.patient_id == patient_id)
    if status:
        query = query.filter(Appointment.status == _status(status))
    if range_start is not None and range_end is not None:
        start = _require_aware(range_start, "range start")
        end = _require_aware(range_end, "range end")
        query = query.filter(
            or_(
                and_(Appointment.start_time < end, Appointment.end_time > start),
                Appointment.id.in_(_former_slot_ids(db, start, end)),
            )
        )
    elif on_date is not None:
        start, end = _day_bounds(on_date)
        query = query.filter(
            or_(
                and_(Appointment.start_time >= start, Appointment.start_time < end),
                Appointment.id.in_(_former_slot_ids(db, start, end)),
            )
        )
    elif view == "today":
        start, end = _day_bounds(utcnow().astimezone(CLINIC_TZ).date())
        query = query.filter(
            or_(
                and_(Appointment.start_time >= start, Appointment.start_time < end),
                Appointment.id.in_(_former_slot_ids(db, start, end)),
            )
        )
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
    from app.services.appointments.availability import assert_slot_available, lock_schedule

    lock_schedule(db)
    proposed_patient = appointment.patient_id
    if "patient_id" in changes and changes["patient_id"] is not None:
        proposed_patient = _patient(db, str(changes["patient_id"])).id
    proposed_type = appointment.appointment_type
    if "appointment_type" in changes and changes["appointment_type"] is not None:
        proposed_type = _appointment_type(_enum_text(changes["appointment_type"]))
    name_supplied = "custom_type_name" in changes and changes["custom_type_name"] is not None
    proposed_custom = changes["custom_type_name"] if name_supplied else appointment.custom_type_name
    custom_name = _custom_name(
        proposed_type,
        proposed_custom,
        required=name_supplied or proposed_type != appointment.appointment_type,
    )
    proposed_status = appointment.status
    if "status" in changes and changes["status"] is not None:
        proposed_status = _status(_enum_text(changes["status"]))
    proposed_notes = appointment.notes
    if "notes" in changes and changes["notes"] is not None:
        proposed_notes = str(changes["notes"]).strip()
    proposed_location = appointment.clinic_location or ClinicLocation.new_clinic.value
    if "clinic_location" in changes and changes["clinic_location"] is not None:
        proposed_location = _clinic_location(_enum_text(changes["clinic_location"]))

    previous_status = appointment.status
    previous_start = _as_utc(appointment.start_time)
    previous_end = _as_utc(appointment.end_time)
    start = previous_start
    end = previous_end
    if "start_time" in changes and changes["start_time"] is not None:
        start = _require_aware(changes["start_time"], "start time")
    if "end_time" in changes and changes["end_time"] is not None:
        end = _require_aware(changes["end_time"], "end time")
    _check_order(start, end)
    times_changed = previous_start != start or previous_end != end
    if times_changed:
        from app.services.appointments.clinic_hours import CLINIC_HOURS_MESSAGE, is_valid_clinic_visit

        if not is_valid_clinic_visit(start, end):
            raise AppointmentError(CLINIC_HOURS_MESSAGE, 400)
    start_moved = previous_start != start
    explicit_status = "status" in changes and changes["status"] is not None
    # Moving the visit is a reschedule. A longer or shorter end time, notes, or
    # type change keeps the current status. A closed visit is not reopened.
    if (
        start_moved
        and appointment.status in UPCOMING_STATUSES | {AppointmentStatus.no_show.value}
        and (not explicit_status or proposed_status in UPCOMING_STATUSES)
    ):
        proposed_status = AppointmentStatus.rescheduled.value
    type_changed = proposed_type != appointment.appointment_type
    confirming = (
        proposed_status == AppointmentStatus.confirmed.value
        and appointment.status != AppointmentStatus.confirmed.value
    )
    if confirming and appointment.status not in {
        AppointmentStatus.scheduled.value,
        AppointmentStatus.rescheduled.value,
    }:
        raise AppointmentError("This appointment cannot be confirmed.", 409)
    marking_rescheduled = (
        proposed_status == AppointmentStatus.rescheduled.value
        and appointment.status != AppointmentStatus.rescheduled.value
    )
    if times_changed or type_changed or confirming or marking_rescheduled:
        assert_slot_available(
            db,
            start=start,
            end=end,
            appointment_type=proposed_type,
            status=proposed_status,
            ignore_appointment_id=appointment.id,
            already_locked=True,
        )

    appointment.patient_id = proposed_patient
    appointment.appointment_type = proposed_type
    appointment.custom_type_name = custom_name
    appointment.status = proposed_status
    appointment.notes = proposed_notes
    appointment.clinic_location = proposed_location
    appointment.start_time = start
    appointment.end_time = end
    appointment.updated_at = utcnow()
    start_changed = previous_start != start

    if calendar is not None and appointment.calendar_event_id:
        patient = _patient(db, appointment.patient_id)
        calendar.update_event(
            calendar_event_id=appointment.calendar_event_id,
            summary=_summary(appointment.appointment_type, patient.name, appointment.custom_type_name),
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
    _queue_update(
        db,
        appointment,
        previous_status=previous_status,
        previous_start=previous_start,
        start_moved=start_moved,
    )
    _sync_feedback(db, appointment, previous_status=previous_status)
    _commit_and_notify(db, appointment.id)
    return _reload(db, appointment.id)


def cancel_appointment(
    db: Session,
    appointment: Appointment,
    actor_id: str | None,
    calendar: CalendarGateway | None = None,
) -> Appointment:
    if appointment.status == AppointmentStatus.cancelled.value:
        raise AppointmentError("This appointment is already cancelled.", 409)
    previous_status = appointment.status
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
    _queue_cancelled(db, appointment)
    _sync_feedback(db, appointment, previous_status=previous_status)
    _commit_and_notify(db, appointment.id)
    return _reload(db, appointment.id)


def _commit_and_notify(db: Session, appointment_id: str) -> None:
    """Commit the visit first. WhatsApp runs only after that commit succeeds."""
    db.commit()
    from app.services.appointments.lifecycle_service import deliver_scheduled_notifications
    from app.services.appointments.reminder_service import send_due_one_hour_reminders
    from app.services.appointments.feedback_service import send_due_feedback_for_appointment

    deliver_scheduled_notifications(db, appointment_id)
    send_due_one_hour_reminders(db, appointment_id)
    send_due_feedback_for_appointment(db, appointment_id)


def _sync_feedback(db: Session, appointment: Appointment, *, previous_status: str | None) -> None:
    """Reserve one feedback request when the visit is completed. No send in this transaction."""
    del previous_status
    from app.services.appointments.feedback_service import ensure_visit_feedback

    ensure_visit_feedback(db, appointment)


def _queue_booked(db: Session, appointment: Appointment) -> None:
    if appointment.status not in UPCOMING_STATUSES:
        return
    from app.services.appointments.lifecycle_service import queue_notification

    queue_notification(db, appointment, "booked", new_start=_as_utc(appointment.start_time))


def _queue_cancelled(db: Session, appointment: Appointment) -> None:
    from app.services.appointments.lifecycle_service import queue_notification

    queue_notification(db, appointment, "cancelled", new_start=_as_utc(appointment.start_time))


def _queue_update(
    db: Session,
    appointment: Appointment,
    *,
    previous_status: str,
    previous_start: datetime,
    start_moved: bool,
) -> None:
    """One notice for this save. A cancellation wins over a move made in the same save."""
    from app.services.appointments.lifecycle_service import queue_notification

    if appointment.status == AppointmentStatus.cancelled.value and previous_status != AppointmentStatus.cancelled.value:
        queue_notification(db, appointment, "cancelled", new_start=_as_utc(appointment.start_time))
        return
    if appointment.status not in UPCOMING_STATUSES:
        return
    if start_moved:
        queue_notification(
            db,
            appointment,
            "rescheduled",
            previous_start=previous_start,
            new_start=_as_utc(appointment.start_time),
        )
        return
    if appointment.status == AppointmentStatus.confirmed.value and previous_status != AppointmentStatus.confirmed.value:
        queue_notification(db, appointment, "confirmed", new_start=_as_utc(appointment.start_time))


def _request_ready_to_link(db: Session, request_id: str | None, patient_id: str):
    if not request_id or not request_id.strip():
        return None
    from app.models.consultation_request import ConsultationRequest

    row = db.get(ConsultationRequest, request_id.strip())
    if row is None:
        raise AppointmentError("That consultation request was not found.", 404)
    if row.appointment_id:
        raise AppointmentError("That consultation request is already linked to an appointment.", 409)
    if row.status in {ConsultationStatus.declined.value, ConsultationStatus.withdrawn.value}:
        raise AppointmentError("That consultation request is closed and cannot be booked.", 409)
    if row.patient_id and row.patient_id != patient_id:
        raise AppointmentError("That consultation request belongs to a different patient.", 409)
    return row


def _link_request(db: Session, request, appointment: Appointment, actor_id: str | None) -> None:
    from app.models.enums import ConsultationStatus

    if request.patient_id is None:
        request.patient_id = appointment.patient_id
    request.appointment_id = appointment.id
    request.status = ConsultationStatus.scheduled.value
    request.updated_at = utcnow()
    write_audit(
        db,
        action="consultation_request.updated",
        entity_type="consultation_request",
        entity_id=request.id,
        actor_id=actor_id,
        details={
            "status": request.status,
            "patient_id": request.patient_id,
            "appointment_id": appointment.id,
        },
    )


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


def _custom_name(appointment_type: str, value: str | None, *, required: bool) -> str:
    try:
        return clean_custom_type_name(appointment_type, value, required=required)
    except ValueError as exc:
        raise AppointmentError(str(exc)) from exc


def _status(value: str) -> str:
    allowed = {item.value for item in AppointmentStatus}
    if value not in allowed:
        raise AppointmentError("Choose a valid appointment status.")
    return value


def _clinic_location(value: str) -> str:
    allowed = {item.value for item in ClinicLocation}
    if value not in allowed:
        raise AppointmentError("Choose Old Clinic or New Clinic.")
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


def _summary(appointment_type: str, patient_name: str, custom_type_name: str = "") -> str:
    label = display_label(appointment_type, custom_type_name)
    return f"{label} — {patient_name}"
