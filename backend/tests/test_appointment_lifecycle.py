"""WhatsApp notices for booked, confirmed, rescheduled, and cancelled appointments.

Every send in this file is a dry run or a mocked client. Meta is not contacted.
"""

import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.appointment import Appointment
from app.models.appointment_notification import AppointmentNotification
from app.models.enums import DeliveryStatus, MessageType, ReminderStatus, TemplateStatus
from app.models.message import Message
from app.models.whatsapp import WhatsAppTemplate
from app.services.appointments.lifecycle_service import deliver_scheduled_notifications
from app.services.appointments.lifecycle_template import format_clinic_date, format_clinic_time
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError, MetaWhatsAppService, SentMessage

IST = ZoneInfo("Asia/Kolkata")

BODIES = {
    "appointment_booked": "Hello {{1}}. Your visit is on {{2}} at {{3}} with {{4}}. {{5}}",
    "appointment_confirmed": "Hello {{1}}. Confirmed for {{2}} at {{3}} with {{4}}.",
    "appointment_rescheduled": "Hello {{1}}. Moved from {{2}} {{3}} to {{4}} {{5}} at {{6}}.",
    "appointment_cancelled": "Hello {{1}}. Cancelled for {{2}} at {{3}} with {{4}}.",
}


@pytest.fixture()
def lifecycle_settings(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "whatsapp_appointment_booked_template_name", "appointment_booked")
    monkeypatch.setattr(settings, "whatsapp_appointment_confirmed_template_name", "appointment_confirmed")
    monkeypatch.setattr(settings, "whatsapp_appointment_rescheduled_template_name", "appointment_rescheduled")
    monkeypatch.setattr(settings, "whatsapp_appointment_cancelled_template_name", "appointment_cancelled")
    monkeypatch.setattr(settings, "whatsapp_appointment_lifecycle_template_language", "en")
    monkeypatch.setattr(settings, "whatsapp_lifecycle_delivery", "dry_run")
    monkeypatch.setattr(settings, "clinic_display_name", "Dr. Jyotsna Jagtap ENT Hospital")
    monkeypatch.setattr(settings, "clinic_visit_instructions", "Arrive 10 minutes early.")
    monkeypatch.setattr(settings, "clinic_contact_phone", "+91 20 0000 0000")

    def tripwire(self, payload):
        raise AssertionError(f"dry run tried to reach WhatsApp with {payload.get('type')}")

    monkeypatch.setattr(MetaWhatsAppService, "_send", tripwire)
    return settings


def _seed_templates(*names: str, status: str = TemplateStatus.approved.value, body: str | None = None) -> None:
    db = SessionLocal()
    try:
        for name in names:
            row = (
                db.query(WhatsAppTemplate)
                .filter(WhatsAppTemplate.name == name, WhatsAppTemplate.language == "en")
                .one_or_none()
            )
            if row is None:
                row = WhatsAppTemplate(name=name, language="en")
                db.add(row)
            text = body if body is not None else BODIES[name]
            row.category = "UTILITY"
            row.status = status
            row.meta_template_id = f"meta-{name}"
            row.components = [{"type": "BODY", "text": text}]
            row.body_preview = text
        db.commit()
    finally:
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


def _book(client: TestClient, headers: dict[str, str], patient_id: str, start: datetime, **extra):
    body = {
        "patient_id": patient_id,
        "appointment_type": extra.pop("appointment_type", "ent_consultation"),
        "start_time": start.isoformat(),
        "end_time": (start + timedelta(minutes=extra.pop("minutes", 30))).isoformat(),
        "notes": extra.pop("notes", "Bring previous reports"),
    }
    if "status" in extra:
        body["status"] = extra.pop("status")
    return client.post("/api/appointments", headers=headers, json=body)


def _events(payload: dict) -> list[str]:
    return [item["event"] for item in payload["notifications"]]


def _messages(patient_id: str) -> list[dict]:
    db = SessionLocal()
    try:
        rows = (
            db.query(Message)
            .filter(Message.patient_id == patient_id)
            .order_by(Message.created_at.asc(), Message.id.asc())
            .all()
        )
        return [
            {
                "content": row.content,
                "status": row.status,
                "wamid": row.whatsapp_message_id,
                "key": row.idempotency_key,
                "type": row.message_type,
                "direction": row.direction,
            }
            for row in rows
        ]
    finally:
        db.close()


