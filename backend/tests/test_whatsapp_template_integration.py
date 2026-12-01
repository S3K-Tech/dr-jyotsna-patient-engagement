"""Approved Meta templates wired to appointment notices, reminders, feedback, and campaigns.

Every send here is a dry run or goes to a mocked client. Meta is not contacted.
"""

import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.models.appointment_reminder import AppointmentReminder
from app.models.enums import TemplateStatus
from app.models.message import Message
from app.models.whatsapp import WhatsAppTemplate
from app.services.appointments.reminder_service import send_reminder
from app.services.whatsapp.meta_whatsapp_service import MetaWhatsAppService, SentMessage

IST = ZoneInfo("Asia/Kolkata")
CLINIC = "Dr. Jyotsna Jagtap ENT Hospital"

LIFECYCLE_BODIES = {
    "appointment_booked": "Hello {{1}}, your appointment is booked for {{2}} at {{3}} with {{4}}. {{5}}",
    "appointment_confirmed": "Hello {{1}}, your appointment on {{2}} at {{3}} with {{4}} is confirmed.",
    "appointment_rescheduled": "Hello {{1}}, your appointment moved from {{2}} {{3}} to {{4}} {{5}} with {{6}}.",
    "appointment_cancelled": "Hello {{1}}, your appointment on {{2}} at {{3}} with {{4}} is cancelled.",
}
REMINDER_BODY = "Hello {{1}}, a reminder from {{2}}: your visit is on {{3}} at {{4}}. Visit type: {{5}}."


def _seed(name: str, body: str, *, category: str = "UTILITY", status: str = TemplateStatus.approved.value,
          language: str = "en", extra: list[dict] | None = None) -> None:
    with SessionLocal() as db:
        row = (
            db.query(WhatsAppTemplate)
            .filter(WhatsAppTemplate.name == name, WhatsAppTemplate.language == language)
            .one_or_none()
        )
        if row is None:
            row = WhatsAppTemplate(name=name, language=language)
            db.add(row)
        row.category = category
        row.status = status
        row.meta_template_id = f"meta-{name}"
        row.components = [*(extra or []), {"type": "BODY", "text": body}]
        row.body_preview = body
        db.commit()


@pytest.fixture()
def mocked_meta(monkeypatch):
    """Capture every template payload. Free-form text must never be attempted."""
    payloads: list[dict] = []

    def fake_send(self, payload):
        payloads.append(payload)
        return SentMessage(whatsapp_message_id=f"wamid.mock.{len(payloads)}")

    def no_free_form(self, **kwargs):
        raise AssertionError("free-form text must not replace an appointment template")

    monkeypatch.setattr(MetaWhatsAppService, "_send", fake_send)
    monkeypatch.setattr(MetaWhatsAppService, "send_text", no_free_form)
    settings = get_settings()
    for field, value in {
        "whatsapp_appointment_booked_template_name": "appointment_booked",
        "whatsapp_appointment_confirmed_template_name": "appointment_confirmed",
        "whatsapp_appointment_rescheduled_template_name": "appointment_rescheduled",
        "whatsapp_appointment_cancelled_template_name": "appointment_cancelled",
        "whatsapp_appointment_lifecycle_template_language": "en",
        "whatsapp_appointment_reminder_template_name": "appointment_reminder",
        "whatsapp_appointment_reminder_24h_template_name": "",
        "whatsapp_appointment_reminder_1h_template_name": "",
        "whatsapp_appointment_reminder_template_language": "en",
        "clinic_display_name": CLINIC,
        "clinic_visit_instructions": "Arrive 10 minutes early.",
        "clinic_contact_phone": "+91 20 0000 0000",
    }.items():
        monkeypatch.setattr(settings, field, value)
    return payloads


def _live(monkeypatch, *fields: str) -> None:
    for field in fields:
        monkeypatch.setattr(get_settings(), field, "live")


