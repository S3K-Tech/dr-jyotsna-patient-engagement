"""Clinic availability for the existing appointments table.

Occupied time is half-open: [visit start − buffer before, visit end + buffer after).
A 09:00–10:00 visit with the default 60-minute buffers occupies 08:00–11:00.
Touching an endpoint is allowed, so the next occupied interval may start at 11:00.
Any positive overlap is rejected.

Cancelled appointments do not occupy time. Scheduled, confirmed, rescheduled,
completed, and no-show visits do. Manual unavailable blocks and clinic closures
occupy their own [start, end) with no extra buffer.

Writers take a transaction lock before the overlap read. On PostgreSQL that is
pg_advisory_xact_lock, so two overlapping bookings cannot both commit. On SQLite
the same critical section updates the single schedule_guard row, which reserves
the database until the transaction ends. The second request then sees the first
appointment and is rejected.
"""

from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.appointment import Appointment
from app.models.appointment_schedule import AppointmentTypeSetting, ScheduleBlock
from app.models.enums import AppointmentStatus, AppointmentType
from app.services.appointments.appointment_service import (
    BLOCKING_STATUSES,
    AppointmentError,
    _appointment_type,
    _as_utc,
)

DEFAULT_DURATION_MINUTES = {
    AppointmentType.ent_consultation.value: 30,
    AppointmentType.rhinoplasty_consultation.value: 30,
    AppointmentType.follow_up.value: 20,
    AppointmentType.other.value: 30,
}
DEFAULT_BUFFER_MINUTES = 60
MAX_BUFFER_MINUTES = 12 * 60
SCHEDULE_LOCK_KEY = 428911

BLOCK_UNAVAILABLE = "unavailable"
BLOCK_CLOSURE = "closure"


def type_timing(db: Session, appointment_type: str) -> tuple[int, int, int]:
    row = db.get(AppointmentTypeSetting, appointment_type)
    if row is None:
        return DEFAULT_DURATION_MINUTES.get(appointment_type, 30), DEFAULT_BUFFER_MINUTES, DEFAULT_BUFFER_MINUTES
    return row.duration_minutes, row.buffer_before_minutes, row.buffer_after_minutes


def occupied_interval(
    start: datetime,
    end: datetime,
    buffer_before: int,
    buffer_after: int,
) -> tuple[datetime, datetime]:
    start_utc = _as_utc(start)
    end_utc = _as_utc(end)
    return (
        start_utc - timedelta(minutes=buffer_before),
        end_utc + timedelta(minutes=buffer_after),
    )


def intervals_overlap(
    left_start: datetime,
    left_end: datetime,
    right_start: datetime,
    right_end: datetime,
) -> bool:
    """True when the half-open intervals share any instant. Equal endpoints do not overlap."""
    return left_start < right_end and right_start < left_end


def lock_schedule(db: Session) -> None:
    """Serialize booking checks for the rest of this transaction.

    Call this before any other statement in the booking transaction. The guard
    row is inserted on a separate autocommit connection so the booking
    transaction's first statement can be the locking update and therefore sees
    rows committed by the writer it waited for.
    """
    bind = db.get_bind()
    with bind.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(
            text("INSERT INTO schedule_guard (id, token) VALUES (1, 0) ON CONFLICT (id) DO NOTHING")
        )
    if bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": SCHEDULE_LOCK_KEY})
    db.execute(text("UPDATE schedule_guard SET token = token + 1 WHERE id = 1"))


def assert_slot_available(
    db: Session,
    *,
    start: datetime,
    end: datetime,
    appointment_type: str,
    status: str,
    ignore_appointment_id: str | None = None,
    already_locked: bool = False,
) -> None:
    """Reject a blocking visit whose occupied interval hits another visit, block, or closure."""
    if status == AppointmentStatus.cancelled.value:
        return
    if status not in BLOCKING_STATUSES:
        return
    if not already_locked:
        lock_schedule(db)
    _duration, buffer_before, buffer_after = type_timing(db, appointment_type)
    occ_start, occ_end = occupied_interval(start, end, buffer_before, buffer_after)
    window = timedelta(minutes=MAX_BUFFER_MINUTES)
    candidates = db.query(Appointment).filter(
        Appointment.status.in_(tuple(BLOCKING_STATUSES)),
        Appointment.start_time < occ_end + window,
        Appointment.end_time > occ_start - window,
    )
    if ignore_appointment_id:
        candidates = candidates.filter(Appointment.id != ignore_appointment_id)
    for other in candidates.all():
        _duration, other_before, other_after = type_timing(db, other.appointment_type)
        other_start, other_end = occupied_interval(other.start_time, other.end_time, other_before, other_after)
        if intervals_overlap(occ_start, occ_end, other_start, other_end):
            raise AppointmentError(
                "That time overlaps another appointment, including the rest buffer.",
                409,
            )

    blocks = (
        db.query(ScheduleBlock)
        .filter(ScheduleBlock.start_time < occ_end, ScheduleBlock.end_time > occ_start)
        .all()
    )
    for block in blocks:
        block_start = _as_utc(block.start_time)
        block_end = _as_utc(block.end_time)
        if not intervals_overlap(occ_start, occ_end, block_start, block_end):
            continue
        if block.kind == BLOCK_CLOSURE:
            raise AppointmentError("The clinic is closed during that time.", 409)
        raise AppointmentError("That time is marked unavailable.", 409)