def test_ist_formatting_uses_the_clinic_clock():
    late_utc = datetime(2026, 11, 26, 20, 30, tzinfo=UTC)
    assert format_clinic_date(late_utc) == "27 Nov 2026"
    assert format_clinic_time(late_utc) == "2:00 AM"
    morning_utc = datetime(2026, 11, 26, 3, 5, tzinfo=UTC)
    assert format_clinic_date(morning_utc) == "26 Nov 2026"
    assert format_clinic_time(morning_utc) == "8:35 AM"


def test_booking_notification_is_a_dry_run(
    client: TestClient, auth_header: dict[str, str], lifecycle_settings, caplog
):
    _seed_templates("appointment_booked", "appointment_confirmed", "appointment_rescheduled", "appointment_cancelled")
    patient_id = _patient(client, auth_header, "Meera Kulkarni", "9100000101")
    start = datetime(2027, 11, 26, 14, 30, tzinfo=IST)
    with caplog.at_level(logging.INFO, logger="app.services.appointments.lifecycle_service"):
        created = _book(client, auth_header, patient_id, start)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "scheduled"
    assert _events(body) == ["booked"]
    notice = body["notifications"][0]
    assert notice["status"] == "Sent"
    assert notice["whatsapp_message_id"].startswith("dry-run:")
    assert "dry run" in caplog.text.lower()
    assert "WhatsApp was not contacted" in caplog.text

    messages = _messages(patient_id)
    assert len(messages) == 1
    assert messages[0]["type"] == MessageType.template.value
    assert messages[0]["direction"] == "outbound"
    assert messages[0]["status"] == DeliveryStatus.sent.value
    assert messages[0]["wamid"].startswith("dry-run:")
    assert messages[0]["key"] == f"appointment:{body['id']}:lifecycle:booked"
    assert "Meera Kulkarni" in messages[0]["content"]
    assert "26 Nov 2027" in messages[0]["content"]
    assert "2:30 PM" in messages[0]["content"]
    assert "Dr. Jyotsna Jagtap ENT Hospital" in messages[0]["content"]
    assert "Please be on time for your appointment." in messages[0]["content"]
    assert "Arrive 10 minutes early" not in messages[0]["content"]
    assert "minutes before" not in messages[0]["content"].lower()
    assert "+91 20 0000 0000" in messages[0]["content"]

    confirmed_at_create = _patient(client, auth_header, "Already Confirmed", "9100000102")
    created_confirmed = _book(
        client,
        auth_header,
        confirmed_at_create,
        datetime(2027, 11, 27, 11, 0, tzinfo=IST),
        status="confirmed",
    )
    assert created_confirmed.status_code == 201, created_confirmed.text
    assert created_confirmed.json()["status"] == "confirmed"
    assert _events(created_confirmed.json()) == ["booked"]


def test_confirmation_notification_is_sent_once(
    client: TestClient, auth_header: dict[str, str], lifecycle_settings
):
    _seed_templates("appointment_booked", "appointment_confirmed", "appointment_rescheduled", "appointment_cancelled")
    patient_id = _patient(client, auth_header, "Confirm Once", "9100000103")
    created = _book(client, auth_header, patient_id, datetime(2027, 12, 2, 18, 30, tzinfo=IST))
    assert created.status_code == 201, created.text
    appointment_id = created.json()["id"]

    confirmed = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"status": "confirmed"},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "confirmed"
    assert _events(confirmed.json()) == ["booked", "confirmed"]
    confirmed_notice = confirmed.json()["notifications"][1]
    assert confirmed_notice["status"] == "Sent"
    assert confirmed_notice["whatsapp_message_id"].startswith("dry-run:")

    again = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"status": "confirmed"},
    )
    assert again.status_code == 200, again.text
    assert _events(again.json()) == ["booked", "confirmed"]
    messages = _messages(patient_id)
    assert len(messages) == 2
    assert sum(1 for item in messages if ":lifecycle:confirmed" in item["key"]) == 1
    confirmed_body = next(item["content"] for item in messages if item["key"].endswith(":lifecycle:confirmed"))
    assert "Confirm Once" in confirmed_body
    assert "2 Dec 2027" in confirmed_body
    assert "6:30 PM" in confirmed_body
    assert "Dr. Jyotsna Jagtap ENT Hospital" in confirmed_body


