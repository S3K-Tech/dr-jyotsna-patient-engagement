"""Staff-recorded consultation requests. No WhatsApp send and no automatic booking."""

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.admin_user import AdminUser
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.patient import Patient, PatientOptIn


def _patient(client: TestClient, headers: dict[str, str], name: str, phone: str, email: str | None = None) -> dict:
    body = {
        "name": name,
        "phone_number": phone,
        "opt_in": True,
        "consent_source": "Front desk",
    }
    if email:
        body["email"] = email
    response = client.post("/api/patients", headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def _staff_header(client: TestClient) -> dict[str, str]:
    with SessionLocal() as db:
        db.add(
            AdminUser(
                email="staff@clinic.test",
                full_name="Front Desk",
                password_hash=hash_password("staff-password-123"),
                role="staff",
            )
        )
        db.commit()
    token = client.post("/api/auth/login", json={"email": "staff@clinic.test", "password": "staff-password-123"})
    assert token.status_code == 200, token.text
    return {"Authorization": f"Bearer {token.json()['access_token']}"}


def _request(client: TestClient, headers: dict[str, str], **overrides):
    body = {
        "name": "Asha Patil",
        "phone_number": "9876543210",
        "concern": "Blocked nose and a rhinoplasty question",
        "preferred_timing": "Weekday mornings",
        "source": "staff",
    }
    body.update(overrides)
    return client.post("/api/consultation-requests", headers=headers, json=body)


def test_consultation_requests_require_a_signed_in_user(client: TestClient):
    listed = client.get("/api/consultation-requests")
    assert listed.status_code == 401
    created = _request(client, {})
    assert created.status_code == 401
    patched = client.patch("/api/consultation-requests/missing", json={"status": "contacted"})
    assert patched.status_code == 401


def test_staff_can_record_and_review_a_request(client: TestClient):
    headers = _staff_header(client)
    created = _request(client, headers, email="asha@example.com", service="rhinoplasty_consultation", notes="Called from reception")
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "new"
    assert body["source"] == "staff"
    assert body["service"] == "rhinoplasty_consultation"
    assert body["phone_number"] == "+919876543210"
    assert body["email"] == "asha@example.com"
    assert body["preferred_timing"] == "Weekday mornings"
    assert body["notes"] == "Called from reception"
    assert body["patient_id"] is None
    assert body["appointment_id"] is None
    assert body["conversation_id"] is None

    fetched = client.get(f"/api/consultation-requests/{body['id']}", headers=headers)
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["name"] == "Asha Patil"

    listed = client.get("/api/consultation-requests?status=new&source=staff", headers=headers)
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == body["id"]


def test_create_rejects_invalid_fields(client: TestClient, auth_header: dict[str, str]):
    missing_concern = client.post(
        "/api/consultation-requests",
        headers=auth_header,
        json={"name": "No Concern", "phone_number": "9876543210"},
    )
    assert missing_concern.status_code == 422

    blank_concern = _request(client, auth_header, concern="   ")
    assert blank_concern.status_code == 422

    missing_contact = client.post(
        "/api/consultation-requests",
        headers=auth_header,
        json={"concern": "Needs an ENT visit"},
    )
    assert missing_contact.status_code == 422
    assert missing_contact.json()["detail"] == "Enter a phone number."

    bad_phone = _request(client, auth_header, phone_number="12345")
    assert bad_phone.status_code == 422

    bad_email = _request(client, auth_header, email="not-an-email")
    assert bad_email.status_code == 422

    bad_source = _request(client, auth_header, source="poster")
    assert bad_source.status_code == 422

    bad_service = _request(client, auth_header, service="not_a_service")
    assert bad_service.status_code == 422

    bad_status = _request(client, auth_header, status="booked")
    assert bad_status.status_code == 422


def test_links_an_existing_patient_without_changing_consent(client: TestClient, auth_header: dict[str, str]):
    patient = _patient(client, auth_header, "Meera Shah", "9876543211", email="meera@example.com")
    created = _request(
        client,
        auth_header,
        patient_id=patient["id"],
        name=None,
        phone_number=None,
        email=None,
        concern="Follow-up on sinus pressure",
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["patient_id"] == patient["id"]
    assert body["name"] == "Meera Shah"
    assert body["phone_number"] == patient["phone_number"]
    assert body["email"] == "meera@example.com"

    with SessionLocal() as db:
        stored = db.get(Patient, patient["id"])
        opt_in = db.query(PatientOptIn).filter(PatientOptIn.patient_id == patient["id"]).one()
        assert stored is not None
        assert stored.email == "meera@example.com"
        assert opt_in.opted_in is True
        assert opt_in.opted_out_at is None

    unknown = _request(client, auth_header, patient_id="00000000-0000-0000-0000-000000000000")
    assert unknown.status_code == 404
    assert unknown.json()["detail"] == "Choose a patient who is already on file."

    mismatch = _request(client, auth_header, patient_id=patient["id"], phone_number="9876543299")
    assert mismatch.status_code == 409
    assert mismatch.json()["detail"] == "That phone number does not match the selected patient."


def test_phone_match_links_the_primary_contact(client: TestClient, auth_header: dict[str, str]):
    patient = _patient(client, auth_header, "Ravi Deshmukh", "9876543212")
    created = _request(client, auth_header, name="Ravi Deshmukh", phone_number="9876543212", concern="Ear pain")
    assert created.status_code == 201, created.text
    assert created.json()["patient_id"] == patient["id"]
    assert created.json()["phone_number"] == patient["phone_number"]


def test_status_changes_are_saved_and_audited(client: TestClient, auth_header: dict[str, str]):
    created = _request(client, auth_header, source="website", concern="Would like a first conversation")
    assert created.status_code == 201, created.text
    request_id = created.json()["id"]

    contacted = client.patch(
        f"/api/consultation-requests/{request_id}",
        headers=auth_header,
        json={"status": "contacted", "notes": "Spoke with the patient."},
    )
    assert contacted.status_code == 200, contacted.text
    assert contacted.json()["status"] == "contacted"
    assert contacted.json()["notes"] == "Spoke with the patient."

    scheduled = client.patch(
        f"/api/consultation-requests/{request_id}",
        headers=auth_header,
        json={"status": "scheduled"},
    )
    assert scheduled.status_code == 200, scheduled.text
    assert scheduled.json()["status"] == "scheduled"
    assert scheduled.json()["appointment_id"] is None

    declined = client.patch(
        f"/api/consultation-requests/{request_id}",
        headers=auth_header,
        json={"status": "declined"},
    )
    assert declined.status_code == 200, declined.text
    withdrawn = client.patch(
        f"/api/consultation-requests/{request_id}",
        headers=auth_header,
        json={"status": "withdrawn"},
    )
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()["status"] == "withdrawn"

    invalid = client.patch(
        f"/api/consultation-requests/{request_id}",
        headers=auth_header,
        json={"status": "confirmed"},
    )
    assert invalid.status_code == 422

    with SessionLocal() as db:
        actions = [
            row.action
            for row in db.query(AuditLog)
            .filter(AuditLog.entity_type == "consultation_request", AuditLog.entity_id == request_id)
            .order_by(AuditLog.created_at.asc())
            .all()
        ]
        assert actions[0] == "consultation_request.created"
        assert actions.count("consultation_request.updated") == 4
        assert db.query(Appointment).count() == 0
        assert db.query(Message).count() == 0


def test_can_link_an_existing_appointment_and_conversation(client: TestClient, auth_header: dict[str, str]):
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    patient = _patient(client, auth_header, "Neha Kulkarni", "9876543213", email="neha@example.com")
    other = _patient(client, auth_header, "Other Patient", "9876543214")
    now = datetime.now(ZoneInfo("Asia/Kolkata")) + timedelta(days=2)
    start = now.replace(hour=11, minute=0, second=0, microsecond=0)
    booked = client.post(
        "/api/appointments",
        headers=auth_header,
        json={
            "patient_id": patient["id"],
            "appointment_type": "ent_consultation",
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(minutes=30)).isoformat(),
            "notes": "Already on the book",
        },
    )
    assert booked.status_code == 201, booked.text
    appointment_id = booked.json()["id"]

    with SessionLocal() as db:
        conversation = Conversation(patient_id=patient["id"], status="open")
        other_conversation = Conversation(patient_id=other["id"], status="open")
        db.add(conversation)
        db.add(other_conversation)
        db.commit()
        conversation_id = conversation.id
        other_conversation_id = other_conversation.id

    created = _request(
        client,
        auth_header,
        patient_id=patient["id"],
        phone_number="9876543213",
        concern="Confirm the visit already on the book",
        conversation_id=conversation_id,
        appointment_id=appointment_id,
        status="scheduled",
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["conversation_id"] == conversation_id
    assert body["appointment_id"] == appointment_id
    assert body["patient_id"] == patient["id"]
    assert body["status"] == "scheduled"

    wrong_visit = _request(
        client,
        auth_header,
        patient_id=other["id"],
        phone_number="9876543214",
        concern="Wrong chart",
        appointment_id=appointment_id,
    )
    assert wrong_visit.status_code == 409
    assert wrong_visit.json()["detail"] == "That appointment belongs to a different patient."

    wrong_thread = _request(
        client,
        auth_header,
        patient_id=patient["id"],
        phone_number="9876543213",
        concern="Wrong thread",
        conversation_id=other_conversation_id,
    )
    assert wrong_thread.status_code == 409
    assert wrong_thread.json()["detail"] == "That conversation belongs to a different patient."

    missing_visit = _request(
        client,
        auth_header,
        concern="Missing visit",
        appointment_id="00000000-0000-0000-0000-000000000000",
    )
    assert missing_visit.status_code == 404
    assert missing_visit.json()["detail"] == "That appointment was not found."

    with SessionLocal() as db:
        assert db.query(Appointment).count() == 1
        assert db.query(Message).count() == 0
