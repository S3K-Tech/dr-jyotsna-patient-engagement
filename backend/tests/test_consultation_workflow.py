"""Staff manage a consultation request through to a booked visit.

Booking reuses appointment creation. Lifecycle notices stay in dry-run, and no test
in this file contacts Meta or WhatsApp.
"""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.appointment import Appointment
from app.models.appointment_notification import AppointmentNotification
from app.models.consultation_request import ConsultationRequest
from app.models.enums import TemplateStatus
from app.models.message import Message
from app.models.patient import Patient, PatientOptIn
from app.models.whatsapp import WhatsAppTemplate
from app.services.appointments.appointment_service import AppointmentError
from app.services.whatsapp.meta_whatsapp_service import MetaWhatsAppService
from tests.test_consultation_requests import _patient, _request, _staff_header
from tests.test_faq_flow import _payload, _record_sends, _signed

IST = ZoneInfo("Asia/Kolkata")
BOOKING = "Please book me tomorrow at 3 pm"


def _insert_request(name: str, phone: str, concern: str = "Needs a visit") -> str:
    with SessionLocal() as db:
        row = ConsultationRequest(
            name=name,
            phone_number=phone,
            concern=concern,
            preferred_timing="Friday afternoon",
            source="staff",
            status="new",
            notes="",
        )
        db.add(row)
        db.commit()
        return row.id


def _book(client: TestClient, headers: dict[str, str], patient_id: str, request_id: str, start: datetime):
    return client.post(
        "/api/appointments",
        headers=headers,
        json={
            "patient_id": patient_id,
            "appointment_type": "ent_consultation",
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(minutes=30)).isoformat(),
            "notes": "From the consultation request",
            "consultation_request_id": request_id,
        },
    )


def _seed_booked_template() -> None:
    with SessionLocal() as db:
        row = (
            db.query(WhatsAppTemplate)
            .filter(WhatsAppTemplate.name == "appointment_booked", WhatsAppTemplate.language == "en")
            .one_or_none()
        )
        if row is None:
            row = WhatsAppTemplate(name="appointment_booked", language="en")
            db.add(row)
        text = "Hello {{1}}. Your visit is on {{2}} at {{3}} with {{4}}. {{5}}"
        row.category = "UTILITY"
        row.status = TemplateStatus.approved.value
        row.meta_template_id = "meta-appointment_booked"
        row.components = [{"type": "BODY", "text": text}]
        row.body_preview = text
        db.commit()


def _dry_run(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "whatsapp_appointment_booked_template_name", "appointment_booked")
    monkeypatch.setattr(settings, "whatsapp_appointment_lifecycle_template_language", "en")
    monkeypatch.setattr(settings, "whatsapp_lifecycle_delivery", "dry_run")
    monkeypatch.setattr(settings, "clinic_display_name", "Dr. Jyotsna Jagtap ENT Hospital")
    monkeypatch.setattr(settings, "clinic_visit_instructions", "Arrive 10 minutes early.")
    monkeypatch.setattr(settings, "clinic_contact_phone", "+91 20 0000 0000")

    def tripwire(self, payload):
        raise AssertionError(f"dry run tried to reach WhatsApp with {payload.get('type')}")

    monkeypatch.setattr(MetaWhatsAppService, "_send", tripwire)


