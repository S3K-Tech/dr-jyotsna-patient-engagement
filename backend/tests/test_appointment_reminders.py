"""Appointment WhatsApp reminder scheduling, send, dedupe, and cancel behaviour."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.appointment_reminder import AppointmentReminder
from app.models.enums import ReminderStatus, TemplateStatus
from app.models.message import Message
from app.models.whatsapp import WhatsAppTemplate
from app.services.appointments.reminder_service import process_due_reminders, send_reminder
from app.services.whatsapp.meta_whatsapp_service import SentMessage

IST = ZoneInfo("Asia/Kolkata")

REMINDER_BODY = (
    "Hello {{1}}, this is a reminder from {{2}}. "
    "Your appointment is on {{3}} at {{4}}. Visit type: {{5}}."
)


@pytest.fixture()
def reminder_meta(monkeypatch):
    payloads: list[dict] = []

    def fake_send(self, payload):
        payloads.append(payload)
        return SentMessage(whatsapp_message_id=f"wamid.reminder.{len(payloads)}")

    monkeypatch.setattr("app.services.whatsapp.meta_whatsapp_service.MetaWhatsAppService._send", fake_send)
    settings = get_settings()
    monkeypatch.setattr(settings, "whatsapp_appointment_reminder_template_name", "appointment_reminder")
    monkeypatch.setattr(settings, "whatsapp_appointment_reminder_template_language", "en")
    monkeypatch.setattr(settings, "clinic_display_name", "Dr. Jyotsna Jagtap ENT Hospital")
    return payloads


def _seed_template(db=None) -> None:
    own = db is None
    if own:
        db = SessionLocal()
    try:
        row = (
            db.query(WhatsAppTemplate)
            .filter(WhatsAppTemplate.name == "appointment_reminder", WhatsAppTemplate.language == "en")
            .one_or_none()
        )
        if row is None:
            row = WhatsAppTemplate(name="appointment_reminder", language="en")
            db.add(row)
        row.category = "UTILITY"
        row.status = TemplateStatus.approved.value
        row.meta_template_id = "meta-reminder"
        row.components = [{"type": "BODY", "text": REMINDER_BODY}]
        row.body_preview = REMINDER_BODY
        db.commit()
    finally:
        if own:
            db.close()


def _patient(client: TestClient, headers: dict[str, str], name: str, phone: str) -> str:
    response = client.post(
        "/api/patients",
        headers=headers,
        json={
            "name": name,
            "phone_number": phone,
            "opt_in": True,
            "consent_source": "In clinic",
            "segment_slugs": [],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _book(
    client: TestClient,
    headers: dict[str, str],
    patient_id: str,
    start: datetime,
    *,
    minutes: int = 30,
):
    return client.post(
        "/api/appointments",
        headers=headers,
        json={
            "patient_id": patient_id,
            "appointment_type": "ent_consultation",
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(minutes=minutes)).isoformat(),
            "notes": "Reminder test",
        },
    )


def _status_map(body: dict) -> dict[str, str]:
    return {item["window"]: item["status"] for item in body.get("reminders") or []}


def test_create_schedules_24h_and_2h_reminders(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header, "Reminder Patient", "9000000001")
    start = datetime.now(IST) + timedelta(hours=48)
    created = _book(client, auth_header, patient_id, start)
    assert created.status_code == 201, created.text
    statuses = _status_map(created.json())
    assert statuses["24h"] == "Scheduled"
    assert statuses["2h"] == "Scheduled"

    detail = client.get(f"/api/appointments/{created.json()['id']}", headers=auth_header)
    assert detail.status_code == 200, detail.text
    reminders = {item["window"]: item for item in detail.json()["reminders"]}
    assert reminders["24h"]["scheduled_for"]
    assert reminders["2h"]["scheduled_for"]
    due_24 = datetime.fromisoformat(reminders["24h"]["scheduled_for"].replace("Z", "+00:00"))
    due_2 = datetime.fromisoformat(reminders["2h"]["scheduled_for"].replace("Z", "+00:00"))
    start_utc = start.astimezone(UTC)
    assert abs((start_utc - due_24) - timedelta(hours=24)) < timedelta(seconds=2)
    assert abs((start_utc - due_2) - timedelta(hours=2)) < timedelta(seconds=2)


def test_short_notice_marks_24h_not_applicable(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header, "Short Notice", "9000000002")
    start = datetime.now(IST) + timedelta(hours=12)
    created = _book(client, auth_header, patient_id, start)
    assert created.status_code == 201, created.text
    statuses = _status_map(created.json())
    assert statuses["24h"] == "Not applicable"
    assert statuses["2h"] == "Scheduled"


def test_worker_sends_due_reminder_once(client: TestClient, auth_header: dict[str, str], reminder_meta):
    _seed_template()
    patient_id = _patient(client, auth_header, "Due Reminder", "9000000003")
    start = datetime.now(IST) + timedelta(hours=23, minutes=30)
    created = _book(client, auth_header, patient_id, start)
    assert created.status_code == 201, created.text
    appointment_id = created.json()["id"]

    db = SessionLocal()
    try:
        row = (
            db.query(AppointmentReminder)
            .filter(
                AppointmentReminder.appointment_id == appointment_id,
                AppointmentReminder.window == "24h",
            )
            .one()
        )
        # Make the 24h window due without waiting a day.
        row.scheduled_for = datetime.now(UTC) - timedelta(minutes=1)
        row.status = ReminderStatus.scheduled.value
        db.commit()
    finally:
        db.close()

    process_due_reminders()
    process_due_reminders()

    assert len(reminder_meta) == 1
    payload = reminder_meta[0]
    assert payload["type"] == "template"
    assert payload["template"]["name"] == "appointment_reminder"
    params = payload["template"]["components"][0]["parameters"]
    assert params[0]["text"] == "Due"
    assert "Jyotsna" in params[1]["text"]

    detail = client.get(f"/api/appointments/{appointment_id}", headers=auth_header)
    statuses = _status_map(detail.json())
    assert statuses["24h"] == "Sent"
    assert statuses["2h"] == "Scheduled"

    db = SessionLocal()
    try:
        messages = db.query(Message).filter(Message.patient_id == patient_id).all()
        assert len(messages) == 1
        assert messages[0].whatsapp_message_id == "wamid.reminder.1"
        assert messages[0].idempotency_key == f"appointment:{appointment_id}:reminder:24h"
    finally:
        db.close()


def test_duplicate_send_is_blocked_by_idempotency(
    client: TestClient, auth_header: dict[str, str], reminder_meta
):
    _seed_template()
    patient_id = _patient(client, auth_header, "No Duplicate", "9000000004")
    start = datetime.now(IST) + timedelta(hours=48)
    created = _book(client, auth_header, patient_id, start)
    appointment_id = created.json()["id"]

    db = SessionLocal()
    try:
        row = (
            db.query(AppointmentReminder)
            .filter(
                AppointmentReminder.appointment_id == appointment_id,
                AppointmentReminder.window == "2h",
            )
            .one()
        )
        reminder_id = row.id
    finally:
        db.close()

    for _ in range(2):
        db = SessionLocal()
        try:
            send_reminder(db, reminder_id, force=True)
        finally:
            db.close()
    assert len(reminder_meta) == 1

    again = client.post(
        f"/api/appointments/{appointment_id}/reminders/2h/send",
        headers=auth_header,
    )
    assert again.status_code == 409, again.text
    assert len(reminder_meta) == 1


def test_cancelled_appointment_does_not_send_reminder(
    client: TestClient, auth_header: dict[str, str], reminder_meta
):
    _seed_template()
    patient_id = _patient(client, auth_header, "Cancel Reminder", "9000000005")
    start = datetime.now(IST) + timedelta(hours=48)
    created = _book(client, auth_header, patient_id, start)
    appointment_id = created.json()["id"]

    cancelled = client.post(f"/api/appointments/{appointment_id}/cancel", headers=auth_header)
    assert cancelled.status_code == 200, cancelled.text
    statuses = _status_map(cancelled.json())
    assert statuses["24h"] == "Not applicable"
    assert statuses["2h"] == "Not applicable"

    db = SessionLocal()
    try:
        rows = db.query(AppointmentReminder).filter(AppointmentReminder.appointment_id == appointment_id).all()
        for row in rows:
            row.scheduled_for = datetime.now(UTC) - timedelta(minutes=1)
            row.status = ReminderStatus.scheduled.value
        db.commit()
        reminder_ids = [row.id for row in rows]
    finally:
        db.close()

    process_due_reminders()
    assert reminder_meta == []

    for reminder_id in reminder_ids:
        db = SessionLocal()
        try:
            send_reminder(db, reminder_id, force=True)
        finally:
            db.close()
    assert reminder_meta == []

    detail = client.get(f"/api/appointments/{appointment_id}", headers=auth_header)
    statuses = _status_map(detail.json())
    assert statuses["24h"] == "Not applicable"
    assert statuses["2h"] == "Not applicable"


def test_completed_and_no_show_skip_reminders(
    client: TestClient, auth_header: dict[str, str], reminder_meta
):
    _seed_template()
    for index, (status, phone) in enumerate((("completed", "9000000006"), ("no_show", "9000000007"))):
        patient_id = _patient(client, auth_header, f"Status {status}", phone)
        start = datetime.now(IST) + timedelta(hours=48 + index * 5)
        created = _book(client, auth_header, patient_id, start)
        appointment_id = created.json()["id"]
        patched = client.patch(
            f"/api/appointments/{appointment_id}",
            headers=auth_header,
            json={"status": status},
        )
        assert patched.status_code == 200, patched.text
        statuses = _status_map(patched.json())
        assert statuses["24h"] == "Not applicable"
        assert statuses["2h"] == "Not applicable"

    process_due_reminders()
    assert reminder_meta == []


def test_manual_send_uses_approved_template(
    client: TestClient, auth_header: dict[str, str], reminder_meta
):
    _seed_template()
    patient_id = _patient(client, auth_header, "Manual Send", "9000000008")
    start = datetime.now(IST) + timedelta(hours=48)
    created = _book(client, auth_header, patient_id, start)
    appointment_id = created.json()["id"]

    sent = client.post(
        f"/api/appointments/{appointment_id}/reminders/24h/send",
        headers=auth_header,
    )
    assert sent.status_code == 200, sent.text
    assert _status_map(sent.json())["24h"] == "Sent"
    assert len(reminder_meta) == 1
    assert reminder_meta[0]["template"]["name"] == "appointment_reminder"