def _patient(client: TestClient, headers: dict, name: str, phone: str) -> str:
    response = client.post(
        "/api/patients",
        headers=headers,
        json={"name": name, "phone_number": phone, "opt_in": True, "consent_source": "In clinic", "segment_slugs": []},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _book(client: TestClient, headers: dict, patient_id: str, start: datetime, **extra) -> dict:
    response = client.post(
        "/api/appointments",
        headers=headers,
        json={
            "patient_id": patient_id,
            "appointment_type": extra.get("appointment_type", "rhinoplasty_consultation"),
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(minutes=30)).isoformat(),
            "notes": "",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _body_params(payload: dict) -> list[str]:
    components = payload["template"].get("components") or []
    assert [item["type"] for item in components] == ["body"]
    return [item["text"] for item in components[0]["parameters"]]


def test_defaults_map_events_to_approved_names_and_every_flow_is_a_dry_run():
    settings = Settings(_env_file=None, environment="production")
    assert settings.whatsapp_appointment_booked_template_name == "appointment_booked"
    assert settings.whatsapp_appointment_confirmed_template_name == "appointment_confirmed"
    assert settings.whatsapp_appointment_rescheduled_template_name == "appointment_rescheduled"
    assert settings.whatsapp_appointment_cancelled_template_name == "appointment_cancelled"
    assert settings.whatsapp_appointment_reminder_template_name == "appointment_reminder"
    assert settings.whatsapp_appointment_lifecycle_template_language == "en"
    assert settings.whatsapp_appointment_reminder_template_language == "en"
    # appointment_feedback is still in review at Meta.
    assert settings.whatsapp_appointment_feedback_template_name == ""
    # Production does not send any of these until delivery is explicitly live.
    assert settings.lifecycle_dry_run is True
    assert settings.reminder_dry_run is True
    assert settings.feedback_dry_run is True


def test_lifecycle_events_send_their_template_with_meta_parameter_order(
    client: TestClient, auth_header: dict[str, str], mocked_meta, monkeypatch
):
    for name, body in LIFECYCLE_BODIES.items():
        _seed(name, body)
    _live(monkeypatch, "whatsapp_lifecycle_delivery")
    patient_id = _patient(client, auth_header, "Meera Kulkarni", "9100000201")
    start = datetime(2027, 11, 26, 14, 30, tzinfo=IST)
    appointment_id = _book(client, auth_header, patient_id, start)["id"]

    confirmed = client.patch(f"/api/appointments/{appointment_id}", headers=auth_header, json={"status": "confirmed"})
    assert confirmed.status_code == 200, confirmed.text
    new_start = datetime(2027, 11, 28, 10, 0, tzinfo=IST)
    moved = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"start_time": new_start.isoformat(), "end_time": (new_start + timedelta(minutes=30)).isoformat()},
    )
    assert moved.status_code == 200, moved.text
    cancelled = client.post(f"/api/appointments/{appointment_id}/cancel", headers=auth_header)
    assert cancelled.status_code == 200, cancelled.text

    sent = {payload["template"]["name"]: payload for payload in mocked_meta}
    assert list(sent) == list(LIFECYCLE_BODIES)
    for payload in mocked_meta:
        assert payload["type"] == "template"
        assert payload["template"]["language"] == {"code": "en"}
        assert payload["to"] == "919100000201"
    assert _body_params(sent["appointment_booked"]) == [
        "Meera Kulkarni", "26 Nov 2027", "2:30 PM", CLINIC, "Please be on time for your appointment. Contact +91 20 0000 0000",
    ]
    assert _body_params(sent["appointment_confirmed"]) == ["Meera Kulkarni", "26 Nov 2027", "2:30 PM", CLINIC]
    assert _body_params(sent["appointment_rescheduled"]) == [
        "Meera Kulkarni", "26 Nov 2027", "2:30 PM", "28 Nov 2027", "10:00 AM", CLINIC,
    ]
    assert _body_params(sent["appointment_cancelled"]) == ["Meera Kulkarni", "28 Nov 2027", "10:00 AM", CLINIC]

    again = client.patch(f"/api/appointments/{appointment_id}", headers=auth_header, json={"status": "cancelled"})
    assert again.status_code == 200, again.text
    assert len(mocked_meta) == 4


def _reminder_id(appointment_id: str, window: str) -> str:
    with SessionLocal() as db:
        return (
            db.query(AppointmentReminder.id)
            .filter(AppointmentReminder.appointment_id == appointment_id, AppointmentReminder.window == window)
            .scalar()
        )