def list_type_settings(db: Session) -> list[dict]:
    rows = []
    for appointment_type in DEFAULT_DURATION_MINUTES:
        duration, before, after = type_timing(db, appointment_type)
        rows.append(
            {
                "appointment_type": appointment_type,
                "duration_minutes": duration,
                "buffer_before_minutes": before,
                "buffer_after_minutes": after,
            }
        )
    return rows


def save_type_setting(
    db: Session,
    appointment_type: str,
    *,
    duration_minutes: int,
    buffer_before_minutes: int,
    buffer_after_minutes: int,
) -> AppointmentTypeSetting:
    kind = _appointment_type(appointment_type)
    if not 5 <= duration_minutes <= 480:
        raise AppointmentError("Duration must be between 5 and 480 minutes.")
    if not 0 <= buffer_before_minutes <= MAX_BUFFER_MINUTES or not 0 <= buffer_after_minutes <= MAX_BUFFER_MINUTES:
        raise AppointmentError("Rest buffers must be between 0 and 720 minutes.")
    row = db.get(AppointmentTypeSetting, kind)
    if row is None:
        row = AppointmentTypeSetting(appointment_type=kind)
        db.add(row)
    row.duration_minutes = duration_minutes
    row.buffer_before_minutes = buffer_before_minutes
    row.buffer_after_minutes = buffer_after_minutes
    db.commit()
    db.refresh(row)
    return row


def create_schedule_block(
    db: Session,
    *,
    kind: str,
    start_time: datetime,
    end_time: datetime,
    reason: str,
    actor_id: str | None,
) -> ScheduleBlock:
    from app.services.appointments.appointment_service import _check_order, _require_aware
    from app.services.audit import write_audit

    if kind not in {BLOCK_UNAVAILABLE, BLOCK_CLOSURE}:
        raise AppointmentError("Choose unavailable time or a clinic closure.")
    start = _require_aware(start_time, "start time")
    end = _require_aware(end_time, "end time")
    _check_order(start, end)
    cleaned = " ".join((reason or "").split())
    if len(cleaned) > 4000:
        raise AppointmentError("The reason is too long.")
    lock_schedule(db)
    _reject_block_over_visits(db, start, end)
    row = ScheduleBlock(kind=kind, start_time=start, end_time=end, reason=cleaned)
    db.add(row)
    db.flush()
    write_audit(
        db,
        action="schedule_block.created",
        entity_type="schedule_block",
        entity_id=row.id,
        actor_id=actor_id,
        details={"kind": kind},
    )
    db.commit()
    db.refresh(row)
    return row


def _reject_block_over_visits(db: Session, start: datetime, end: datetime) -> None:
    window = timedelta(minutes=MAX_BUFFER_MINUTES)
    candidates = db.query(Appointment).filter(
        Appointment.status.in_(tuple(BLOCKING_STATUSES)),
        Appointment.start_time < end + window,
        Appointment.end_time > start - window,
    )
    for other in candidates.all():
        _duration, before, after = type_timing(db, other.appointment_type)
        other_start, other_end = occupied_interval(other.start_time, other.end_time, before, after)
        if intervals_overlap(start, end, other_start, other_end):
            raise AppointmentError("That period overlaps an existing appointment, including its rest buffer.", 409)


def list_schedule_blocks(
    db: Session,
    *,
    range_start: datetime | None = None,
    range_end: datetime | None = None,
) -> list[ScheduleBlock]:
    query = db.query(ScheduleBlock)
    if range_start is not None and range_end is not None:
        from app.services.appointments.appointment_service import _require_aware

        start = _require_aware(range_start, "range start")
        end = _require_aware(range_end, "range end")
        query = query.filter(ScheduleBlock.start_time < end, ScheduleBlock.end_time > start)
    return query.order_by(ScheduleBlock.start_time.asc(), ScheduleBlock.id.asc()).all()


def delete_schedule_block(db: Session, block_id: str, actor_id: str | None) -> None:
    from app.services.audit import write_audit

    row = db.get(ScheduleBlock, block_id)
    if row is None:
        raise AppointmentError("That unavailable time was not found.", 404)
    write_audit(
        db,
        action="schedule_block.deleted",
        entity_type="schedule_block",
        entity_id=row.id,
        actor_id=actor_id,
        details={"kind": row.kind},
    )
    db.delete(row)
    db.commit()
