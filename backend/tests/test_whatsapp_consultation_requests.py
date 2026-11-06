"""WhatsApp booking intent opens one consultation request. It does not book a visit."""

import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.models.appointment import Appointment
from app.models.appointment_reminder import AppointmentReminder
from app.models.consultation_request import ConsultationRequest
from app.models.message import Message
from app.models.patient import Patient, PatientConsentEvent, PatientOptIn
from app.services.consultations.consultation_service import (
    CLOSED_REQUEST_STATUSES,
    OPEN_REQUEST_STATUSES,
    finished_request_status,
)
from app.services.faq.flow import HANDOFF_TEXT, plan_turn
from app.services.faq.matching import decide
from tests.test_faq_flow import APPROVED, _approve_answered, _payload, _record_sends, _signed


BOOKING = "Please book me tomorrow at 3 pm"
BOOKING_AGAIN = "Can you schedule me on Friday at 4 pm"


def test_booking_phrases_are_appointment_requests_and_keep_the_handoff():
    for text in (
        "book me",
        "Please schedule me",
        "Can I get an appointment tomorrow",
        "tomorrow I would like to come in",
        "I can come at 3 pm",
        "I need an appointment on Monday",
        BOOKING,
    ):
        match = decide(text, None, APPROVED)
        assert match.kind == "handoff", text
        assert match.reason == "appointment_request", text
        plan = plan_turn(text, None, APPROVED)
        assert plan.attention_reason == "appointment_request", text
        assert plan.set_status == "pending_human", text
        assert plan.parts[0].body == HANDOFF_TEXT, text


def test_talk_to_the_clinic_is_not_an_appointment_request():
    for text, selection in (
        ("please talk to the clinic about my case", None),
        ("Talk to the clinic", "action:talk"),
        ("please talk to the clinic about an appointment tomorrow", None),
        ("I want to speak with a real person", None),
    ):
        match = decide(text, selection, APPROVED)
        assert match.reason == "human_requested", text
        plan = plan_turn(text, selection, APPROVED)
        assert plan.attention_reason == "human_requested", text
        assert plan.parts[0].body == HANDOFF_TEXT

    faq = decide("What is rhinoplasty?", None, APPROVED)
    assert faq.kind == "faq"
    assert faq.reason != "appointment_request"

    emergency = decide("I can't breathe, please book me", None, APPROVED)
    assert emergency.kind == "emergency"
    assert emergency.reason == "emergency"


def test_open_and_finished_request_statuses_are_distinct():
    assert OPEN_REQUEST_STATUSES == {"new", "contacted"}
    assert CLOSED_REQUEST_STATUSES == {"scheduled", "declined", "withdrawn"}
    assert finished_request_status("scheduled")
    assert finished_request_status("declined")
    assert finished_request_status("withdrawn")
    assert not finished_request_status("new")
    assert not finished_request_status("contacted")


def test_booking_links_an_existing_patient_without_consent_or_a_visit(
    client: TestClient, auth_header, monkeypatch
):
    patient = _patient(client, auth_header, "Meera Shah", "+14155552680", email="meera@example.com")
    sent = _record_sends(monkeypatch)
    _forbid_booking_side_effects(monkeypatch)
    with SessionLocal() as db:
        consent_events = db.query(PatientConsentEvent).count()
        opt_ins = db.query(PatientOptIn).count()

    raw = _payload("14155552680", "wamid.book.linked", BOOKING)
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert sent == [{"to_e164": "+14155552680", "body": HANDOFF_TEXT}]

    with SessionLocal() as db:
        assert db.query(Patient).count() == 1
        stored = db.get(Patient, patient["id"])
        assert stored is not None
        assert stored.name == "Meera Shah"
        assert stored.email == "meera@example.com"
        opt_in = db.query(PatientOptIn).filter(PatientOptIn.patient_id == patient["id"]).one()
        assert opt_in.opted_in is True
        assert opt_in.opted_out_at is None
        assert db.query(PatientConsentEvent).count() == consent_events
        assert db.query(PatientOptIn).count() == opt_ins
        _assert_no_visit(db)
        [request] = db.query(ConsultationRequest).all()
        assert request.patient_id == patient["id"]
        assert request.conversation_id is not None
        assert request.name == "Meera Shah"
        assert request.phone_number == "+14155552680"
        assert request.email == "meera@example.com"
        assert request.source == "whatsapp"
        assert request.status == "new"
        assert request.concern == BOOKING
        assert request.preferred_timing == "tomorrow 3 pm"
        assert request.appointment_id is None
        assert request.service is None
        assert db.query(Message).count() == 2

    overview = client.get("/api/conversations/overview", headers=auth_header).json()
    assert overview["needs_attention"] == 1
    assert overview["attention_items"][0]["reason"] == "appointment_request"
    assert overview["attention_items"][0]["reason_label"] == "Appointment request"


