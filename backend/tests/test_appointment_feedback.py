"""Post-appointment feedback. Every send is a dry run or a fake client. Meta is not contacted."""

import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.admin_user import AdminUser
from app.models.appointment_feedback import AppointmentFeedback
from app.models.appointment_reminder import AppointmentReminder
from app.models.enums import DeliveryStatus, TemplateStatus
from app.models.message import Message
from app.models.patient import Patient
from app.models.whatsapp import WhatsAppTemplate
from app.services.appointments.feedback_service import idempotency_key, process_due_feedback, send_feedback
from app.services.patients.patient_service import record_opt_out
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError, MetaWhatsAppService, SentMessage
from tests.test_faq_flow import _payload, _signed

IST = ZoneInfo("Asia/Kolkata")
BODY = "Hello {{1}}. Please tell us how your visit went."
SECRET_NOTE = "Secret diagnosis note that must stay off WhatsApp"


class FakeWhatsApp:
    def __init__(self, error: Exception | None = None) -> None:
        self.calls: list[dict] = []
        self.error = error

    def send_template(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SentMessage(whatsapp_message_id="wamid.feedback.fake")


@pytest.fixture()
def feedback_settings(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "whatsapp_appointment_feedback_template_name", "appointment_feedback")
    monkeypatch.setattr(settings, "whatsapp_appointment_feedback_template_language", "en")
    monkeypatch.setattr(settings, "whatsapp_feedback_delivery", "dry_run")
    monkeypatch.setattr(settings, "whatsapp_feedback_delay_hours", 0)
    monkeypatch.setattr(settings, "feedback_link_valid_hours", 168)

    def tripwire(self, payload):
        raise AssertionError(f"feedback tried to reach WhatsApp with {payload.get('type')}")

    monkeypatch.setattr(MetaWhatsAppService, "_send", tripwire)
    return settings


def _seed_template(
    *,
    status: str = TemplateStatus.approved.value,
    body: str = BODY,
    url: str | None = "https://clinic.example/feedback/{{1}}",
    name: str = "appointment_feedback",
) -> None:
    db = SessionLocal()
    try:
        row = (
            db.query(WhatsAppTemplate)
            .filter(WhatsAppTemplate.name == name, WhatsAppTemplate.language == "en")
            .one_or_none()
        )
        if row is None:
            row = WhatsAppTemplate(name=name, language="en")
            db.add(row)
        buttons = []
        if url is not None:
            buttons.append({"type": "URL", "text": "Share feedback", "url": url})
        row.category = "UTILITY"
        row.status = status
        row.meta_template_id = "meta-appointment-feedback"
        row.components = [{"type": "BODY", "text": body}, {"type": "BUTTONS", "buttons": buttons}]
        row.body_preview = body
        db.commit()
    finally:
        db.close()


def _patient(client: TestClient, headers: dict[str, str], name: str, phone: str) -> dict:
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
    return response.json()


def _book(client: TestClient, headers: dict[str, str], patient_id: str, start: datetime, **extra):
    body = {
        "patient_id": patient_id,
        "appointment_type": "ent_consultation",
        "start_time": start.isoformat(),
        "end_time": (start + timedelta(minutes=30)).isoformat(),
        "notes": extra.pop("notes", SECRET_NOTE),
    }
    if "status" in extra:
        body["status"] = extra.pop("status")
    return client.post("/api/appointments", headers=headers, json=body)


def _rows() -> list[AppointmentFeedback]:
    db = SessionLocal()
    try:
        return db.query(AppointmentFeedback).order_by(AppointmentFeedback.created_at.asc()).all()
    finally:
        db.close()


def _reload(feedback_id: str) -> AppointmentFeedback:
    db = SessionLocal()
    try:
        row = db.get(AppointmentFeedback, feedback_id)
        assert row is not None
        db.expunge(row)
        return row
    finally:
        db.close()


def _make_feedback_due(appointment_id: str) -> None:
    """Pull a future end-time request into the past so a test can send it now."""
    db = SessionLocal()
    try:
        row = db.query(AppointmentFeedback).filter(AppointmentFeedback.appointment_id == appointment_id).one()
        row.scheduled_for = datetime.now(UTC) - timedelta(minutes=1)
        if row.status == "not_applicable":
            return
        row.status = "scheduled"
        db.commit()
    finally:
        db.close()


def _messages(patient_id: str) -> list[Message]:
    db = SessionLocal()
    try:
        rows = db.query(Message).filter(Message.patient_id == patient_id).all()
        for row in rows:
            db.expunge(row)
        return rows
    finally:
        db.close()


def _staff(client: TestClient) -> dict[str, str]:
    db = SessionLocal()
    try:
        db.add(
            AdminUser(
                email="staff-feedback@clinic.test",
                full_name="Feedback Staff",
                password_hash=hash_password("staff-password-123"),
                role="staff",
            )
        )
        db.commit()
    finally:
        db.close()
    token = client.post(
        "/api/auth/login",
        json={"email": "staff-feedback@clinic.test", "password": "staff-password-123"},
    )
    assert token.status_code == 200, token.text
    return {"Authorization": f"Bearer {token.json()['access_token']}"}


def test_delay_setting_defaults_to_two_hours_and_stays_a_dry_run():
    assert Settings.model_fields["whatsapp_feedback_delay_hours"].default == 2
    assert get_settings().feedback_dry_run is True


def test_completed_visit_sends_immediately_even_before_the_end_time(
    client: TestClient, auth_header, feedback_settings, monkeypatch
):
    monkeypatch.setattr(feedback_settings, "whatsapp_feedback_delay_hours", 2)
    _seed_template()
    patient = _patient(client, auth_header, "Delay Patient", "9100000201")
    start = datetime(2027, 6, 1, 10, 0, tzinfo=IST)
    created = _book(client, auth_header, patient["id"], start, status="completed")
    assert created.status_code == 201, created.text
    assert created.json()["feedback"]["status"] == "Sent"
    rows = _rows()
    assert len(rows) == 1
    row = rows[0]
    assert row.appointment_id == created.json()["id"]
    assert row.patient_id == patient["id"]
    assert row.status == "sent"
    assert row.sent_at is not None
    due = row.scheduled_for if row.scheduled_for.tzinfo is not None else row.scheduled_for.replace(tzinfo=UTC)
    assert due < start.astimezone(UTC)
    process_due_feedback()
    assert _reload(row.id).status == "sent"
    messages = _messages(patient["id"])
    assert len(messages) == 1
    assert messages[0].whatsapp_message_id.startswith("dry-run:")


def test_cancelled_and_no_show_visits_are_not_asked(client: TestClient, auth_header, feedback_settings):
    _seed_template()
    patient = _patient(client, auth_header, "Closed Visit", "9100000202")
    cancelled = _book(client, auth_header, patient["id"], datetime(2027, 6, 2, 10, 0, tzinfo=IST), status="cancelled")
    missed = _book(client, auth_header, patient["id"], datetime(2027, 6, 2, 12, 0, tzinfo=IST), status="no_show")
    assert cancelled.status_code == 201, cancelled.text
    assert missed.status_code == 201, missed.text
    assert _rows() == []
    process_due_feedback()
    assert _messages(patient["id"]) == []


def test_a_scheduled_visit_is_not_asked_until_it_is_marked_completed(
    client: TestClient, auth_header, feedback_settings
):
    _seed_template()
    patient = _patient(client, auth_header, "Still Booked", "9100000203")
    start = datetime(2027, 6, 3, 10, 0, tzinfo=IST)
    created = _book(client, auth_header, patient["id"], start)
    assert created.status_code == 201, created.text
    db = SessionLocal()
    try:
        reminders = db.query(AppointmentReminder).filter_by(appointment_id=created.json()["id"]).count()
    finally:
        db.close()
    assert reminders >= 1
    assert _rows() == []
    assert created.json()["feedback"] is None
    process_due_feedback()
    assert _messages(patient["id"]) == []

    completed = client.patch(
        f"/api/appointments/{created.json()['id']}",
        headers=auth_header,
        json={"status": "completed"},
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["feedback"]["status"] == "Sent"
    assert len(_messages(patient["id"])) == 1
    process_due_feedback()
    assert len(_messages(patient["id"])) == 1


def test_completing_twice_does_not_create_a_second_request(client: TestClient, auth_header, feedback_settings):
    monkeypatch_delay = feedback_settings
    monkeypatch_delay.whatsapp_feedback_delay_hours = 2
    patient = _patient(client, auth_header, "Twice Complete", "9100000204")
    created = _book(client, auth_header, patient["id"], datetime(2027, 6, 4, 10, 0, tzinfo=IST))
    assert created.status_code == 201, created.text
    appointment_id = created.json()["id"]
    first = client.patch(f"/api/appointments/{appointment_id}", headers=auth_header, json={"status": "completed"})
    assert first.status_code == 200, first.text
    original = _rows()[0]
    due = original.scheduled_for
    again = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"status": "completed", "notes": "Same visit"},
    )
    assert again.status_code == 200, again.text
    rows = _rows()
    assert len(rows) == 1
    assert rows[0].id == original.id
    assert rows[0].scheduled_for == due
    assert rows[0].idempotency_key == idempotency_key(appointment_id)


