from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import ensure_permissions, get_current_user, require_any, require_permission
from app.core.database import get_db
from app.core.permissions import appointment_update_permissions
from app.models.admin_user import AdminUser
from app.models.appointment import Appointment
from app.models.enums import ClinicLocation
from app.schemas.dto import (
    AppointmentCreate,
    AppointmentFeedbackNotice,
    AppointmentList,
    AppointmentNotificationRead,
    AppointmentRead,
    AppointmentReminderRead,
    AppointmentTypeSettingRead,
    AppointmentTypeSettingUpdate,
    AppointmentUpdate,
    ScheduleBlockCreate,
    ScheduleBlockList,
    ScheduleBlockRead,
)
from app.services.appointments.appointment_service import (
    AppointmentError,
    cancel_appointment,
    create_appointment,
    get_appointment,
    list_appointments,
    update_appointment,
)
from app.services.appointments.availability import (
    create_schedule_block,
    delete_schedule_block,
    list_schedule_blocks,
    list_type_settings,
    save_type_setting,
)
from app.services.appointments.feedback_service import feedback_for_appointment, feedback_notice
from app.services.appointments.lifecycle_service import (
    display_status as lifecycle_display_status,
    list_notifications,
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


def _notification_read(row) -> AppointmentNotificationRead:
    message = row.message
    error = row.error_message
    if not error and message is not None and message.error_message:
        error = message.error_message
    return AppointmentNotificationRead(
        id=row.id,
        event=row.event,
        status=lifecycle_display_status(row),
        sent_at=_utc(row.sent_at) if row.sent_at is not None else None,
        error_message=error,
        whatsapp_message_id=message.whatsapp_message_id if message is not None else None,
        previous_start=_utc(row.previous_start) if row.previous_start is not None else None,
        new_start=_utc(row.new_start) if row.new_start is not None else None,
    )


def _feedback_read(db: Session, appointment_id: str) -> AppointmentFeedbackNotice | None:
    row = feedback_for_appointment(db, appointment_id)
    if row is None:
        return None
    notice = feedback_notice(row)
    sent_at = notice["sent_at"]
    return AppointmentFeedbackNotice(
        status=notice["status"],
        sent_at=_utc(sent_at) if sent_at is not None else None,
        error_message=notice["error_message"],
        whatsapp_message_id=notice["whatsapp_message_id"],
    )


def _read(db: Session, row: Appointment, *, sync_reminders: bool = False) -> AppointmentRead:
    patient = row.patient
    if sync_reminders:
        ensure_reminders(db, row)
        db.commit()
    reminders = list_reminders(db, row.id)
    notifications = list_notifications(db, row.id)
    return AppointmentRead(
        id=row.id,
        patient_id=row.patient_id,
        patient_name=patient.name if patient is not None else "Unknown patient",
        patient_phone=patient.phone_number if patient is not None else "",
        appointment_type=row.appointment_type,
        custom_type_name=row.custom_type_name or "",
        start_time=_utc(row.start_time),
        end_time=_utc(row.end_time),
        status=row.status,
        notes=row.notes or "",
        clinic_location=row.clinic_location or ClinicLocation.new_clinic.value,
        calendar_event_id=row.calendar_event_id,
        created_at=_utc(row.created_at),
        updated_at=_utc(row.updated_at),
        reminders=[_reminder_read(item) for item in reminders],
        notifications=[_notification_read(item) for item in notifications],
        feedback=_feedback_read(db, row.id),
    )


def _load(db: Session, appointment_id: str) -> Appointment:
    appointment = get_appointment(db, appointment_id)
    if appointment is None:
        raise HTTPException(status_code=404, detail="That appointment was not found.")
    return appointment


@router.get("/settings", response_model=list[AppointmentTypeSettingRead])
def get_settings(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_any("appointments.view", "settings.access")),
) -> list[AppointmentTypeSettingRead]:
    return [AppointmentTypeSettingRead(**row) for row in list_type_settings(db)]


@router.put("/settings/{appointment_type}", response_model=AppointmentTypeSettingRead)
def put_setting(
    appointment_type: str,
    body: AppointmentTypeSettingUpdate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("settings.access")),
) -> AppointmentTypeSettingRead:
    try:
        row = save_type_setting(
            db,
            appointment_type,
            duration_minutes=body.duration_minutes,
            buffer_before_minutes=body.buffer_before_minutes,
            buffer_after_minutes=body.buffer_after_minutes,
        )
    except AppointmentError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return AppointmentTypeSettingRead(
        appointment_type=row.appointment_type,
        duration_minutes=row.duration_minutes,
        buffer_before_minutes=row.buffer_before_minutes,
        buffer_after_minutes=row.buffer_after_minutes,
    )