def test_staff_can_edit_concern_timing_and_notes(client: TestClient, auth_header):
    created = _request(client, auth_header, concern="Blocked nose", preferred_timing="Mornings", notes="First note")
    assert created.status_code == 201, created.text
    request_id = created.json()["id"]

    saved = client.patch(
        f"/api/consultation-requests/{request_id}",
        headers=auth_header,
        json={
            "name": "Asha Patil",
            "phone_number": "9876543210",
            "concern": "Sinus pressure after a cold",
            "preferred_timing": "Saturday afternoon",
            "source": "website",
            "notes": "Asked for a call after 5",
        },
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["concern"] == "Sinus pressure after a cold"
    assert body["preferred_timing"] == "Saturday afternoon"
    assert body["notes"] == "Asked for a call after 5"
    assert body["source"] == "website"
    assert body["status"] == "new"
    assert body["patient_id"] is None
    assert body["updated_at"] >= body["created_at"]

    with SessionLocal() as db:
        assert db.query(Appointment).count() == 0
        assert db.query(Message).count() == 0
        assert db.query(Patient).count() == 0


def test_invalid_status_transitions_are_rejected(client: TestClient, auth_header):
    created = _request(client, auth_header, concern="Would like a first conversation")
    request_id = created.json()["id"]
    declined = client.patch(
        f"/api/consultation-requests/{request_id}",
        headers=auth_header,
        json={"status": "declined"},
    )
    assert declined.status_code == 200, declined.text
    backwards = client.patch(
        f"/api/consultation-requests/{request_id}",
        headers=auth_header,
        json={"status": "contacted"},
    )
    assert backwards.status_code == 409
    assert backwards.json()["detail"] == "That status change is not allowed."
    assert client.get(f"/api/consultation-requests/{request_id}", headers=auth_header).json()["status"] == "declined"

    withdrawn = client.patch(
        f"/api/consultation-requests/{request_id}",
        headers=auth_header,
        json={"status": "withdrawn"},
    )
    assert withdrawn.status_code == 200, withdrawn.text
    reopened = client.patch(
        f"/api/consultation-requests/{request_id}",
        headers=auth_header,
        json={"status": "new"},
    )
    assert reopened.status_code == 409
    assert client.get(f"/api/consultation-requests/{request_id}", headers=auth_header).json()["status"] == "withdrawn"


def test_linking_a_patient_adopts_the_chart_and_keeps_the_request(client: TestClient, auth_header):
    patient = _patient(client, auth_header, "Meera Shah", "9876543291", email="meera@example.com")
    request_id = _insert_request("Caller", "+919111111111", concern="Nose block")
    linked = client.patch(
        f"/api/consultation-requests/{request_id}",
        headers=auth_header,
        json={"patient_id": patient["id"]},
    )
    assert linked.status_code == 200, linked.text
    body = linked.json()
    assert body["id"] == request_id
    assert body["patient_id"] == patient["id"]
    assert body["name"] == "Meera Shah"
    assert body["phone_number"] == patient["phone_number"]
    assert body["concern"] == "Nose block"
    assert body["preferred_timing"] == "Friday afternoon"
    with SessionLocal() as db:
        assert db.query(Patient).count() == 1
        opt_in = db.query(PatientOptIn).filter(PatientOptIn.patient_id == patient["id"]).one()
        assert opt_in.opted_in is True


def test_creating_a_patient_from_a_request_does_not_grant_consent(client: TestClient):
    headers = _staff_header(client)
    created = _request(client, headers, name="Nita Rao", phone_number="9876543292", concern="Ear pain")
    assert created.status_code == 201, created.text
    request_id = created.json()["id"]
    made = client.post(
        f"/api/consultation-requests/{request_id}/patient",
        headers=headers,
        json={"opt_in": True, "confirm_shared_phone": False},
    )
    assert made.status_code == 200, made.text
    body = made.json()
    assert body["id"] == request_id
    assert body["patient_id"]
    assert body["concern"] == "Ear pain"
    patient_id = body["patient_id"]

    again = client.post(f"/api/consultation-requests/{request_id}/patient", headers=headers, json={})
    assert again.status_code == 200, again.text
    assert again.json()["patient_id"] == patient_id

    with SessionLocal() as db:
        assert db.query(Patient).count() == 1
        assert db.query(PatientOptIn).count() == 0
        assert db.query(ConsultationRequest).count() == 1

    renamed = client.patch(
        f"/api/patients/{patient_id}",
        headers=headers,
        json={"name": "Someone Else"},
    )
    assert renamed.status_code == 403
    with SessionLocal() as db:
        assert db.get(Patient, patient_id).name == "Nita Rao"


def test_a_second_request_reuses_the_same_patient(client: TestClient, auth_header):
    first = _request(client, auth_header, name="Nita Rao", phone_number="9876543293", concern="First visit")
    second = _request(client, auth_header, name="Nita Rao", phone_number="9876543293", concern="Second question")
    assert first.status_code == 201 and second.status_code == 201
    made = client.post(f"/api/consultation-requests/{first.json()['id']}/patient", headers=auth_header, json={})
    assert made.status_code == 200, made.text
    reused = client.post(f"/api/consultation-requests/{second.json()['id']}/patient", headers=auth_header, json={})
    assert reused.status_code == 200, reused.text
    assert reused.json()["patient_id"] == made.json()["patient_id"]
    assert reused.json()["concern"] == "Second question"
    assert first.json()["id"] != second.json()["id"]
    with SessionLocal() as db:
        assert db.query(Patient).count() == 1
        assert db.query(PatientOptIn).count() == 0
        assert db.query(ConsultationRequest).count() == 2


def test_duplicate_patient_is_linked_instead_of_created(client: TestClient, auth_header):
    patient = _patient(client, auth_header, "Nita Rao", "9876543294")
    request_id = _insert_request("Nita Rao", patient["phone_number"], concern="Keep this concern")
    made = client.post(f"/api/consultation-requests/{request_id}/patient", headers=auth_header, json={})
    assert made.status_code == 200, made.text
    assert made.json()["patient_id"] == patient["id"]
    assert made.json()["id"] == request_id
    assert made.json()["concern"] == "Keep this concern"
    with SessionLocal() as db:
        assert db.query(Patient).count() == 1
        opt_in = db.query(PatientOptIn).one()
        assert opt_in.opted_in is True
        assert opt_in.opted_out_at is None


def test_shared_phone_needs_confirmation_and_does_not_replace_the_contact(client: TestClient, auth_header):
    contact = _patient(client, auth_header, "Ravi Deshmukh", "9876543295")
    request_id = _insert_request("Anita Joshi", contact["phone_number"], concern="Different person")
    refused = client.post(f"/api/consultation-requests/{request_id}/patient", headers=auth_header, json={})
    assert refused.status_code == 409, refused.text
    detail = refused.json()["detail"]
    assert detail["code"] == "shared_phone"
    with SessionLocal() as db:
        assert db.query(Patient).count() == 1
        assert db.get(ConsultationRequest, request_id).patient_id is None

    made = client.post(
        f"/api/consultation-requests/{request_id}/patient",
        headers=auth_header,
        json={"confirm_shared_phone": True},
    )
    assert made.status_code == 200, made.text
    assert made.json()["patient_id"] != contact["id"]
    assert made.json()["concern"] == "Different person"
    with SessionLocal() as db:
        people = db.query(Patient).all()
        assert len(people) == 2
        anita = db.get(Patient, made.json()["patient_id"])
        ravi = db.get(Patient, contact["id"])
        assert anita.name == "Anita Joshi"
        assert anita.is_primary_contact is False
        assert ravi.is_primary_contact is True
        assert db.query(PatientOptIn).filter(PatientOptIn.patient_id == anita.id).count() == 0


def test_filters_search_a_page_instead_of_every_row(client: TestClient, auth_header):
    kept = _request(client, auth_header, name="Searchable Asha", phone_number="9876543296", concern="Nose")
    other = _request(client, auth_header, name="Other Person", phone_number="9876543297", concern="Ear")
    assert kept.status_code == 201 and other.status_code == 201
    contacted = client.patch(
        f"/api/consultation-requests/{other.json()['id']}",
        headers=auth_header,
        json={"status": "contacted"},
    )
    assert contacted.status_code == 200, contacted.text
    declined = _request(client, auth_header, name="Closed Case", phone_number="9876543298", concern="No visit")
    client.patch(
        f"/api/consultation-requests/{declined.json()['id']}",
        headers=auth_header,
        json={"status": "declined"},
    )
    withdrawn = _request(client, auth_header, name="Left Case", phone_number="9876543299", concern="Changed mind")
    client.patch(
        f"/api/consultation-requests/{withdrawn.json()['id']}",
        headers=auth_header,
        json={"status": "withdrawn"},
    )

    by_name = client.get("/api/consultation-requests?search=Searchable&limit=50", headers=auth_header)
    assert by_name.status_code == 200, by_name.text
    assert [item["id"] for item in by_name.json()["items"]] == [kept.json()["id"]]
    assert by_name.json()["total"] == 1

    by_phone = client.get("/api/consultation-requests?search=9876543296", headers=auth_header)
    assert [item["id"] for item in by_phone.json()["items"]] == [kept.json()["id"]]

    uncontacted = client.get("/api/consultation-requests?view=uncontacted", headers=auth_header)
    assert {item["status"] for item in uncontacted.json()["items"]} == {"new"}
    assert kept.json()["id"] in {item["id"] for item in uncontacted.json()["items"]}
    assert other.json()["id"] not in {item["id"] for item in uncontacted.json()["items"]}

    closed = client.get("/api/consultation-requests?view=closed&limit=10", headers=auth_header)
    assert closed.json()["total"] == 2
    assert {item["status"] for item in closed.json()["items"]} == {"declined", "withdrawn"}

    scheduled = client.patch(
        f"/api/consultation-requests/{kept.json()['id']}",
        headers=auth_header,
        json={"status": "scheduled"},
    )
    assert scheduled.status_code == 200, scheduled.text
    only_scheduled = client.get("/api/consultation-requests?view=scheduled", headers=auth_header)
    assert [item["id"] for item in only_scheduled.json()["items"]] == [kept.json()["id"]]

    with SessionLocal() as db:
        row = db.get(ConsultationRequest, other.json()["id"])
        row.created_at = datetime(2020, 1, 15, 4, 0, tzinfo=UTC)
        db.commit()
    on_day = client.get("/api/consultation-requests?created_on=2020-01-15", headers=auth_header)
    assert [item["id"] for item in on_day.json()["items"]] == [other.json()["id"]]
    assert client.get("/api/consultation-requests?created_on=2020-01-14", headers=auth_header).json()["total"] == 0

    page = client.get("/api/consultation-requests?limit=1&offset=0", headers=auth_header)
    assert page.status_code == 200, page.text
    assert len(page.json()["items"]) == 1
    assert page.json()["total"] == 4
    nxt = client.get("/api/consultation-requests?limit=1&offset=1", headers=auth_header)
    assert nxt.json()["items"][0]["id"] != page.json()["items"][0]["id"]

    anonymous = client.get("/api/consultation-requests?search=Asha&view=uncontacted")
    assert anonymous.status_code == 401
    assert client.post(f"/api/consultation-requests/{kept.json()['id']}/patient", json={}).status_code == 401


def test_booking_from_a_request_links_one_visit_and_dry_runs_the_notice(client: TestClient, auth_header, monkeypatch):
    _dry_run(monkeypatch)
    _seed_booked_template()
    patient = _patient(client, auth_header, "Booked Patient", "9876543280")
    created = _request(
        client,
        auth_header,
        patient_id=patient["id"],
        phone_number="9876543280",
        concern="Would like an ENT consultation",
        preferred_timing="Next Tuesday morning",
        source="whatsapp",
        status="contacted",
    )
    assert created.status_code == 201, created.text
    request_id = created.json()["id"]
    start = datetime(2027, 4, 6, 11, 0, tzinfo=IST)

    refused = client.post(
        "/api/appointments",
        headers=auth_header,
        json={
            "patient_id": patient["id"],
            "appointment_type": "ent_consultation",
            "start_time": start.isoformat(),
            "end_time": start.isoformat(),
            "consultation_request_id": request_id,
        },
    )
    assert refused.status_code == 400, refused.text
    assert client.get(f"/api/consultation-requests/{request_id}", headers=auth_header).json()["status"] == "contacted"

    other = _patient(client, auth_header, "Slot Holder", "9876543281")
    holder = _book(client, auth_header, other["id"], request_id, start)
    assert holder.status_code == 409, holder.text
    overlap = client.post(
        "/api/appointments",
        headers=auth_header,
        json={
            "patient_id": other["id"],
            "appointment_type": "ent_consultation",
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(minutes=30)).isoformat(),
        },
    )
    assert overlap.status_code == 201, overlap.text
    conflict = _book(client, auth_header, patient["id"], request_id, start + timedelta(minutes=15))
    assert conflict.status_code == 409, conflict.text
    stored = client.get(f"/api/consultation-requests/{request_id}", headers=auth_header).json()
    assert stored["status"] == "contacted"
    assert stored["appointment_id"] is None

    booked = _book(client, auth_header, patient["id"], request_id, start + timedelta(hours=3))
    assert booked.status_code == 201, booked.text
    notice = booked.json()["notifications"]
    assert [item["event"] for item in notice] == ["booked"]
    assert notice[0]["status"] == "Sent"
    assert notice[0]["whatsapp_message_id"].startswith("dry-run:")

    linked = client.get(f"/api/consultation-requests/{request_id}", headers=auth_header).json()
    assert linked["status"] == "scheduled"
    assert linked["appointment_id"] == booked.json()["id"]
    assert linked["patient_id"] == patient["id"]
    assert linked["concern"] == "Would like an ENT consultation"
    assert linked["preferred_timing"] == "Next Tuesday morning"
    assert linked["source"] == "whatsapp"

    duplicate = _book(client, auth_header, patient["id"], request_id, start + timedelta(days=1))
    assert duplicate.status_code == 409, duplicate.text
    cleared = client.patch(
        f"/api/consultation-requests/{request_id}",
        headers=auth_header,
        json={"appointment_id": None},
    )
    assert cleared.status_code == 409, cleared.text

    with SessionLocal() as db:
        assert db.query(Appointment).count() == 2
        assert db.query(ConsultationRequest).count() == 1
        notices = (
            db.query(AppointmentNotification)
            .filter(AppointmentNotification.appointment_id == booked.json()["id"])
            .all()
        )
        assert len(notices) == 1
        assert notices[0].event == "booked"
        messages = db.query(Message).filter(Message.patient_id == patient["id"]).all()
        assert len(messages) == 1
        assert messages[0].whatsapp_message_id.startswith("dry-run:")