def test_a_sent_request_is_not_sent_again_after_no_show_or_another_completion(
    client: TestClient, auth_header, feedback_settings, monkeypatch
):
    _seed_template()
    monkeypatch.setattr(feedback_settings, "whatsapp_feedback_delay_hours", 2)
    patient = _patient(client, auth_header, "Changed Visit", "9100000205")
    created = _book(client, auth_header, patient["id"], datetime(2027, 6, 5, 10, 0, tzinfo=IST))
    appointment_id = created.json()["id"]
    completed = client.patch(f"/api/appointments/{appointment_id}", headers=auth_header, json={"status": "completed"})
    assert completed.status_code == 200, completed.text
    assert completed.json()["feedback"]["status"] == "Sent"
    row = _rows()[0]
    assert len(_messages(patient["id"])) == 1

    missed = client.patch(f"/api/appointments/{appointment_id}", headers=auth_header, json={"status": "no_show"})
    assert missed.status_code == 200, missed.text
    assert missed.json()["feedback"]["status"] == "Sent"
    assert _reload(row.id).status == "not_applicable"
    process_due_feedback()
    assert len(_messages(patient["id"])) == 1

    restored = client.patch(f"/api/appointments/{appointment_id}", headers=auth_header, json={"status": "completed"})
    assert restored.status_code == 200, restored.text
    rows = _rows()
    assert len(rows) == 1
    assert rows[0].id == row.id
    assert rows[0].status == "not_applicable"
    assert len(_messages(patient["id"])) == 1