def test_booking_from_an_unknown_number_links_the_new_contact_only(
    client: TestClient, auth_header, monkeypatch
):
    sent = _record_sends(monkeypatch)
    raw = _named_payload("14155552681", "wamid.book.new", BOOKING, "Asha New")
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert sent[0]["body"] == HANDOFF_TEXT
    assert len(sent) == 1

    with SessionLocal() as db:
        [patient] = db.query(Patient).all()
        assert patient.name == "Asha New"
        assert patient.phone_number == "+14155552681"
        assert patient.source == "whatsapp"
        assert patient.is_primary_contact is True
        assert db.query(PatientOptIn).count() == 0
        assert db.query(PatientConsentEvent).count() == 0
        _assert_no_visit(db)
        [request] = db.query(ConsultationRequest).all()
        assert request.patient_id == patient.id
        assert request.conversation_id is not None
        assert request.name == "Asha New"
        assert request.phone_number == "+14155552681"
        assert request.email is None
        assert request.source == "whatsapp"
        assert request.status == "new"
        assert request.appointment_id is None


def test_booking_does_not_guess_a_household_member_without_a_primary_contact(
    client: TestClient, monkeypatch
):
    with SessionLocal() as db:
        for name in ("Legacy One", "Legacy Two"):
            db.add(Patient(name=name, phone_number="+14155552682", is_primary_contact=False, source="import"))
        db.commit()
    _record_sends(monkeypatch)
    raw = _named_payload("14155552682", "wamid.book.household", "schedule me", "Writer")
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200

    with SessionLocal() as db:
        people = db.query(Patient).filter(Patient.phone_number == "+14155552682").all()
        assert len(people) == 3
        legacy = [person for person in people if person.source == "import"]
        assert {person.name for person in legacy} == {"Legacy One", "Legacy Two"}
        assert all(person.is_primary_contact is False for person in legacy)
        [writer] = [person for person in people if person.source == "whatsapp"]
        assert writer.name == "Writer"
        assert writer.is_primary_contact is True
        [request] = db.query(ConsultationRequest).all()
        assert request.patient_id == writer.id
        assert request.patient_id not in {person.id for person in legacy}
        assert request.name == "Writer"
        _assert_no_visit(db)


def test_duplicate_webhook_delivery_creates_one_request(client: TestClient, monkeypatch):
    sent = _record_sends(monkeypatch)
    raw = _payload("14155552683", "wamid.book.dup", BOOKING)
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert len(sent) == 1
    assert sent[0]["body"] == HANDOFF_TEXT

    with SessionLocal() as db:
        assert db.query(ConsultationRequest).count() == 1
        assert db.query(Message).filter(Message.whatsapp_message_id == "wamid.book.dup").count() == 1
        assert db.query(Message).filter(Message.direction == "outbound").count() == 1
        _assert_no_visit(db)