def test_a_failed_booking_does_not_mark_the_request_scheduled(client: TestClient, auth_header, monkeypatch):
    patient = _patient(client, auth_header, "Rollback Patient", "9876543282")
    created = _request(client, auth_header, patient_id=patient["id"], phone_number="9876543282", concern="Keep me new")
    request_id = created.json()["id"]

    def explode(*_args, **_kwargs):
        raise AppointmentError("Booking failed after the request was marked.", 500)

    monkeypatch.setattr("app.services.appointments.appointment_service._queue_booked", explode)
    failed = _book(client, auth_header, patient["id"], request_id, datetime(2027, 4, 8, 11, 0, tzinfo=IST))
    assert failed.status_code == 500, failed.text
    stored = client.get(f"/api/consultation-requests/{request_id}", headers=auth_header).json()
    assert stored["status"] == "new"
    assert stored["appointment_id"] is None
    with SessionLocal() as db:
        assert db.query(Appointment).count() == 0
        assert db.query(AppointmentNotification).count() == 0
        assert db.query(Message).count() == 0


def test_a_closed_request_and_the_wrong_patient_cannot_be_booked(client: TestClient, auth_header):
    patient = _patient(client, auth_header, "Closed Patient", "9876543283")
    other = _patient(client, auth_header, "Wrong Patient", "9876543284")
    created = _request(client, auth_header, patient_id=patient["id"], phone_number="9876543283", concern="Not now")
    request_id = created.json()["id"]
    declined = client.patch(
        f"/api/consultation-requests/{request_id}",
        headers=auth_header,
        json={"status": "declined"},
    )
    assert declined.status_code == 200, declined.text
    refused = _book(client, auth_header, patient["id"], request_id, datetime(2027, 4, 9, 11, 0, tzinfo=IST))
    assert refused.status_code == 409, refused.text
    assert "closed" in refused.json()["detail"]

    fresh = _request(client, auth_header, patient_id=patient["id"], phone_number="9876543283", concern="Right chart")
    mismatch = _book(client, auth_header, other["id"], fresh.json()["id"], datetime(2027, 4, 9, 14, 0, tzinfo=IST))
    assert mismatch.status_code == 409, mismatch.text
    assert client.get(f"/api/consultation-requests/{fresh.json()['id']}", headers=auth_header).json()["status"] == "new"
    with SessionLocal() as db:
        assert db.query(Appointment).count() == 0