def test_dry_run_records_a_request_without_calling_whatsapp(
    client: TestClient, auth_header, feedback_settings, monkeypatch, caplog
):
    _seed_template()
    calls = FakeWhatsApp()
    monkeypatch.setattr(MetaWhatsAppService, "send_template", lambda self, **kwargs: calls.send_template(**kwargs))
    patient = _patient(client, auth_header, "Meera Kulkarni", "9100000206")
    with caplog.at_level(logging.INFO, logger="app.services.appointments.feedback_service"):
        created = _book(
            client,
            auth_header,
            patient["id"],
            datetime(2027, 6, 6, 10, 0, tzinfo=IST),
            status="completed",
        )
    assert created.status_code == 201, created.text
    row = _rows()[0]
    assert calls.calls == []
    assert "WhatsApp was not contacted" in caplog.text
    sent = _reload(row.id)
    assert sent.status == "sent"
    assert sent.token not in (sent.error_message or "")
    message = _messages(patient["id"])[0]
    assert message.status == DeliveryStatus.sent.value
    assert message.whatsapp_message_id.startswith("dry-run:")
    assert message.idempotency_key == f"appointment:{created.json()['id']}:feedback"
    assert "Meera" in message.content
    assert "Kulkarni" not in message.content
    assert sent.token not in message.content
    assert created.json()["id"] not in message.content
    assert patient["phone_number"] not in message.content
    assert SECRET_NOTE not in message.content


def test_a_live_send_uses_the_fake_client_and_only_the_token_plus_first_name(
    client: TestClient, auth_header, feedback_settings, monkeypatch
):
    _seed_template()
    monkeypatch.setattr(feedback_settings, "whatsapp_feedback_delivery", "live")
    fake = FakeWhatsApp()
    monkeypatch.setattr(MetaWhatsAppService, "send_template", lambda self, **kwargs: fake.send_template(**kwargs))
    patient = _patient(client, auth_header, "Meera Kulkarni", "9100000207")
    created = _book(client, auth_header, patient["id"], datetime(2027, 6, 7, 10, 0, tzinfo=IST), status="completed")
    assert created.status_code == 201, created.text
    row = _rows()[0]
    assert len(fake.calls) == 1
    call = fake.calls[0]
    assert call["template_name"] == "appointment_feedback"
    values = [param["text"] for component in call["components"] for param in component["parameters"]]
    assert values == ["Meera", row.token]
    assert created.json()["id"] not in values
    assert patient["id"] not in values
    assert SECRET_NOTE not in values
    assert _reload(row.id).status == "sent"


def test_missing_unapproved_and_invalid_templates_do_not_contact_whatsapp(
    client: TestClient, auth_header, feedback_settings, monkeypatch
):
    patient = _patient(client, auth_header, "No Template", "9100000208")
    created = _book(client, auth_header, patient["id"], datetime(2027, 6, 8, 10, 0, tzinfo=IST), status="completed")
    monkeypatch.setattr(feedback_settings, "whatsapp_appointment_feedback_template_name", "")
    _make_feedback_due(created.json()["id"])
    process_due_feedback()
    missing = _reload(_rows()[0].id)
    assert missing.status == "failed"
    assert "WHATSAPP_APPOINTMENT_FEEDBACK_TEMPLATE_NAME" in missing.error_message
    assert _messages(patient["id"]) == []

    monkeypatch.setattr(feedback_settings, "whatsapp_appointment_feedback_template_name", "appointment_feedback")
    _seed_template(status=TemplateStatus.pending.value)
    second = _book(client, auth_header, patient["id"], datetime(2027, 6, 9, 12, 0, tzinfo=IST), status="completed")
    assert second.status_code == 201, second.text
    _make_feedback_due(second.json()["id"])
    process_due_feedback()
    pending = next(row for row in _rows() if row.appointment_id == second.json()["id"])
    assert pending.status == "failed"
    assert "not approved" in pending.error_message

    _seed_template(body="Hello {{name}}")
    named = _book(client, auth_header, patient["id"], datetime(2027, 6, 10, 14, 0, tzinfo=IST), status="completed")
    _make_feedback_due(named.json()["id"])
    process_due_feedback()
    named_row = next(row for row in _rows() if row.appointment_id == named.json()["id"])
    assert named_row.status == "failed"
    assert "named variables" in named_row.error_message

    _seed_template(url="https://clinic.example/feedback/{{1}}/{{2}}")
    plain = _book(client, auth_header, patient["id"], datetime(2027, 6, 11, 18, 30, tzinfo=IST), status="completed")
    _make_feedback_due(plain.json()["id"])
    process_due_feedback()
    plain_row = next(row for row in _rows() if row.appointment_id == plain.json()["id"])
    assert plain_row.status == "failed"
    assert "only {{1}}" in plain_row.error_message
    assert created.status_code == 201
    assert _messages(patient["id"]) == []