def test_reschedule_notification_includes_old_and_new_times(
    client: TestClient, auth_header: dict[str, str], lifecycle_settings
):
    _seed_templates("appointment_booked", "appointment_confirmed", "appointment_rescheduled", "appointment_cancelled")
    patient_id = _patient(client, auth_header, "Move Visit", "9100000104")
    start = datetime(2027, 12, 3, 14, 30, tzinfo=IST)
    created = _book(client, auth_header, patient_id, start)
    appointment_id = created.json()["id"]
    new_start = datetime(2027, 12, 4, 10, 0, tzinfo=IST)
    moved = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={
            "start_time": new_start.isoformat(),
            "end_time": (new_start + timedelta(minutes=30)).isoformat(),
        },
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["status"] == "rescheduled"
    assert _events(moved.json()) == ["booked", "rescheduled"]
    messages = _messages(patient_id)
    rescheduled = next(item for item in messages if ":lifecycle:rescheduled:" in item["key"])
    assert rescheduled["wamid"].startswith("dry-run:")
    assert "Move Visit" in rescheduled["content"]
    assert "3 Dec 2027" in rescheduled["content"]
    assert "2:30 PM" in rescheduled["content"]
    assert "4 Dec 2027" in rescheduled["content"]
    assert "10:00 AM" in rescheduled["content"]
    assert "Dr. Jyotsna Jagtap ENT Hospital" in rescheduled["content"]

    notes = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"notes": "Bring the scan, not the photos."},
    )
    assert notes.status_code == 200, notes.text
    later_end = new_start + timedelta(minutes=45)
    longer = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"end_time": later_end.isoformat(), "appointment_type": "follow_up"},
    )
    assert longer.status_code == 200, longer.text
    same_time = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={
            "start_time": new_start.isoformat(),
            "end_time": later_end.isoformat(),
        },
    )
    assert same_time.status_code == 200, same_time.text
    assert _events(same_time.json()) == ["booked", "rescheduled"]
    assert len(_messages(patient_id)) == 2
    assert same_time.json()["notes"] == "Bring the scan, not the photos."
    assert same_time.json()["appointment_type"] == "follow_up"


def test_cancellation_notification_is_sent_once(
    client: TestClient, auth_header: dict[str, str], lifecycle_settings
):
    _seed_templates("appointment_booked", "appointment_confirmed", "appointment_rescheduled", "appointment_cancelled")
    patient_id = _patient(client, auth_header, "Cancel Visit", "9100000105")
    start = datetime(2027, 12, 5, 11, 15, tzinfo=IST)
    created = _book(client, auth_header, patient_id, start)
    appointment_id = created.json()["id"]
    cancelled = client.post(f"/api/appointments/{appointment_id}/cancel", headers=auth_header)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    assert _events(cancelled.json()) == ["booked", "cancelled"]
    cancelled_notice = cancelled.json()["notifications"][1]
    assert cancelled_notice["status"] == "Sent"
    assert cancelled_notice["whatsapp_message_id"].startswith("dry-run:")
    messages = _messages(patient_id)
    cancelled_body = next(item["content"] for item in messages if item["key"].endswith(":lifecycle:cancelled"))
    assert "Cancel Visit" in cancelled_body
    assert "5 Dec 2027" in cancelled_body
    assert "11:15 AM" in cancelled_body

    again = client.post(f"/api/appointments/{appointment_id}/cancel", headers=auth_header)
    assert again.status_code == 409, again.text
    repeated = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"status": "cancelled"},
    )
    assert repeated.status_code == 200, repeated.text
    assert _events(repeated.json()) == ["booked", "cancelled"]
    assert len(_messages(patient_id)) == 2

    skipped = _patient(client, auth_header, "Never Booked", "9100000106")
    not_a_visit = _book(
        client,
        auth_header,
        skipped,
        datetime(2027, 12, 6, 12, 0, tzinfo=IST),
        status="cancelled",
    )
    assert not_a_visit.status_code == 201, not_a_visit.text
    assert not_a_visit.json()["notifications"] == []
    assert _messages(skipped) == []