def test_an_opted_out_patient_is_not_sent_a_booking_notice(client: TestClient, auth_header, monkeypatch):
    _dry_run(monkeypatch)

    def tripwire(self, payload):
        raise AssertionError(f"opt-out tried to reach WhatsApp with {payload.get('type')}")

    monkeypatch.setattr(MetaWhatsAppService, "_send", tripwire)
    patient = _patient(client, auth_header, "Opted Out", "9876543285")
    stopped = client.post(f"/api/patients/{patient['id']}/opt-out", headers=auth_header)
    assert stopped.status_code == 200, stopped.text
    created = _request(client, auth_header, patient_id=patient["id"], phone_number="9876543285", concern="Still book the visit")
    booked = _book(
        client,
        auth_header,
        patient["id"],
        created.json()["id"],
        datetime(2027, 4, 10, 11, 0, tzinfo=IST),
    )
    assert booked.status_code == 201, booked.text
    assert booked.json()["notifications"][0]["status"] == "Suppressed"
    assert booked.json()["notifications"][0]["whatsapp_message_id"] is None
    linked = client.get(f"/api/consultation-requests/{created.json()['id']}", headers=auth_header).json()
    assert linked["status"] == "scheduled"
    with SessionLocal() as db:
        assert db.query(Message).count() == 0
        opt_in = db.query(PatientOptIn).filter(PatientOptIn.patient_id == patient["id"]).one()
        assert opt_in.opted_out_at is not None