def test_a_second_booking_message_does_not_open_another_request(client: TestClient, auth_header, monkeypatch):
    sent = _record_sends(monkeypatch)
    _post(client, "14155552684", "wamid.book.first", BOOKING)
    _post(client, "14155552684", "wamid.book.second", BOOKING_AGAIN)
    assert len(sent) == 1

    with SessionLocal() as db:
        [request] = db.query(ConsultationRequest).all()
        assert request.concern == BOOKING
        assert request.status == "new"
        conversation_id = request.conversation_id
        request_id = request.id
    detail = client.get(f"/api/conversations/{conversation_id}", headers=auth_header).json()
    assert detail["status"] == "pending_human"
    assert [match["match_reason"] for match in detail["faq_matches"]] == ["appointment_request"]

    resolved = client.post(f"/api/conversations/{conversation_id}/resolve", headers=auth_header)
    assert resolved.status_code == 200, resolved.text
    _post(client, "14155552684", "wamid.book.third", "book me on Saturday at 11 am")
    assert len(sent) == 2
    with SessionLocal() as db:
        rows = db.query(ConsultationRequest).all()
        assert len(rows) == 1
        assert rows[0].id == request_id
        assert rows[0].concern == BOOKING
        assert rows[0].status == "new"


@pytest.mark.parametrize("status", ["contacted", "scheduled", "declined", "withdrawn"])
def test_finished_requests_can_be_followed_by_a_new_one_and_open_ones_cannot(
    client: TestClient, auth_header, monkeypatch, status: str
):
    _record_sends(monkeypatch)
    _post(client, "14155552685", f"wamid.book.{status}.1", BOOKING)
    with SessionLocal() as db:
        first = db.query(ConsultationRequest).one()
        conversation_id = first.conversation_id
        first_id = first.id
    assert client.post(f"/api/conversations/{conversation_id}/resolve", headers=auth_header).status_code == 200
    patched = client.patch(
        f"/api/consultation-requests/{first_id}",
        headers=auth_header,
        json={"status": status},
    )
    assert patched.status_code == 200, patched.text

    _post(client, "14155552685", f"wamid.book.{status}.2", BOOKING_AGAIN)
    with SessionLocal() as db:
        rows = db.query(ConsultationRequest).order_by(ConsultationRequest.created_at.asc()).all()
        assert rows[0].id == first_id
        assert rows[0].status == status
        assert rows[0].appointment_id is None
        _assert_no_visit(db)
        if status in OPEN_REQUEST_STATUSES:
            assert len(rows) == 1
        else:
            assert finished_request_status(status)
            assert len(rows) == 2
            assert rows[1].status == "new"
            assert rows[1].source == "whatsapp"
            assert rows[1].concern == BOOKING_AGAIN
            assert rows[1].preferred_timing == "friday 4 pm"
            assert rows[1].conversation_id == conversation_id
            assert rows[1].patient_id == rows[0].patient_id
            assert rows[1].appointment_id is None


def test_menu_booking_collects_details_and_does_not_create_a_visit(client: TestClient, monkeypatch):
    from app.models.conversation import Conversation

    sent = _record_sends(monkeypatch)
    _forbid_booking_side_effects(monkeypatch)
    phone = "14155552690"

    def post(message_id: str, text: str, interactive: dict | None = None) -> None:
        raw = _payload(phone, message_id, text, interactive)
        assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200

    post(
        "wamid.menu.book",
        "",
        {"type": "list_reply", "list_reply": {"id": "action:book", "title": "Book Consultation"}},
    )
    assert "concern" in sent[-1]["body"].lower()
    with SessionLocal() as db:
        assert db.query(ConsultationRequest).count() == 0
        assert db.query(Appointment).count() == 0

    post("wamid.menu.concern", "Blocked ear since Monday")
    assert "day and time" in sent[-1]["body"].lower()
    with SessionLocal() as db:
        assert db.query(ConsultationRequest).count() == 0

    post("wamid.menu.time", "Friday after 4 pm")
    assert "not a confirmed appointment" in sent[-1]["body"]
    with SessionLocal() as db:
        [request] = db.query(ConsultationRequest).all()
        assert request.concern == "Blocked ear since Monday"
        assert request.preferred_timing == "Friday after 4 pm"
        assert request.status == "new"
        assert request.source == "whatsapp"
        assert request.appointment_id is None
        assert request.name == "Rachy"
        _assert_no_visit(db)
        conversation = db.query(Conversation).one()
        assert conversation.status == "pending_human"
        assert conversation.attention_reason == "appointment_request"
        assert conversation.booking_step is None
        assert conversation.booking_concern is None