def test_failed_delivery_is_not_retried(client: TestClient, auth_header, feedback_settings, monkeypatch):
    _seed_template()
    monkeypatch.setattr(feedback_settings, "whatsapp_feedback_delivery", "live")
    fake = FakeWhatsApp(MetaAPIError("Template rejected", error_code=132001))
    monkeypatch.setattr(MetaWhatsAppService, "send_template", lambda self, **kwargs: fake.send_template(**kwargs))
    patient = _patient(client, auth_header, "Rejected Send", "9100000209")
    booked = _book(client, auth_header, patient["id"], datetime(2027, 6, 9, 10, 0, tzinfo=IST))
    assert booked.status_code == 201, booked.text
    completed = client.patch(
        f"/api/appointments/{booked.json()['id']}",
        headers=auth_header,
        json={"status": "completed"},
    )
    assert completed.status_code == 200, completed.text
    again = client.patch(
        f"/api/appointments/{booked.json()['id']}",
        headers=auth_header,
        json={"status": "completed", "notes": "Same visit"},
    )
    assert again.status_code == 200, again.text
    row = _rows()[0]
    assert len(fake.calls) == 1
    failed = _reload(row.id)
    assert failed.status == "failed"
    assert "Template rejected" in failed.error_message
    assert completed.json()["feedback"]["status"] == "Failed"
    assert "Template rejected" in completed.json()["feedback"]["error_message"]
    message = _messages(patient["id"])[0]
    assert message.status == DeliveryStatus.failed.value
    assert message.whatsapp_message_id is None


def test_an_unconfirmed_send_is_failed_without_another_whatsapp_call(
    client: TestClient, auth_header, feedback_settings
):
    _seed_template()
    patient = _patient(client, auth_header, "Stuck Send", "9100000210")
    created = _book(client, auth_header, patient["id"], datetime(2027, 6, 10, 10, 0, tzinfo=IST))
    assert created.status_code == 201, created.text
    db = SessionLocal()
    try:
        stored = AppointmentFeedback(
            appointment_id=created.json()["id"],
            patient_id=patient["id"],
            status="scheduled",
            idempotency_key=idempotency_key(created.json()["id"]),
            token="a" * 43,
            scheduled_for=datetime.now(UTC) - timedelta(minutes=1),
        )
        db.add(stored)
        db.commit()
        feedback_id = stored.id
    finally:
        db.close()
    row = _reload(feedback_id)
    db = SessionLocal()
    try:
        message = Message(
            patient_id=patient["id"],
            direction="outbound",
            message_type="template",
            content="Hello Meera.",
            status=DeliveryStatus.pending.value,
            idempotency_key=row.idempotency_key,
        )
        db.add(message)
        db.flush()
        stored = db.get(AppointmentFeedback, row.id)
        stored.status = "sending"
        stored.message_id = message.id
        db.commit()
        fake = FakeWhatsApp()
        send_feedback(db, row.id, settings=get_settings(), whatsapp=fake)
    finally:
        db.close()
    assert fake.calls == []
    assert _reload(row.id).status == "failed"