def test_template_is_required_and_unapproved_templates_are_not_sent(
    client: TestClient, auth_header: dict[str, str], lifecycle_settings
):
    patient_id = _patient(client, auth_header, "No Template", "9100000107")
    missing = _book(client, auth_header, patient_id, datetime(2027, 12, 7, 14, 0, tzinfo=IST))
    assert missing.status_code == 201, missing.text
    notice = missing.json()["notifications"][0]
    assert notice["event"] == "booked"
    assert notice["status"] == "Failed"
    assert notice["whatsapp_message_id"] is None
    assert "WHATSAPP_APPOINTMENT_BOOKED_TEMPLATE_NAME" in notice["error_message"]
    assert "not approved" in notice["error_message"]
    assert _messages(patient_id) == []

    _seed_templates("appointment_booked", status=TemplateStatus.pending.value)
    pending_patient = _patient(client, auth_header, "Pending Template", "9100000108")
    pending = _book(client, auth_header, pending_patient, datetime(2027, 12, 8, 14, 0, tzinfo=IST))
    assert pending.status_code == 201, pending.text
    pending_notice = pending.json()["notifications"][0]
    assert pending_notice["status"] == "Failed"
    assert pending_notice["whatsapp_message_id"] is None
    assert _messages(pending_patient) == []

    _seed_templates("appointment_booked", body="Hello {{patient_name}}")
    named_patient = _patient(client, auth_header, "Named Variables", "9100000109")
    named = _book(client, auth_header, named_patient, datetime(2027, 12, 9, 14, 0, tzinfo=IST))
    assert named.status_code == 201, named.text
    assert named.json()["notifications"][0]["status"] == "Failed"
    assert "named variables" in named.json()["notifications"][0]["error_message"]
    assert _messages(named_patient) == []


def test_failed_delivery_is_recorded_once_and_the_visit_remains(
    client: TestClient, auth_header: dict[str, str], lifecycle_settings, monkeypatch
):
    _seed_templates("appointment_booked", "appointment_confirmed", "appointment_rescheduled", "appointment_cancelled")
    patient_id = _patient(client, auth_header, "Send Failed", "9100000110")
    created = _book(client, auth_header, patient_id, datetime(2027, 12, 10, 14, 0, tzinfo=IST))
    appointment_id = created.json()["id"]
    calls = {"count": 0}

    def fail(self, **kwargs):
        calls["count"] += 1
        raise MetaAPIError("The template send was rejected.", error_code=132001)

    monkeypatch.setattr(MetaWhatsAppService, "send_template", fail)
    monkeypatch.setattr(lifecycle_settings, "whatsapp_lifecycle_delivery", "live")
    confirmed = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"status": "confirmed"},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "confirmed"
    failed = next(item for item in confirmed.json()["notifications"] if item["event"] == "confirmed")
    assert failed["status"] == "Failed"
    assert "rejected" in failed["error_message"]
    assert failed["whatsapp_message_id"] is None
    assert calls["count"] == 1

    again = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"status": "confirmed"},
    )
    assert again.status_code == 200, again.text
    assert calls["count"] == 1
    messages = _messages(patient_id)
    confirmed_messages = [item for item in messages if item["key"].endswith(":lifecycle:confirmed")]
    assert len(confirmed_messages) == 1
    assert confirmed_messages[0]["status"] == DeliveryStatus.failed.value
    assert confirmed_messages[0]["wamid"] is None
    booked = next(item for item in messages if item["key"].endswith(":lifecycle:booked"))
    assert booked["wamid"].startswith("dry-run:")