@router.get("/blocks", response_model=ScheduleBlockList)
def get_blocks(
    range_start: datetime | None = None,
    range_end: datetime | None = None,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_any("appointments.view", "settings.access")),
) -> ScheduleBlockList:
    try:
        rows = list_schedule_blocks(db, range_start=range_start, range_end=range_end)
    except AppointmentError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return ScheduleBlockList(
        items=[
            ScheduleBlockRead(
                id=row.id,
                kind=row.kind,
                start_time=_utc(row.start_time),
                end_time=_utc(row.end_time),
                reason=row.reason or "",
            )
            for row in rows
        ]
    )


@router.post("/blocks", response_model=ScheduleBlockRead, status_code=201)
def post_block(
    body: ScheduleBlockCreate,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("settings.access")),
) -> ScheduleBlockRead:
    try:
        row = create_schedule_block(
            db,
            kind=body.kind,
            start_time=body.start_time,
            end_time=body.end_time,
            reason=body.reason,
            actor_id=user.id,
        )
    except AppointmentError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return ScheduleBlockRead(
        id=row.id,
        kind=row.kind,
        start_time=_utc(row.start_time),
        end_time=_utc(row.end_time),
        reason=row.reason or "",
    )


@router.delete("/blocks/{block_id}", status_code=204)
def remove_block(
    block_id: str,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("settings.access")),
) -> None:
    try:
        delete_schedule_block(db, block_id, user.id)
    except AppointmentError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("", response_model=AppointmentList)
def get_appointments(
    view: str | None = Query(default=None, pattern="^(all|today|upcoming|completed|cancelled)$"),
    status: str | None = Query(
        default=None,
        pattern="^(scheduled|confirmed|rescheduled|cancelled|completed|no_show)$",
    ),
    patient_id: str | None = None,
    on_date: date | None = None,
    range_start: datetime | None = None,
    range_end: datetime | None = None,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("appointments.view")),
) -> AppointmentList:
    try:
        rows, total = list_appointments(
            db,
            view=None if view in {None, "all"} else view,
            status=status,
            patient_id=patient_id,
            on_date=on_date,
            range_start=range_start,
            range_end=range_end,
            limit=limit,
            offset=offset,
        )
    except AppointmentError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return AppointmentList(items=[_read(db, row) for row in rows], total=total)


@router.post("", response_model=AppointmentRead, status_code=201)
def post_appointment(
    body: AppointmentCreate,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("appointments.create")),
) -> AppointmentRead:
    extra = []
    if body.status.value == "confirmed":
        extra.append("appointments.confirm")
    elif body.status.value == "cancelled":
        extra.append("appointments.cancel")
    ensure_permissions(user, extra)
    try:
        appointment = create_appointment(
            db,
            patient_id=body.patient_id,
            appointment_type=body.appointment_type.value,
            custom_type_name=body.custom_type_name,
            start_time=body.start_time,
            end_time=body.end_time,
            notes=body.notes,
            clinic_location=body.clinic_location.value,
            status=body.status.value,
            actor_id=user.id,
            consultation_request_id=body.consultation_request_id,
        )
    except AppointmentError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _read(db, appointment, sync_reminders=True)


@router.get("/{appointment_id}", response_model=AppointmentRead)
def get_one(
    appointment_id: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("appointments.view")),
) -> AppointmentRead:
    return _read(db, _load(db, appointment_id), sync_reminders=True)


@router.patch("/{appointment_id}", response_model=AppointmentRead)
def patch_appointment(
    appointment_id: str,
    body: AppointmentUpdate,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(get_current_user),
) -> AppointmentRead:
    ensure_permissions(user, appointment_update_permissions(body.model_dump(exclude_unset=True)))
    appointment = _load(db, appointment_id)
    try:
        updated = update_appointment(db, appointment, body.model_dump(exclude_unset=True), user.id)
    except AppointmentError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _read(db, updated, sync_reminders=True)


@router.post("/{appointment_id}/cancel", response_model=AppointmentRead)
def post_cancel(
    appointment_id: str,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("appointments.cancel")),
) -> AppointmentRead:
    appointment = _load(db, appointment_id)
    try:
        cancelled = cancel_appointment(db, appointment, user.id)
    except AppointmentError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _read(db, cancelled, sync_reminders=True)


@router.post("/{appointment_id}/reminders/{window}/send", response_model=AppointmentRead)
def post_send_reminder(
    appointment_id: str,
    window: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("appointments.edit")),
) -> AppointmentRead:
    appointment = _load(db, appointment_id)
    try:
        send_reminder_now(db, appointment, window)
    except ReminderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _read(db, _load(db, appointment_id), sync_reminders=True)
