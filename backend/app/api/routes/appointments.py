from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.admin_user import AdminUser
from app.models.appointment import Appointment
from app.schemas.dto import (
    AppointmentCreate,
    AppointmentList,
    AppointmentRead,
    AppointmentReminderRead,
    AppointmentUpdate,
)
from app.services.appointments.appointment_service import (
    AppointmentError,
    cancel_appointment,
    create_appointment,
    get_appointment,
    list_appointments,
    update_appointment,
)
from app.services.appointments.reminder_service import (
    ReminderError,
    display_status,
    ensure_reminders,
    list_reminders,
    send_reminder_now,
)

router = APIRouter()


def _utc(value: datetime) -> datetime:
    """SQLite returns naive clocks. Those values were stored as UTC."""
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        return value.replace(tzinfo=UTC)
    return value


def _reminder_read(row) -> AppointmentReminderRead:
    message = row.message
    return AppointmentReminderRead(
        window=row.window,
        status=display_status(row),
        scheduled_for=_utc(row.scheduled_for) if row.scheduled_for is not None else None,
        sent_at=_utc(row.sent_at) if row.sent_at is not None else None,
        error_message=row.error_message,
        whatsapp_message_id=message.whatsapp_message_id if message is not None else None,
    )


def _read(db: Session, row: Appointment, *, sync_reminders: bool = False) -> AppointmentRead:
    patient = row.patient
    if sync_reminders:
        ensure_reminders(db, row)
        db.commit()
    reminders = list_reminders(db, row.id)
    return AppointmentRead(
        id=row.id,
        patient_id=row.patient_id,
        patient_name=patient.name if patient is not None else "Unknown patient",
        patient_phone=patient.phone_number if patient is not None else "",
        appointment_type=row.appointment_type,
        start_time=_utc(row.start_time),
        end_time=_utc(row.end_time),
        status=row.status,
        notes=row.notes or "",
        calendar_event_id=row.calendar_event_id,
        created_at=_utc(row.created_at),
        updated_at=_utc(row.updated_at),
        reminders=[_reminder_read(item) for item in reminders],
    )


def _load(db: Session, appointment_id: str) -> Appointment:
    appointment = get_appointment(db, appointment_id)
    if appointment is None:
        raise HTTPException(status_code=404, detail="That appointment was not found.")
    return appointment


@router.get("", response_model=AppointmentList)
def get_appointments(
    view: str | None = Query(default=None, pattern="^(all|today|upcoming|completed|cancelled)$"),
    status: str | None = Query(
        default=None,
        pattern="^(scheduled|confirmed|rescheduled|cancelled|completed|no_show)$",
    ),
    patient_id: str | None = None,
    on_date: date | None = None,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_user),
) -> AppointmentList:
    rows, total = list_appointments(
        db,
        view=None if view in {None, "all"} else view,
        status=status,
        patient_id=patient_id,
        on_date=on_date,
        limit=limit,
        offset=offset,
    )
    return AppointmentList(items=[_read(db, row) for row in rows], total=total)


@router.post("", response_model=AppointmentRead, status_code=201)
def post_appointment(
    body: AppointmentCreate,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(get_current_user),
) -> AppointmentRead:
    try:
        appointment = create_appointment(
            db,
            patient_id=body.patient_id,
            appointment_type=body.appointment_type.value,
            start_time=body.start_time,
            end_time=body.end_time,
            notes=body.notes,
            status=body.status.value,
            actor_id=user.id,
        )
    except AppointmentError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _read(db, appointment, sync_reminders=True)


@router.get("/{appointment_id}", response_model=AppointmentRead)
def get_one(
    appointment_id: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_user),
) -> AppointmentRead:
    return _read(db, _load(db, appointment_id), sync_reminders=True)


@router.patch("/{appointment_id}", response_model=AppointmentRead)
def patch_appointment(
    appointment_id: str,
    body: AppointmentUpdate,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(get_current_user),
) -> AppointmentRead:
    appointment = _load(db, appointment_id)
    try:
        updated = update_appointment(db, appointment, body.model_dump(exclude_unset=True), user.id)
    except AppointmentError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _read(db, updated, sync_reminders=True)


@router.post("/{appointment_id}/cancel", response_model=AppointmentRead)
def post_cancel(
    appointment_id: str,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(get_current_user),
) -> AppointmentRead:
    appointment = _load(db, appointment_id)
    try:
        cancelled = cancel_appointment(db, appointment, user.id)
    except AppointmentError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _read(db, cancelled, sync_reminders=True)


@router.post("/{appointment_id}/reminders/{window}/send", response_model=AppointmentRead)
def post_send_reminder(
    appointment_id: str,
    window: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_user),
) -> AppointmentRead:
    appointment = _load(db, appointment_id)
    try:
        send_reminder_now(db, appointment, window)
    except ReminderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _read(db, _load(db, appointment_id), sync_reminders=True)