def test_commit_failure_does_not_send(
    client: TestClient, auth_header: dict[str, str], lifecycle_settings, monkeypatch
):
    _seed_templates("appointment_booked")
    patient_id = _patient(client, auth_header, "Rollback Visit", "9100000111")
    delivered: list[str] = []
    monkeypatch.setattr(
        "app.services.appointments.lifecycle_service.deliver_scheduled_notifications",
        lambda *args, **kwargs: delivered.append("sent"),
    )
    original_commit = Session.commit

    def boom(self):
        raise RuntimeError("commit failed")

    monkeypatch.setattr(Session, "commit", boom)
    start = datetime(2027, 12, 11, 14, 0, tzinfo=IST)
    with pytest.raises(RuntimeError, match="commit failed"):
        client.post(
            "/api/appointments",
            headers=auth_header,
            json={
                "patient_id": patient_id,
                "appointment_type": "ent_consultation",
                "start_time": start.isoformat(),
                "end_time": (start + timedelta(minutes=30)).isoformat(),
                "notes": "",
            },
        )
    monkeypatch.setattr(Session, "commit", original_commit)
    assert delivered == []
    db = SessionLocal()
    try:
        assert db.query(Appointment).count() == 0
        assert db.query(AppointmentNotification).count() == 0
        assert db.query(Message).filter(Message.idempotency_key.contains("lifecycle")).count() == 0
    finally:
        db.close()


def test_opted_out_patient_is_not_notified(
    client: TestClient, auth_header: dict[str, str], lifecycle_settings
):
    _seed_templates("appointment_booked")
    patient_id = _patient(client, auth_header, "Opted Out", "9100000112")
    assert client.post(f"/api/patients/{patient_id}/opt-out", headers=auth_header).status_code == 200
    created = _book(client, auth_header, patient_id, datetime(2027, 12, 12, 14, 0, tzinfo=IST))
    assert created.status_code == 201, created.text
    notice = created.json()["notifications"][0]
    assert notice["status"] == "Suppressed"
    assert notice["whatsapp_message_id"] is None
    assert _messages(patient_id) == []


def test_invalid_booking_does_not_notify(
    client: TestClient, auth_header: dict[str, str], lifecycle_settings
):
    _seed_templates("appointment_booked")
    patient_id = _patient(client, auth_header, "Bad Time", "9100000113")
    start = datetime(2027, 12, 13, 14, 0, tzinfo=IST)
    created = _book(client, auth_header, patient_id, start, minutes=-15)
    assert created.status_code == 400, created.text
    db = SessionLocal()
    try:
        assert db.query(Appointment).count() == 0
        assert db.query(AppointmentNotification).count() == 0
        assert db.query(Message).count() == 0
    finally:
        db.close()


def test_creation_uses_appointment_confirm_when_booked_template_is_not_synced(
    client: TestClient, auth_header: dict[str, str], lifecycle_settings, monkeypatch
):
    body = "Hello {{1}}. Confirmed {{2}} at {{3}} with {{4}}. Visit: {{5}}."
    _seed_templates("appointment_confirm", body=body)
    monkeypatch.setattr(lifecycle_settings, "whatsapp_lifecycle_delivery", "live")
    sent: list[dict] = []

    def capture(self, **kwargs):
        sent.append(kwargs)
        return SentMessage(whatsapp_message_id="wamid.confirm.1")

    monkeypatch.setattr(MetaWhatsAppService, "send_template", capture)
    patient_id = _patient(client, auth_header, "Confirm Template", "9100000114")
    start = datetime(2027, 12, 14, 14, 30, tzinfo=IST)
    created = _book(client, auth_header, patient_id, start, appointment_type="follow_up")
    assert created.status_code == 201, created.text
    notice = created.json()["notifications"][0]
    assert notice["event"] == "booked"
    assert notice["status"] == "Sent"
    assert notice["whatsapp_message_id"] == "wamid.confirm.1"
    assert created.json()["status"] == "scheduled"
    assert sent[0]["template_name"] == "appointment_confirm"
    assert [item["text"] for item in sent[0]["components"][0]["parameters"]] == [
        "Confirm Template",
        "14 Dec 2027",
        "2:30 PM",
        "Dr. Jyotsna Jagtap ENT Hospital",
        "Follow-up",
    ]
    assert "Follow-up" in _messages(patient_id)[0]["content"]
    assert "Arrive 10 minutes early" not in _messages(patient_id)[0]["content"]

    again = _book(client, auth_header, patient_id, start, appointment_type="follow_up")
    assert again.status_code == 409, again.text
    assert len(sent) == 1