def test_talk_faq_and_stop_do_not_create_a_consultation_request(client: TestClient, auth_header, monkeypatch):
    _approve_answered(client, auth_header)
    sent = _record_sends(monkeypatch)

    faq = _payload("14155552686", "wamid.keep.faq", "What is rhinoplasty?")
    assert client.post("/api/webhooks/whatsapp", content=faq, headers=_signed(faq)).status_code == 200
    assert any(message["body"].startswith("Rhinoplasty is surgery to change the shape") for message in sent)

    talk = _payload(
        "14155552687",
        "wamid.keep.talk",
        "",
        {"type": "button_reply", "button_reply": {"id": "action:talk", "title": "Talk to the clinic"}},
    )
    assert client.post("/api/webhooks/whatsapp", content=talk, headers=_signed(talk)).status_code == 200
    assert sent[-1]["body"] == HANDOFF_TEXT

    stop = _payload("14155552688", "wamid.keep.stop", "STOP")
    assert client.post("/api/webhooks/whatsapp", content=stop, headers=_signed(stop)).status_code == 200
    assert "opted out" in sent[-1]["body"].lower()
    patients = client.get("/api/patients", headers=auth_header).json()["items"]
    stopped = next(item for item in patients if item["phone_number"] == "+14155552688")
    assert stopped["whatsapp_opt_in"] is False

    rejected = client.post(
        "/api/webhooks/whatsapp",
        content=_payload("14155552689", "wamid.keep.bad", BOOKING),
        headers={"X-Hub-Signature-256": "sha256=deadbeef"},
    )
    assert rejected.status_code == 403

    with SessionLocal() as db:
        assert db.query(ConsultationRequest).count() == 0
        _assert_no_visit(db)
        stopped_patient = db.query(Patient).filter(Patient.phone_number == "+14155552688").one()
        opt_in = db.query(PatientOptIn).filter(PatientOptIn.patient_id == stopped_patient.id).one()
        assert opt_in.opted_in is False
        assert opt_in.opted_out_at is not None


def _patient(client: TestClient, headers: dict[str, str], name: str, phone: str, email: str | None = None) -> dict:
    body = {"name": name, "phone_number": phone, "opt_in": True, "consent_source": "Front desk"}
    if email:
        body["email"] = email
    response = client.post("/api/patients", headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def _post(client: TestClient, phone: str, message_id: str, text: str) -> None:
    raw = _payload(phone, message_id, text)
    response = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert response.status_code == 200, response.text


def _named_payload(phone: str, message_id: str, text: str, name: str) -> bytes:
    import json

    body = json.loads(_payload(phone, message_id, text))
    body["entry"][0]["changes"][0]["value"]["contacts"][0]["profile"]["name"] = name
    return json.dumps(body).encode()


def _forbid_booking_side_effects(monkeypatch) -> None:
    def forbidden(*_args, **_kwargs):
        raise AssertionError("A consultation request must not create an appointment or arm a reminder.")

    monkeypatch.setattr("app.services.appointments.appointment_service.create_appointment", forbidden)
    monkeypatch.setattr("app.services.appointments.reminder_service.ensure_reminders", forbidden)


def _assert_no_visit(db) -> None:
    assert db.query(Appointment).count() == 0
    assert db.query(AppointmentReminder).count() == 0
