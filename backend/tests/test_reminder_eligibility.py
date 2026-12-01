"""Appointment reminders are suppressed for inactive or opted-out patients, including manual sends."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.models.appointment_reminder import AppointmentReminder
from app.models.audit import AuditLog
from app.models.enums import ReminderStatus
from app.models.message import Message
from app.models.patient import Patient
from app.services.appointments.reminder_service import process_due_reminders, send_reminder
from tests.test_appointment_reminders import (  # noqa: F401
    IST,
    _book,
    _inside_24h_start,
    _patient,
    _seed_template,
    _status_map,
    reminder_meta,
)


def _appointment(client, headers, patient_id, hours: float = 48) -> str:
    start = _inside_24h_start() if hours < 24 else datetime.now(IST) + timedelta(hours=hours)
    created = _book(client, headers, patient_id, start)
    assert created.status_code == 201, created.text
    return created.json()["id"]


def _make_due(appointment_id: str, window: str = "24h") -> str:
    with SessionLocal() as db:
        row = (
            db.query(AppointmentReminder)
            .filter(AppointmentReminder.appointment_id == appointment_id, AppointmentReminder.window == window)
            .one()
        )
        row.scheduled_for = datetime.now(UTC) - timedelta(minutes=1)
        row.status = ReminderStatus.scheduled.value
        db.commit()
        return row.id


def _stored_status(reminder_id: str) -> str:
    with SessionLocal() as db:
        return db.get(AppointmentReminder, reminder_id).status


def _household_member(phone: str, name: str) -> str:
    with SessionLocal() as db:
        member = Patient(name=name, phone_number=phone, is_primary_contact=False, source="import")
        db.add(member)
        db.commit()
        return member.id


def test_inactive_patient_reminder_is_suppressed_at_send_time(
    client: TestClient, auth_header: dict[str, str], reminder_meta
):
    _seed_template()
    patient_id = _patient(client, auth_header, "Inactive Later", "9000000201")
    appointment_id = _appointment(client, auth_header, patient_id, hours=12)
    reminder_id = _make_due(appointment_id)
    assert client.patch(f"/api/patients/{patient_id}", headers=auth_header, json={"status": "inactive"}).status_code == 200

    process_due_reminders()
    assert _stored_status(reminder_id) == ReminderStatus.suppressed.value
    process_due_reminders()
    with SessionLocal() as db:
        send_reminder(db, reminder_id, force=True)

    assert reminder_meta == []
    assert _stored_status(reminder_id) == ReminderStatus.suppressed.value
    detail = client.get(f"/api/appointments/{appointment_id}", headers=auth_header).json()
    assert _status_map(detail)["24h"] == "Suppressed"
    with SessionLocal() as db:
        assert db.query(Message).filter(Message.patient_id == patient_id).count() == 0
        audit = db.query(AuditLog).filter(AuditLog.action == "appointment.reminder_suppressed").all()
        assert len(audit) == 2
        assert all("9000000201" not in str(row.details) for row in audit)


def test_opted_out_patient_manual_send_is_refused(client: TestClient, auth_header: dict[str, str], reminder_meta):
    _seed_template()
    patient_id = _patient(client, auth_header, "Opted Out", "9000000202")
    appointment_id = _appointment(client, auth_header, patient_id)
    assert client.post(f"/api/patients/{patient_id}/opt-out", headers=auth_header).status_code == 200

    manual = client.post(f"/api/appointments/{appointment_id}/reminders/24h/send", headers=auth_header)
    assert manual.status_code == 409
    assert "opted out" in manual.json()["detail"]
    reminder_id = _make_due(appointment_id, "1h")
    with SessionLocal() as db:
        send_reminder(db, reminder_id, force=True)
    assert reminder_meta == []


def test_household_member_reminders_follow_the_phone_opt_out(
    client: TestClient, auth_header: dict[str, str], reminder_meta
):
    _seed_template()
    primary_id = _patient(client, auth_header, "Household Contact", "9000000203")
    member_id = _household_member("+919000000203", "Household Child")
    appointment_id = _appointment(client, auth_header, member_id, hours=12)

    sent = client.post(f"/api/appointments/{appointment_id}/reminders/1h/send", headers=auth_header)
    assert sent.status_code == 200, sent.text
    assert len(reminder_meta) == 1
    params = reminder_meta[0]["template"]["components"][0]["parameters"]
    assert params[0]["text"] == "Household"

    assert client.post(f"/api/patients/{primary_id}/opt-out", headers=auth_header).status_code == 200
    reminder_id = _make_due(appointment_id, "24h")
    process_due_reminders()
    assert len(reminder_meta) == 1
    assert _stored_status(reminder_id) == ReminderStatus.suppressed.value


def test_suppressed_reminder_can_send_after_patient_is_reactivated(
    client: TestClient, auth_header: dict[str, str], reminder_meta
):
    _seed_template()
    patient_id = _patient(client, auth_header, "Back Again", "9000000204")
    appointment_id = _appointment(client, auth_header, patient_id)
    client.patch(f"/api/patients/{patient_id}", headers=auth_header, json={"status": "inactive"})
    assert client.post(f"/api/appointments/{appointment_id}/reminders/24h/send", headers=auth_header).status_code == 409
    client.patch(f"/api/patients/{patient_id}", headers=auth_header, json={"status": "active"})
    sent = client.post(f"/api/appointments/{appointment_id}/reminders/24h/send", headers=auth_header)
    assert sent.status_code == 200, sent.text
    assert len(reminder_meta) == 1
    again = client.post(f"/api/appointments/{appointment_id}/reminders/24h/send", headers=auth_header)
    assert again.status_code == 409
    assert len(reminder_meta) == 1