def test_a_retried_delivery_does_not_send_a_second_confirmation(
    client: TestClient, auth_header: dict[str, str], lifecycle_settings, monkeypatch
):
    _seed_templates("appointment_booked")
    monkeypatch.setattr(lifecycle_settings, "whatsapp_lifecycle_delivery", "live")
    calls = {"count": 0}

    def capture(self, **kwargs):
        calls["count"] += 1
        return SentMessage(whatsapp_message_id="wamid.once")

    monkeypatch.setattr(MetaWhatsAppService, "send_template", capture)
    patient_id = _patient(client, auth_header, "Retry Safe", "9100000115")
    created = _book(client, auth_header, patient_id, datetime(2027, 12, 15, 11, 0, tzinfo=IST))
    assert created.status_code == 201, created.text
    assert calls["count"] == 1
    appointment_id = created.json()["id"]

    db = SessionLocal()
    try:
        notice = db.query(AppointmentNotification).filter(AppointmentNotification.appointment_id == appointment_id).one()
        notice.status = ReminderStatus.scheduled.value
        db.commit()
        deliver_scheduled_notifications(db, appointment_id)
    finally:
        db.close()
    assert calls["count"] == 1
    detail = client.get(f"/api/appointments/{appointment_id}", headers=auth_header)
    assert detail.status_code == 200, detail.text
    assert detail.json()["notifications"][0]["whatsapp_message_id"] == "wamid.once"
    assert detail.json()["notifications"][0]["status"] == "Sent"


def test_live_confirmation_is_limited_to_the_test_number(
    client: TestClient, auth_header: dict[str, str], lifecycle_settings, monkeypatch
):
    _seed_templates("appointment_booked")
    monkeypatch.setattr(lifecycle_settings, "whatsapp_lifecycle_delivery", "live")
    monkeypatch.setattr(lifecycle_settings, "whatsapp_test_recipients", "9100000116")
    calls = {"count": 0}

    def capture(self, **kwargs):
        calls["count"] += 1
        return SentMessage(whatsapp_message_id="wamid.test.only")

    monkeypatch.setattr(MetaWhatsAppService, "send_template", capture)
    allowed = _patient(client, auth_header, "Test Patient", "9100000116")
    blocked = _patient(client, auth_header, "Other Patient", "9100000117")
    allowed_visit = _book(client, auth_header, allowed, datetime(2027, 12, 16, 10, 0, tzinfo=IST))
    blocked_visit = _book(client, auth_header, blocked, datetime(2027, 12, 16, 18, 30, tzinfo=IST))
    assert allowed_visit.status_code == 201, allowed_visit.text
    assert blocked_visit.status_code == 201, blocked_visit.text
    assert allowed_visit.json()["notifications"][0]["status"] == "Sent"
    assert allowed_visit.json()["notifications"][0]["whatsapp_message_id"] == "wamid.test.only"
    blocked_notice = blocked_visit.json()["notifications"][0]
    assert blocked_notice["status"] == "Suppressed"
    assert "test number" in blocked_notice["error_message"]
    assert blocked_notice["whatsapp_message_id"] is None
    assert blocked_visit.json()["status"] == "scheduled"
    assert calls["count"] == 1
    assert _messages(blocked) == []