def test_public_submission_links_the_visit_and_rejects_duplicates_and_bad_ratings(
    client: TestClient, auth_header, feedback_settings
):
    _seed_template()
    patient = _patient(client, auth_header, "Zebediah Quillfox", "9100000211")
    created = _book(client, auth_header, patient["id"], datetime(2027, 6, 11, 10, 0, tzinfo=IST), status="completed")
    appointment_id = created.json()["id"]
    _make_feedback_due(appointment_id)
    process_due_feedback()
    row = _reload(_rows()[0].id)
    page = client.get(f"/feedback/{row.token}")
    assert page.status_code == 200
    assert "How was your visit?" in page.text
    assert "Zebediah" not in page.text
    assert "Quillfox" not in page.text
    assert appointment_id not in page.text
    assert patient["id"] not in page.text
    assert row.token not in page.text
    assert SECRET_NOTE not in page.text

    saved = client.post(
        f"/api/feedback/{row.token}",
        json={"rating": 5, "comments": "The visit was calm and clear."},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json() == {"message": "Your feedback has been received. It helps the clinic."}
    assert appointment_id not in saved.text
    assert patient["id"] not in saved.text
    stored = _reload(row.id)
    assert stored.status == "submitted"
    assert stored.rating == 5
    assert stored.comments == "The visit was calm and clear."
    assert stored.submitted_at is not None
    assert stored.patient_id == patient["id"]
    assert stored.appointment_id == appointment_id

    again = client.post(f"/api/feedback/{row.token}", json={"rating": 1, "comments": "Second try"})
    assert again.status_code == 409
    assert again.json()["detail"] == "Thank you. This feedback was already received."
    assert _reload(row.id).rating == 5

    other = _patient(client, auth_header, "Rating Check", "9100000291")
    other_visit = _book(client, auth_header, other["id"], datetime(2027, 6, 11, 14, 0, tzinfo=IST), status="completed")
    _make_feedback_due(other_visit.json()["id"])
    process_due_feedback()
    open_row = next(item for item in _rows() if item.patient_id == other["id"])
    for rating in (0, 6, "five", True):
        rejected = client.post(f"/api/feedback/{open_row.token}", json={"rating": rating, "comments": "No"})
        assert rejected.status_code == 422
        assert "Choose a rating from 1 to 5." in rejected.text
    bad = client.post(f"/feedback/{open_row.token}", data={"rating": "9", "comments": "Too high"})
    assert bad.status_code == 422
    assert "Choose a rating from 1 to 5." in bad.text
    assert _reload(open_row.id).status == "sent"


def test_invalid_and_expired_tokens_and_a_visit_that_changes_after_send(
    client: TestClient, auth_header, feedback_settings
):
    _seed_template()
    unknown = client.post("/api/feedback/" + "b" * 43, json={"rating": 4})
    assert unknown.status_code == 404
    assert unknown.json()["detail"] == "This feedback link is not valid."
    page = client.get("/feedback/" + "c" * 43)
    assert page.status_code == 404
    assert "not valid" in page.text
    assert "patient" not in page.text.lower()

    patient = _patient(client, auth_header, "Expired Link", "9100000212")
    created = _book(client, auth_header, patient["id"], datetime(2027, 6, 12, 10, 0, tzinfo=IST), status="completed")
    _make_feedback_due(created.json()["id"])
    process_due_feedback()
    row = _rows()[0]
    db = SessionLocal()
    try:
        stored = db.get(AppointmentFeedback, row.id)
        stored.token_expires_at = datetime(2020, 1, 1, tzinfo=UTC)
        db.commit()
        token = stored.token
    finally:
        db.close()
    expired = client.post(f"/api/feedback/{token}", json={"rating": 4, "comments": "Too late"})
    assert expired.status_code == 410
    assert expired.json()["detail"] == "This feedback link has expired."
    expired_page = client.get(f"/feedback/{token}")
    assert expired_page.status_code == 410
    assert "expired" in expired_page.text
    assert "Expired Link" not in expired_page.text

    other = _patient(client, auth_header, "Withdrawn Link", "9100000213")
    other_visit = _book(client, auth_header, other["id"], datetime(2027, 6, 13, 12, 0, tzinfo=IST), status="completed")
    _make_feedback_due(other_visit.json()["id"])
    process_due_feedback()
    open_row = next(item for item in _rows() if item.appointment_id == other_visit.json()["id"])
    changed = client.patch(
        f"/api/appointments/{other_visit.json()['id']}",
        headers=auth_header,
        json={"status": "cancelled"},
    )
    assert changed.status_code == 200, changed.text
    blocked = client.post(f"/api/feedback/{open_row.token}", json={"rating": 3, "comments": "After cancel"})
    assert blocked.status_code == 410
    assert blocked.json()["detail"] == "This feedback link is no longer available."
    assert _reload(open_row.id).status == "not_applicable"
    assert created.status_code == 201


def test_opted_out_patients_are_not_contacted(client: TestClient, auth_header, feedback_settings):
    _seed_template()
    patient = _patient(client, auth_header, "Opted Out", "9100000214")
    db = SessionLocal()
    try:
        record_opt_out(db, db.get(Patient, patient["id"]), None, "test")
        db.commit()
    finally:
        db.close()
    created = _book(client, auth_header, patient["id"], datetime(2027, 6, 13, 10, 0, tzinfo=IST), status="completed")
    assert created.status_code == 201, created.text
    _make_feedback_due(created.json()["id"])
    process_due_feedback()
    row = _reload(_rows()[0].id)
    assert row.status == "suppressed"
    assert _messages(patient["id"]) == []


def test_whatsapp_rating_comment_and_skip_are_stored_without_calling_meta(
    client: TestClient, auth_header, feedback_settings, monkeypatch
):
    _seed_template()

    def refuse(self, **kwargs):
        raise AssertionError(f"dry run tried to send {kwargs}")

    monkeypatch.setattr(MetaWhatsAppService, "send_text", refuse)
    monkeypatch.setattr(MetaWhatsAppService, "send_interactive", refuse)
    patient = _patient(client, auth_header, "Reply Patient", "9100000215")
    created = _book(client, auth_header, patient["id"], datetime(2027, 6, 14, 10, 0, tzinfo=IST), status="completed")
    _make_feedback_due(created.json()["id"])
    process_due_feedback()
    question = _payload("919100000215", "wamid.feedback.question", "What is rhinoplasty?")

    def recorded_send(self, **kwargs):
        return SentMessage(whatsapp_message_id="wamid.faq")

    monkeypatch.setattr("app.services.conversations.conversation_service.MetaWhatsAppService.send_text", recorded_send)
    monkeypatch.setattr(
        "app.services.conversations.conversation_service.MetaWhatsAppService.send_interactive",
        recorded_send,
    )
    assert client.post("/api/webhooks/whatsapp", content=question, headers=_signed(question)).status_code == 200
    assert _reload(_rows()[0].id).status == "sent"

    rating = _payload("919100000215", "wamid.feedback.rate", "5")
    assert client.post("/api/webhooks/whatsapp", content=rating, headers=_signed(rating)).status_code == 200
    rated = _reload(_rows()[0].id)
    assert rated.status == "awaiting_comment"
    assert rated.rating == 5
    assert rated.patient_id == patient["id"]
    assert rated.appointment_id == created.json()["id"]

    comment = _payload("919100000215", "wamid.feedback.comment", "The doctor explained the plan clearly.")
    assert client.post("/api/webhooks/whatsapp", content=comment, headers=_signed(comment)).status_code == 200
    stored = _reload(rated.id)
    assert stored.status == "submitted"
    assert stored.comments == "The doctor explained the plan clearly."
    bodies = [message.content for message in _messages(patient["id"])]
    assert any(body.startswith("Thank you for the rating") for body in bodies)
    assert any(body == "Thank you for sharing your feedback. It helps the clinic." for body in bodies)
    assert all(created.json()["id"] not in body for body in bodies)
    assert all("9100000215" not in body for body in bodies)

    other = _patient(client, auth_header, "Skip Patient", "9100000216")
    skipped_visit = _book(client, auth_header, other["id"], datetime(2027, 6, 18, 12, 0, tzinfo=IST), status="completed")
    assert skipped_visit.status_code == 201, skipped_visit.text
    _make_feedback_due(skipped_visit.json()["id"])
    process_due_feedback()
    other_row = next(item for item in _rows() if item.patient_id == other["id"])
    four = _payload("919100000216", "wamid.feedback.four", "4 stars")
    assert client.post("/api/webhooks/whatsapp", content=four, headers=_signed(four)).status_code == 200
    skipped = _payload(
        "919100000216",
        "wamid.feedback.skip",
        "Skip",
        {"type": "button_reply", "button_reply": {"id": "feedback-skip", "title": "Skip"}},
    )
    assert client.post("/api/webhooks/whatsapp", content=skipped, headers=_signed(skipped)).status_code == 200
    done = _reload(other_row.id)
    assert done.status == "submitted"
    assert done.rating == 4
    assert done.comments is None


def test_a_live_follow_up_uses_the_existing_interactive_button(
    client: TestClient, auth_header, feedback_settings, monkeypatch
):
    _seed_template()
    patient = _patient(client, auth_header, "Button Patient", "9100000217")
    booked = _book(client, auth_header, patient["id"], datetime(2027, 6, 15, 10, 0, tzinfo=IST), status="completed")
    _make_feedback_due(booked.json()["id"])
    process_due_feedback()
    calls: list[tuple[str, dict]] = []

    def send_interactive(self, **kwargs):
        calls.append(("interactive", kwargs))
        return SentMessage(whatsapp_message_id="wamid.prompt.live")

    def send_text(self, **kwargs):
        calls.append(("text", kwargs))
        return SentMessage(whatsapp_message_id="wamid.ack.live")

    monkeypatch.setattr(feedback_settings, "whatsapp_feedback_delivery", "live")
    monkeypatch.setattr(MetaWhatsAppService, "send_interactive", send_interactive)
    monkeypatch.setattr(MetaWhatsAppService, "send_text", send_text)
    rating = _payload("919100000217", "wamid.feedback.live", "3")
    assert client.post("/api/webhooks/whatsapp", content=rating, headers=_signed(rating)).status_code == 200
    kind, payload = calls[0]
    assert kind == "interactive"
    assert payload["kind"] == "buttons"
    assert payload["sections"][0]["rows"][0]["id"] == "feedback-skip"
    assert "rating" in payload["body"]
    assert _rows()[0].appointment_id not in payload["body"]


def test_staff_can_review_feedback_summary_and_filters(client: TestClient, auth_header, feedback_settings):
    _seed_template()
    assert client.get("/api/feedback").status_code == 401
    staff = _staff(client)
    first_patient = _patient(client, auth_header, "Summary One", "9100000218")
    second_patient = _patient(client, auth_header, "Summary Two", "9100000219")
    first = _book(client, auth_header, first_patient["id"], datetime(2027, 6, 16, 10, 0, tzinfo=IST), status="completed")
    second = _book(
        client, auth_header, second_patient["id"], datetime(2027, 6, 17, 12, 0, tzinfo=IST), status="completed"
    )
    waiting = _book(client, auth_header, first_patient["id"], datetime(2027, 6, 18, 14, 0, tzinfo=IST), status="completed")
    assert second.status_code == 201, second.text
    assert waiting.status_code == 201, waiting.text
    for visit in (first, second, waiting):
        _make_feedback_due(visit.json()["id"])
    process_due_feedback()
    rows = {row.appointment_id: row for row in _rows()}
    high = client.post(
        f"/api/feedback/{rows[first.json()['id']].token}",
        json={"rating": 5, "comments": "Kind and clear."},
    )
    low = client.post(f"/api/feedback/{rows[second.json()['id']].token}", json={"rating": 3, "comments": ""})
    assert high.status_code == 200, high.text
    assert low.status_code == 200, low.text

    listed = client.get("/api/feedback", headers=staff)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["summary"]["total_responses"] == 2
    assert body["summary"]["average_rating"] == 4.0
    assert body["summary"]["distribution"] == {"1": 0, "2": 0, "3": 1, "4": 0, "5": 1}
    assert body["summary"]["unanswered"] == 1
    by_appointment = {item["appointment_id"]: item for item in body["items"]}
    saved = by_appointment[first.json()["id"]]
    assert saved["patient_id"] == first_patient["id"]
    assert saved["patient_name"] == "Summary One"
    assert saved["rating"] == 5
    assert saved["comments"] == "Kind and clear."
    assert saved["request_status"] == "submitted"
    assert saved["delivery_status"] == "Sent"
    assert "token" not in saved
    unanswered = client.get("/api/feedback?unanswered=true", headers=staff)
    assert [item["appointment_id"] for item in unanswered.json()["items"]] == [waiting.json()["id"]]
    assert unanswered.json()["items"][0]["rating"] is None
    rated = client.get("/api/feedback?rating=5", headers=staff)
    assert [item["appointment_id"] for item in rated.json()["items"]] == [first.json()["id"]]
    assert rated.json()["summary"]["total_responses"] == 2

    db = SessionLocal()
    try:
        low_row = db.get(AppointmentFeedback, rows[second.json()["id"]].id)
        high_row = db.get(AppointmentFeedback, rows[first.json()["id"]].id)
        low_row.submitted_at = datetime(2020, 1, 2, tzinfo=UTC)
        high_row.submitted_at = datetime(2026, 6, 1, tzinfo=UTC)
        db.commit()
    finally:
        db.close()
    dated = client.get("/api/feedback?date_from=2026-01-01&date_to=2026-12-31", headers=staff)
    assert dated.status_code == 200, dated.text
    assert dated.json()["summary"]["total_responses"] == 1
    assert dated.json()["summary"]["average_rating"] == 5.0
    form = client.post(
        f"/feedback/{rows[waiting.json()['id']].token}",
        data={"rating": "4", "comments": "Short wait."},
    )
    assert form.status_code == 200
    assert "Thank you" in form.text
    assert "Summary One" not in form.text
    assert waiting.json()["id"] not in form.text


def test_missing_duration_uses_the_appointment_type_default(client: TestClient):
    del client
    from types import SimpleNamespace

    from app.services.appointments.feedback_service import feedback_moment

    start = datetime(2027, 6, 1, 10, 0, tzinfo=IST)
    visit = SimpleNamespace(start_time=start, end_time=None, appointment_type="follow_up")
    with SessionLocal() as db:
        due = feedback_moment(db, visit)
    assert due == (start + timedelta(minutes=15)).astimezone(UTC)


def test_cancel_and_reschedule_do_not_ask_for_feedback(
    client: TestClient, auth_header, feedback_settings
):
    _seed_template()
    patient = _patient(client, auth_header, "Move Feedback", "9100000220")
    start = datetime(2027, 7, 1, 14, 0, tzinfo=IST)
    created = _book(client, auth_header, patient["id"], start)
    appointment_id = created.json()["id"]
    assert _rows() == []

    new_start = start + timedelta(days=2)
    moved = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={
            "start_time": new_start.isoformat(),
            "end_time": (new_start + timedelta(minutes=30)).isoformat(),
        },
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["feedback"] is None
    assert _rows() == []

    cancelled = client.post(f"/api/appointments/{appointment_id}/cancel", headers=auth_header)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["feedback"] is None
    process_due_feedback()
    assert _messages(patient["id"]) == []


def test_static_feedback_button_sends_the_first_name_only(
    client: TestClient, auth_header, feedback_settings, monkeypatch
):
    _seed_template(url="https://drjyotsna-enthospital.com/")
    monkeypatch.setattr(feedback_settings, "whatsapp_appointment_feedback_template_name", "appointment_feedback")
    monkeypatch.setattr(feedback_settings, "whatsapp_feedback_delivery", "live")
    fake = FakeWhatsApp()
    monkeypatch.setattr(MetaWhatsAppService, "send_template", lambda self, **kwargs: fake.send_template(**kwargs))
    patient = _patient(client, auth_header, "Rachel Fernandes", "9100000221")
    created = _book(client, auth_header, patient["id"], datetime(2027, 7, 2, 12, 45, tzinfo=IST))
    assert created.status_code == 201, created.text
    completed = client.patch(
        f"/api/appointments/{created.json()['id']}",
        headers=auth_header,
        json={"status": "completed"},
    )
    assert completed.status_code == 200, completed.text
    assert len(fake.calls) == 1
    assert fake.calls[0]["template_name"] == "appointment_feedback"
    components = fake.calls[0]["components"]
    assert [item["type"] for item in components] == ["body"]
    assert components[0]["parameters"][0]["text"] == "Rachel"


CLINIC_BODY = (
    "Hello {{1}}, thank you for visiting Dr. Jyotsna Jagtap ENT Hospital & Rhinoplasty Center.\n\n"
    "We value your feedback and would appreciate a few moments of your time to share your experience.\n\n"
    "Please tap the button below to submit your feedback."
)


def test_mark_completed_sends_the_approved_feedback_template_once(
    client: TestClient, auth_header, feedback_settings, monkeypatch
):
    import hashlib
    import hmac
    import json

    _seed_template(
        name="appointment_feedback_request",
        body=CLINIC_BODY,
        url="https://drjyotsna-enthospital.com/",
    )
    monkeypatch.setattr(feedback_settings, "whatsapp_appointment_feedback_template_name", "appointment_feedback_request")
    monkeypatch.setattr(feedback_settings, "whatsapp_feedback_delivery", "live")
    monkeypatch.setattr(feedback_settings, "whatsapp_feedback_delay_hours", 2)
    monkeypatch.setattr(feedback_settings, "whatsapp_test_recipients", "9100000222")
    fake = FakeWhatsApp()
    monkeypatch.setattr(MetaWhatsAppService, "send_template", lambda self, **kwargs: fake.send_template(**kwargs))

    patient = _patient(client, auth_header, "Rachel Fernandes", "9100000222")
    start = datetime(2027, 8, 1, 11, 0, tzinfo=IST)
    created = _book(client, auth_header, patient["id"], start)
    assert created.status_code == 201, created.text
    assert created.json()["feedback"] is None
    assert fake.calls == []

    appointment_id = created.json()["id"]
    completed = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"status": "completed"},
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "completed"
    notice = completed.json()["feedback"]
    assert notice["status"] == "Sent"
    assert notice["whatsapp_message_id"] == "wamid.feedback.fake"
    assert len(fake.calls) == 1
    call = fake.calls[0]
    assert call["template_name"] == "appointment_feedback_request"
    assert call["to_e164"] == patient["phone_number"]
    assert [item["type"] for item in call["components"]] == ["body"]
    assert call["components"][0]["parameters"][0]["text"] == "Rachel"
    message = _messages(patient["id"])[0]
    assert "Rachel" in message.content
    assert "Fernandes" not in message.content
    assert "Dr. Jyotsna Jagtap ENT Hospital & Rhinoplasty Center" in message.content
    assert SECRET_NOTE not in message.content

    again = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"status": "completed", "notes": "Checked out"},
    )
    assert again.status_code == 200, again.text
    assert len(fake.calls) == 1
    assert len(_rows()) == 1
    process_due_feedback()
    assert len(fake.calls) == 1

    missed = _patient(client, auth_header, "No Show Patient", "9100000224")
    missed_visit = _book(client, auth_header, missed["id"], start + timedelta(hours=1))
    assert missed_visit.status_code == 201, missed_visit.text
    no_show = client.patch(
        f"/api/appointments/{missed_visit.json()['id']}",
        headers=auth_header,
        json={"status": "no_show"},
    )
    assert no_show.status_code == 200, no_show.text
    assert no_show.json()["feedback"] is None
    cancelled = _book(
        client,
        auth_header,
        patient["id"],
        start + timedelta(hours=3),
        status="cancelled",
    )
    assert cancelled.status_code == 201, cancelled.text
    assert cancelled.json()["feedback"] is None
    assert len(fake.calls) == 1
    assert _messages(missed["id"]) == []

    blocked = _patient(client, auth_header, "Other Patient", "9100000223")
    blocked_visit = _book(client, auth_header, blocked["id"], datetime(2027, 8, 1, 18, 30, tzinfo=IST))
    blocked_done = client.patch(
        f"/api/appointments/{blocked_visit.json()['id']}",
        headers=auth_header,
        json={"status": "completed"},
    )
    assert blocked_done.status_code == 200, blocked_done.text
    assert blocked_done.json()["feedback"]["status"] == "Suppressed"
    assert "test number" in blocked_done.json()["feedback"]["error_message"]
    assert blocked_done.json()["feedback"]["whatsapp_message_id"] is None
    assert len(fake.calls) == 1

    payload = {
        "object": "whatsapp_business_account",
        "entry": [{
            "changes": [{
                "field": "messages",
                "value": {
                    "statuses": [{
                        "id": "wamid.feedback.fake",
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
    detail = client.get(f"/api/appointments/{appointment_id}", headers=auth_header)
    assert detail.status_code == 200, detail.text
    failed = detail.json()["feedback"]
    assert failed["status"] == "Failed"
    assert failed["whatsapp_message_id"] == "wamid.feedback.fake"
    assert "undeliverable" in (failed["error_message"] or "").lower()
    assert detail.json()["status"] == "completed"
    assert len(fake.calls) == 1
