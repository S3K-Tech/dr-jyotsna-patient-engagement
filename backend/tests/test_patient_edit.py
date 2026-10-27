"""Admins edit patient profiles without touching consent, history, or links to other records."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.admin_user import AdminUser
from app.models.audit import AuditLog
from app.models.base import utcnow
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.patient import Patient, PatientConsentEvent, PatientOptIn
from app.models.patient_import import PatientImportBatch
from tests.test_appointment_reminders import IST, _book


def _patient(client: TestClient, headers: dict[str, str], name: str, phone: str) -> dict:
    response = client.post(
        "/api/patients",
        headers=headers,
        json={"name": name, "phone_number": phone, "opt_in": True, "consent_source": "Front desk"},
    )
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
    return {"Authorization": f"Bearer {token.json()['access_token']}"}


def _consent_snapshot(patient_id: str) -> tuple:
    with SessionLocal() as db:
        row = db.query(PatientOptIn).filter(PatientOptIn.patient_id == patient_id).one()
        events = db.query(PatientConsentEvent).filter(PatientConsentEvent.patient_id == patient_id).count()
        return (row.opted_in, row.consent_source, row.consent_timestamp, row.opted_out_at, row.updated_at, events)


def _patch(client: TestClient, headers: dict[str, str], patient_id: str, body: dict):
    return client.patch(f"/api/patients/{patient_id}", headers=headers, json=body)


def test_admin_edits_every_profile_field(client: TestClient, auth_header):
    patient = _patient(client, auth_header, "Asha Before", "9000000801")
    consent_before = _consent_snapshot(patient["id"])

    response = _patch(
        client,
        auth_header,
        patient["id"],
        {
            "name": "  Asha After ",
            "phone_number": "+91 90000 00802",
            "email": "Asha@Example.com",
            "age": 41,
            "date_of_birth": "1985-02-14",
            "gender": "female",
            "address": " 12 Example Lane ",
            "city": "Pune",
            "status": "inactive",
            "segment_slugs": ["clinic_updates", "general_ent"],
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["name"] == "Asha After"
    assert body["phone_number"] == "+919000000802"
    assert body["email"] == "asha@example.com"
    assert body["age"] == 41
    assert body["age_recorded_on"] == utcnow().date().isoformat()
    assert body["date_of_birth"] == "1985-02-14"
    assert body["gender"] == "female"
    assert body["address"] == "12 Example Lane"
    assert body["city"] == "Pune"
    assert body["status"] == "inactive"
    assert sorted(body["segments"]) == ["clinic_updates", "general_ent"]
    assert body["is_primary_contact"] is True
    assert _consent_snapshot(patient["id"]) == consent_before

    with SessionLocal() as db:
        audit = db.query(AuditLog).filter(AuditLog.action == "patient.updated").one()
        assert "phone_number" in audit.details["fields"] and "preferences" in audit.details["fields"]
        assert audit.details["status"] == {"from": "active", "to": "inactive"}
        text = str(audit.details)
        for private in ("9000000801", "9000000802", "Asha", "Example Lane", "asha@example.com", "1985"):
            assert private not in text


def test_age_and_date_of_birth_stay_separate(client: TestClient, auth_header):
    patient = _patient(client, auth_header, "Age Only", "9000000803")
    response = _patch(client, auth_header, patient["id"], {"age": 30})
    assert response.status_code == 200
    assert response.json()["age"] == 30
    assert response.json()["date_of_birth"] is None

    response = _patch(client, auth_header, patient["id"], {"date_of_birth": "1990-01-01"})
    assert response.json()["age"] == 30
    assert response.json()["date_of_birth"] == "1990-01-01"

    cleared = _patch(client, auth_header, patient["id"], {"age": None, "date_of_birth": None, "city": ""})
    assert cleared.status_code == 200
    assert cleared.json()["age"] is None and cleared.json()["age_recorded_on"] is None
    assert cleared.json()["date_of_birth"] is None and cleared.json()["city"] is None


def test_validation_errors_change_nothing(client: TestClient, auth_header):
    patient = _patient(client, auth_header, "Valid Patient", "9000000804")
    tomorrow = (datetime.now(UTC).date() + timedelta(days=1)).isoformat()
    invalid = [
        {"email": "not-an-email"},
        {"age": 131},
        {"age": -1},
        {"date_of_birth": tomorrow},
        {"date_of_birth": "1850-01-01"},
        {"gender": "robot"},
        {"phone_number": "12345"},
        {"phone_number": "+91 2000000000"},
        {"phone_number": None},
        {"name": "   "},
        {"name": None},
        {"status": "deleted"},
        {"segment_slugs": ["diabetes"]},
        {"name": "Changed", "gender": "robot"},
    ]
    for body in invalid:
        response = _patch(client, auth_header, patient["id"], body)
        assert response.status_code == 422, (body, response.text)
    after = client.get(f"/api/patients/{patient['id']}", headers=auth_header).json()
    assert after["name"] == "Valid Patient"
    assert after["updated_at"] == patient["updated_at"]


def test_consent_fields_cannot_be_edited_through_the_profile(client: TestClient, auth_header):
    patient = _patient(client, auth_header, "Consent Locked", "9000000805")
    before = _consent_snapshot(patient["id"])
    for body in (
        {"whatsapp_opt_in": False},
        {"opt_in": False},
        {"consent": {"opted_in": False}},
        {"opted_out_at": None},
        {"consent_source": "Edited"},
        {"name": "Sneaky", "opted_in": False},
    ):
        assert _patch(client, auth_header, patient["id"], body).status_code == 422, body
    assert _consent_snapshot(patient["id"]) == before
    assert client.get(f"/api/patients/{patient['id']}", headers=auth_header).json()["name"] == "Consent Locked"


def test_duplicate_phone_needs_confirmation_and_joins_as_household_member(client: TestClient, auth_header):
    owner = _patient(client, auth_header, "Phone Owner", "9000000806")
    other = _patient(client, auth_header, "Moving Patient", "9000000807")

    refused = _patch(client, auth_header, other["id"], {"phone_number": "9000000806"})
    assert refused.status_code == 409
    detail = refused.json()["detail"]
    assert detail["code"] == "shared_phone"
    assert detail["patients_on_phone"] == 1 and detail["has_whatsapp_contact"] is True
    assert detail["message"].startswith("1 other patient already uses this phone number.")
    assert client.get(f"/api/patients/{other['id']}", headers=auth_header).json()["phone_number"] == "+919000000807"

    moved = _patch(client, auth_header, other["id"], {"phone_number": "9000000806", "confirm_shared_phone": True})
    assert moved.status_code == 200, moved.text
    assert moved.json()["phone_number"] == "+919000000806"
    assert moved.json()["is_primary_contact"] is False
    blocks = [block["code"] for block in moved.json()["send_eligibility"]["campaign_blocks"]]
    assert blocks == ["not_primary_contact"]
    assert client.get(f"/api/patients/{owner['id']}", headers=auth_header).json()["is_primary_contact"] is True
    third = _patient(client, auth_header, "Third Patient", "9000000810")
    plural = _patch(client, auth_header, third["id"], {"phone_number": "9000000806"})
    assert plural.json()["detail"]["message"].startswith("2 other patients already use this phone number.")

    back = _patch(client, auth_header, other["id"], {"phone_number": "9000000808"})
    assert back.status_code == 200
    assert back.json()["is_primary_contact"] is True
    with SessionLocal() as db:
        audits = db.query(AuditLog).filter(AuditLog.entity_id == other["id"], AuditLog.action == "patient.updated").all()
        assert [row.details["primary_contact"] for row in audits] == [
            {"from": True, "to": False},
            {"from": False, "to": True},
        ]
        assert audits[0].details["phone"] == {"from": "…0807", "to": "…0806"}


def test_edit_preserves_appointments_messages_conversations_and_import_link(client: TestClient, auth_header):
    patient = _patient(client, auth_header, "Linked Patient", "9000000809")
    appointment = _book(client, auth_header, patient["id"], datetime.now(IST) + timedelta(days=3))
    assert appointment.status_code == 201, appointment.text
    with SessionLocal() as db:
        batch = PatientImportBatch(file_name="f.csv", file_hash="h" * 64, file_format="csv")
        db.add(batch)
        db.flush()
        row = db.get(Patient, patient["id"])
        row.import_batch_id = batch.id
        conversation = Conversation(patient_id=row.id, status="open", ai_enabled=True)
        db.add(conversation)
        db.flush()
        db.add(Message(patient_id=row.id, conversation_id=conversation.id, direction="inbound", content="hi"))
        db.commit()
        batch_id, conversation_id = batch.id, conversation.id

    response = _patch(client, auth_header, patient["id"], {"name": "Linked Renamed", "phone_number": "9000000810"})
    assert response.status_code == 200, response.text

    with SessionLocal() as db:
        row = db.get(Patient, patient["id"])
        assert row.import_batch_id == batch_id
        assert db.get(Conversation, conversation_id).patient_id == row.id
        assert db.query(Message).filter(Message.patient_id == row.id).count() == 1
    detail = client.get(f"/api/appointments/{appointment.json()['id']}", headers=auth_header).json()
    assert detail["patient_id"] == patient["id"]
    assert detail["patient_name"] == "Linked Renamed"


def test_only_signed_in_admins_can_edit(client: TestClient, auth_header):
    patient = _patient(client, auth_header, "Protected", "9000000811")
    assert client.patch(f"/api/patients/{patient['id']}", json={"name": "X"}).status_code == 401
    bad_token = {"Authorization": "Bearer not-a-token"}
    assert client.patch(f"/api/patients/{patient['id']}", headers=bad_token, json={"name": "X"}).status_code == 401
    staff = _staff_header(client)
    assert client.patch(f"/api/patients/{patient['id']}", headers=staff, json={"name": "X"}).status_code == 403
    assert client.get(f"/api/patients/{patient['id']}", headers=staff).status_code == 200
    assert client.get(f"/api/patients/{patient['id']}", headers=auth_header).json()["name"] == "Protected"
    assert _patch(client, auth_header, "missing-id", {"name": "X"}).status_code == 404


def test_stale_edit_is_refused_and_no_op_edit_writes_nothing(client: TestClient, auth_header):
    patient = _patient(client, auth_header, "Concurrent", "9000000812")
    first = _patch(client, auth_header, patient["id"], {"city": "Pune", "expected_updated_at": patient["updated_at"]})
    assert first.status_code == 200
    stale = _patch(client, auth_header, patient["id"], {"city": "Mumbai", "expected_updated_at": patient["updated_at"]})
    assert stale.status_code == 409
    assert stale.json()["detail"]["code"] == "stale"

    current = client.get(f"/api/patients/{patient['id']}", headers=auth_header).json()
    same = _patch(client, auth_header, patient["id"], {"city": "Pune", "name": "Concurrent"})
    assert same.status_code == 200
    assert same.json()["updated_at"] == current["updated_at"]
    with SessionLocal() as db:
        assert db.query(AuditLog).filter(AuditLog.action == "patient.updated").count() == 1


def test_date_of_birth_is_never_derived_from_age(client: TestClient, auth_header):
    patient = _patient(client, auth_header, "No Invented DOB", "9000000813")
    _patch(client, auth_header, patient["id"], {"age": 52})
    _patch(client, auth_header, patient["id"], {"age": 53})
    with SessionLocal() as db:
        row = db.get(Patient, patient["id"])
        assert row.date_of_birth is None
        assert row.age == 53
        assert row.age_recorded_on == utcnow().date()