def test_webhook_failure_is_shown_on_the_appointment(
    client: TestClient, auth_header: dict[str, str], lifecycle_settings, monkeypatch
):
    import hashlib
    import hmac
    import json

    _seed_templates("appointment_booked")
    monkeypatch.setattr(lifecycle_settings, "whatsapp_lifecycle_delivery", "live")

    def capture(self, **kwargs):
        return SentMessage(whatsapp_message_id="wamid.fail.later")

    monkeypatch.setattr(MetaWhatsAppService, "send_template", capture)
    patient_id = _patient(client, auth_header, "Later Fail", "9100000118")
    created = _book(client, auth_header, patient_id, datetime(2027, 12, 17, 10, 0, tzinfo=IST))
    assert created.status_code == 201, created.text
    payload = {
        "object": "whatsapp_business_account",
        "entry": [{
            "changes": [{
                "field": "messages",
                "value": {
                    "statuses": [{
                        "id": "wamid.fail.later",
                        "status": "failed",
                        "timestamp": "1764500000",
                        "errors": [{"code": 131026, "title": "Message undeliverable"}],
                    }]
                },
            }]
        }],
    }
    raw = json.dumps(payload).encode()
    digest = hmac.new(b"test-app-secret", raw, hashlib.sha256).hexdigest()
    webhook = client.post(
        "/api/webhooks/whatsapp",
        content=raw,
        headers={"X-Hub-Signature-256": f"sha256={digest}", "Content-Type": "application/json"},
    )
    assert webhook.status_code == 200, webhook.text
    detail = client.get(f"/api/appointments/{created.json()['id']}", headers=auth_header)
    notice = detail.json()["notifications"][0]
    assert notice["status"] == "Failed"
    assert notice["whatsapp_message_id"] == "wamid.fail.later"
    assert "undeliverable" in (notice["error_message"] or "").lower()
    assert detail.json()["status"] == "scheduled"


def test_booking_inside_the_hour_still_sends_appointment_booked(
    client: TestClient, auth_header: dict[str, str], lifecycle_settings, monkeypatch
):
    _seed_templates("appointment_booked")
    monkeypatch.setattr(lifecycle_settings, "whatsapp_lifecycle_delivery", "live")
    sent: list[dict] = []

    def capture(self, **kwargs):
        sent.append(kwargs)
        return SentMessage(whatsapp_message_id="wamid.soon.booked")

    monkeypatch.setattr(MetaWhatsAppService, "send_template", capture)
    patient_id = _patient(client, auth_header, "Noon Visit", "9100000119")
    from app.services.appointments.clinic_hours import next_valid_start

    start = next_valid_start(datetime.now(IST) + timedelta(hours=1))
    created = _book(client, auth_header, patient_id, start)
    assert created.status_code == 201, created.text
    assert created.json()["notifications"][0]["event"] == "booked"
    assert created.json()["notifications"][0]["status"] == "Sent"
    assert sent[0]["template_name"] == "appointment_booked"
    values = [item["text"] for item in sent[0]["components"][0]["parameters"]]
    assert values[2] == format_clinic_time(start)

    cancelled = _book(
        client,
        auth_header,
        patient_id,
        next_valid_start(start + timedelta(hours=3)),
        status="cancelled",
    )
    assert cancelled.status_code == 201, cancelled.text
    assert cancelled.json()["notifications"] == []
    assert len(sent) == 1


def test_approved_reschedule_template_uses_the_new_time(
    client: TestClient, auth_header: dict[str, str], lifecycle_settings, monkeypatch
):
    _seed_templates("appointment_booked")
    _seed_templates(
        "appointment_rescheduled",
        body="Hello {{1}}. New date {{2}}. New time {{3}}.",
    )
    monkeypatch.setattr(lifecycle_settings, "whatsapp_lifecycle_delivery", "live")
    sent: list[dict] = []

    def capture(self, **kwargs):
        sent.append(kwargs)
        return SentMessage(whatsapp_message_id=f"wamid.move.{len(sent)}")

    monkeypatch.setattr(MetaWhatsAppService, "send_template", capture)
    patient_id = _patient(client, auth_header, "Move Noon", "9100000120")
    start = datetime(2027, 12, 20, 11, 0, tzinfo=IST)
    created = _book(client, auth_header, patient_id, start)
    assert created.status_code == 201, created.text
    new_start = datetime(2027, 12, 20, 12, 45, tzinfo=IST)
    moved = client.patch(
        f"/api/appointments/{created.json()['id']}",
        headers=auth_header,
        json={
            "start_time": new_start.isoformat(),
            "end_time": (new_start + timedelta(minutes=30)).isoformat(),
        },
    )
    assert moved.status_code == 200, moved.text
    rescheduled = next(item for item in sent if item["template_name"] == "appointment_rescheduled")
    values = [item["text"] for item in rescheduled["components"][0]["parameters"]]
    assert values == ["Move Noon", "20 Dec 2027", "12:45 PM"]
    assert len([item for item in sent if item["template_name"] == "appointment_rescheduled"]) == 1