def test_24h_and_1h_reminders_use_the_reminder_template_and_parameter_order(
    client: TestClient, auth_header: dict[str, str], mocked_meta, monkeypatch
):
    _seed("appointment_booked", LIFECYCLE_BODIES["appointment_booked"])
    _seed("appointment_reminder", REMINDER_BODY)
    _live(monkeypatch, "whatsapp_reminder_delivery")
    patient_id = _patient(client, auth_header, "Asha Rao Patil", "9100000202")
    start = datetime.now(IST).replace(hour=11, minute=0, second=0, microsecond=0) + timedelta(days=3)
    appointment_id = _book(client, auth_header, patient_id, start)["id"]
    booked_payloads = len(mocked_meta)

    with SessionLocal() as db:
        for window in ("24h", "1h"):
            row = send_reminder(db, _reminder_id(appointment_id, window), force=True)
            assert row.status == "sent", row.error_message

    reminders = mocked_meta[booked_payloads:]
    assert [payload["template"]["name"] for payload in reminders] == ["appointment_reminder", "appointment_reminder"]
    expected = ["Asha", CLINIC, start.strftime("%d %b %Y"), start.strftime("%I:%M %p").lstrip("0"),
                "Rhinoplasty consultation"]
    for payload in reminders:
        assert payload["template"]["language"] == {"code": "en"}
        assert _body_params(payload) == expected


def test_window_specific_reminder_template_overrides_the_shared_name(
    client: TestClient, auth_header: dict[str, str], mocked_meta, monkeypatch
):
    _seed("appointment_reminder", REMINDER_BODY)
    _seed("appointment_reminder_1h", "Hello {{1}}, see you soon at {{2}}.")
    monkeypatch.setattr(get_settings(), "whatsapp_appointment_reminder_1h_template_name", "appointment_reminder_1h")
    _live(monkeypatch, "whatsapp_reminder_delivery")
    patient_id = _patient(client, auth_header, "Window Override", "9100000203")
    start = (datetime.now(IST) + timedelta(days=2)).replace(hour=11, minute=0, second=0, microsecond=0)
    appointment_id = _book(client, auth_header, patient_id, start)["id"]
    mocked_meta.clear()

    with SessionLocal() as db:
        send_reminder(db, _reminder_id(appointment_id, "1h"), force=True)
        send_reminder(db, _reminder_id(appointment_id, "24h"), force=True)
    assert [payload["template"]["name"] for payload in mocked_meta] == ["appointment_reminder_1h", "appointment_reminder"]
    visit_time = start.strftime("%I:%M %p").lstrip("0")
    assert _body_params(mocked_meta[0]) == ["Window", visit_time]


@pytest.mark.parametrize(
    ("seed", "expected"),
    [
        (None, "WHATSAPP_APPOINTMENT_REMINDER_TEMPLATE_NAME"),
        ({"status": TemplateStatus.pending.value}, "Its Meta status is pending"),
        ({"language": "en_US"}, "Meta has it in: en_US"),
        ({"category": "MARKETING"}, "is a MARKETING template"),
        ({"extra": [{"type": "HEADER", "format": "TEXT", "text": "Hi {{1}}"}]}, "header variable"),
    ],
)
def test_unusable_reminder_template_fails_clearly_without_sending(
    client: TestClient, auth_header: dict[str, str], mocked_meta, monkeypatch, caplog, seed, expected
):
    if seed is not None:
        _seed("appointment_reminder", REMINDER_BODY, **seed)
    _live(monkeypatch, "whatsapp_reminder_delivery")
    patient_id = _patient(client, auth_header, "Broken Template", "9100000204")
    appointment_id = _book(client, auth_header, patient_id, (datetime.now(IST) + timedelta(days=2)).replace(hour=11, minute=0, second=0, microsecond=0))["id"]
    mocked_meta.clear()

    with caplog.at_level(logging.WARNING, logger="app.services.appointments.reminder_service"):
        with SessionLocal() as db:
            row = send_reminder(db, _reminder_id(appointment_id, "24h"), force=True)
            assert row.status == "failed"
            assert expected in row.error_message
            assert "No WhatsApp message was sent." in row.error_message
            assert row.message_id is None
    assert mocked_meta == []
    assert expected in caplog.text
    with SessionLocal() as db:
        assert db.query(Message).filter(Message.idempotency_key.contains(":reminder:")).count() == 0