def test_booking_a_whatsapp_request_does_not_duplicate_the_request_or_the_notice(
    client: TestClient, auth_header, monkeypatch
):
    _record_sends(monkeypatch)
    _dry_run(monkeypatch)
    _seed_booked_template()
    raw = _payload("14155552690", "wamid.book.workflow", BOOKING)
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200

    with SessionLocal() as db:
        request = db.query(ConsultationRequest).one()
        request_id = request.id
        patient_id = request.patient_id
        conversation_id = request.conversation_id
        concern = request.concern
        timing = request.preferred_timing
    assert concern == BOOKING
    assert timing == "tomorrow 3 pm"
    assert patient_id and conversation_id

    booked = _book(client, auth_header, patient_id, request_id, datetime(2027, 4, 13, 14, 0, tzinfo=IST))
    assert booked.status_code == 201, booked.text
    assert booked.json()["notifications"][0]["whatsapp_message_id"].startswith("dry-run:")

    again = _book(client, auth_header, patient_id, request_id, datetime(2027, 4, 14, 14, 0, tzinfo=IST))
    assert again.status_code == 409, again.text

    with SessionLocal() as db:
        stored = db.get(ConsultationRequest, request_id)
        assert db.query(ConsultationRequest).count() == 1
        assert db.query(Appointment).count() == 1
        assert stored.concern == concern
        assert stored.preferred_timing == timing
        assert stored.conversation_id == conversation_id
        assert stored.patient_id == patient_id
        assert stored.status == "scheduled"
        assert stored.appointment_id == booked.json()["id"]
        notices = db.query(AppointmentNotification).all()
        assert len(notices) == 1
        assert notices[0].event == "booked"
        lifecycle = [row for row in db.query(Message).all() if (row.whatsapp_message_id or "").startswith("dry-run:")]
        assert len(lifecycle) == 1