def test_blank_or_wrong_category_lifecycle_template_fails_without_sending(
    client: TestClient, auth_header: dict[str, str], mocked_meta, monkeypatch, caplog
):
    _live(monkeypatch, "whatsapp_lifecycle_delivery")
    monkeypatch.setattr(get_settings(), "whatsapp_appointment_booked_template_name", "")
    blank_patient = _patient(client, auth_header, "Blank Name", "9100000205")
    with caplog.at_level(logging.WARNING, logger="app.services.appointments.lifecycle_service"):
        blank = _book(client, auth_header, blank_patient, datetime(2027, 12, 1, 10, 0, tzinfo=IST))
    notice = blank["notifications"][0]
    assert notice["status"] == "Failed"
    assert "not configured" in notice["error_message"]
    assert "WHATSAPP_APPOINTMENT_BOOKED_TEMPLATE_NAME" in caplog.text

    monkeypatch.setattr(get_settings(), "whatsapp_appointment_booked_template_name", "appointment_booked")
    _seed("appointment_booked", LIFECYCLE_BODIES["appointment_booked"], category="MARKETING")
    marketing_patient = _patient(client, auth_header, "Marketing Category", "9100000206")
    marketing = _book(client, auth_header, marketing_patient, datetime(2027, 12, 2, 10, 0, tzinfo=IST))
    assert marketing["notifications"][0]["status"] == "Failed"
    assert "needs a UTILITY template" in marketing["notifications"][0]["error_message"]
    assert mocked_meta == []


def test_feedback_in_review_is_not_sent_even_when_named(
    client: TestClient, auth_header: dict[str, str], mocked_meta, monkeypatch
):
    from app.models.appointment_feedback import AppointmentFeedback
    from app.services.appointments.feedback_service import send_feedback

    settings = get_settings()
    _seed("appointment_feedback", "Hi {{1}}, how was your visit?", status=TemplateStatus.pending.value,
          extra=[{"type": "BUTTONS", "buttons": [{"type": "URL", "text": "Rate", "url": "https://x.test/f/{{1}}"}]}])
    monkeypatch.setattr(settings, "whatsapp_feedback_delay_hours", 0)
    patient_id = _patient(client, auth_header, "Feedback Pending", "9100000207")
    appointment_id = _book(client, auth_header, patient_id, datetime(2027, 6, 1, 10, 0, tzinfo=IST))["id"]
    done = client.patch(f"/api/appointments/{appointment_id}", headers=auth_header, json={"status": "completed"})
    assert done.status_code == 200, done.text
    mocked_meta.clear()

    for name, expected in (("", "not configured"), ("appointment_feedback", "Its Meta status is pending")):
        monkeypatch.setattr(settings, "whatsapp_appointment_feedback_template_name", name)
        _live(monkeypatch, "whatsapp_feedback_delivery")
        with SessionLocal() as db:
            row = db.query(AppointmentFeedback).filter(AppointmentFeedback.appointment_id == appointment_id).one()
            row.status = "scheduled"
            row.scheduled_for = datetime.now(UTC) - timedelta(minutes=1)
            db.commit()
            sent = send_feedback(db, row.id)
            assert sent.status == "failed"
            assert expected in sent.error_message
    assert mocked_meta == []


def test_campaign_requires_a_marketing_template(
    client: TestClient, auth_header: dict[str, str], mocked_meta
):
    _seed("campaign", "Hi {{1}}, {{2}}", category="MARKETING")
    _seed("appointment_booked", LIFECYCLE_BODIES["appointment_booked"])
    with SessionLocal() as db:
        ids = {row.name: row.id for row in db.query(WhatsAppTemplate).all()}
    patient_id = _patient(client, auth_header, "Rachel Fernandes", "9100000208")

    refused = client.post(
        "/api/campaigns",
        headers=auth_header,
        json={"name": "Wrong", "campaign_type": "marketing", "message_text": "Hello",
              "whatsapp_template_id": ids["appointment_booked"], "patient_ids": [patient_id]},
    )
    assert refused.status_code == 400, refused.text
    assert "MARKETING" in refused.json()["detail"]

    created = client.post(
        "/api/campaigns",
        headers=auth_header,
        json={"name": "Awareness week", "campaign_type": "marketing", "message_text": "ENT week\nstarts Monday",
              "whatsapp_template_id": ids["campaign"], "patient_ids": [patient_id]},
    )
    assert created.status_code == 201, created.text
    sent = client.post(f"/api/campaigns/{created.json()['id']}/send", headers=auth_header)
    assert sent.status_code == 200, sent.text
    assert len(mocked_meta) == 1
    assert mocked_meta[0]["template"]["name"] == "campaign"
    assert _body_params(mocked_meta[0]) == ["Rachel", "ENT week starts Monday"]
