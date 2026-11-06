"""Staff can add a patient by hand. Consent is recorded only when it is explicitly given."""

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.models.base import utcnow
from app.models.patient import Patient, PatientConsentEvent, PatientOptIn


def _create(client: TestClient, headers: dict[str, str], body: dict):
    return client.post("/api/patients", headers=headers, json=body)


def _full_body(**overrides) -> dict:
    body = {
        "given_name": "Asha",
        "surname": "Rao",
        "phone_number": "9000000910",
        "age": 34,
        "gender": "female",
        "address": " 12 Example Lane ",
        "city": "Pune",
        "email": "Asha@Example.test",
        "opt_in": True,
        "consent_source": "In clinic",
    }
    body.update(overrides)
    return body


def test_create_patient_stores_every_supported_field_and_lists_it(client: TestClient, auth_header):
    response = _create(client, auth_header, _full_body())
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["name"] == "Asha Rao"
    assert body["phone_number"] == "+919000000910"
    assert body["age"] == 34
    assert body["age_recorded_on"] == utcnow().date().isoformat()
    assert body["date_of_birth"] is None
    assert body["gender"] == "female"
    assert body["address"] == "12 Example Lane"
    assert body["city"] == "Pune"
    assert body["email"] == "asha@example.test"
    assert body["is_primary_contact"] is True
    assert body["source"] == "manual"
    assert body["whatsapp_opt_in"] is True
    assert body["consent"]["consent_source"] == "In clinic"
    assert body["consent"]["opted_in"] is True
    assert body["consent"]["opted_out_at"] is None
    assert body["send_eligibility"]["campaigns_allowed"] is True
    assert "record_number" not in body

    listed = client.get("/api/patients", headers=auth_header, params={"search": "9000000910"}).json()
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == body["id"]
    assert listed["items"][0]["name"] == "Asha Rao"
    assert listed["items"][0]["age"] == 34

    with SessionLocal() as db:
        row = db.get(Patient, body["id"])
        assert row.date_of_birth is None
        assert row.age == 34
        assert db.query(PatientConsentEvent).filter(PatientConsentEvent.patient_id == row.id).count() == 1


def test_create_requires_a_name_and_rejects_invalid_fields(client: TestClient, auth_header):
    missing = _create(client, auth_header, {"phone_number": "9000000911", "opt_in": False})
    assert missing.status_code == 422

    invalid = [
        _full_body(phone_number="12345", opt_in=False, consent_source=None),
        _full_body(phone_number="9000000911", age=131, opt_in=False, consent_source=None),
        _full_body(phone_number="9000000911", gender="robot", opt_in=False, consent_source=None),
        _full_body(phone_number="9000000911", email="not-an-email", opt_in=False, consent_source=None),
        _full_body(phone_number="9000000911", given_name="123", opt_in=False, consent_source=None),
        _full_body(phone_number="9000000911", opt_in=True, consent_source=None),
        _full_body(phone_number="9000000911", opt_in=True, consent_source="   "),
        _full_body(phone_number="9000000911", surname="Only", given_name="   ", opt_in=False, consent_source=None),
    ]
    for body in invalid:
        response = _create(client, auth_header, body)
        assert response.status_code == 422, (body, response.text)
    listed = client.get("/api/patients", headers=auth_header).json()
    assert listed["total"] == 0


def test_same_patient_is_not_created_twice(client: TestClient, auth_header):
    first = _create(client, auth_header, _full_body(opt_in=False, consent_source="In clinic"))
    assert first.status_code == 201, first.text
    saved = first.json()
    assert saved["whatsapp_opt_in"] is False
    assert saved["consent"] is None

    again = _create(
        client,
        auth_header,
        _full_body(given_name=" asha ", surname="rao", age=40, city="Mumbai", opt_in=True, consent_source="Website"),
    )
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "duplicate_patient"
    assert again.json()["detail"]["message"] == "Patient record already exists. Please open the existing patient profile."
    assert again.json()["detail"]["patient_id"] == saved["id"]

    listed = client.get("/api/patients", headers=auth_header).json()
    assert listed["total"] == 1
    current = client.get(f"/api/patients/{saved['id']}", headers=auth_header).json()
    assert current["name"] == "Asha Rao"
    assert current["age"] == 34
    assert current["city"] == "Pune"
    assert current["whatsapp_opt_in"] is False
    assert current["updated_at"] == saved["updated_at"]
    with SessionLocal() as db:
        assert db.query(PatientOptIn).count() == 0


def test_shared_phone_needs_confirmation_and_does_not_merge(client: TestClient, auth_header):
    owner = _create(client, auth_header, _full_body()).json()
    refused = _create(
        client,
        auth_header,
        _full_body(given_name="Kiran", surname="Rao", age=8, gender="male", opt_in=False, consent_source=None),
    )
    assert refused.status_code == 409
    detail = refused.json()["detail"]
    assert detail["code"] == "shared_phone"
    assert detail["patients_on_phone"] == 1
    assert detail["has_whatsapp_contact"] is True
    assert client.get("/api/patients", headers=auth_header).json()["total"] == 1

    added = _create(
        client,
        auth_header,
        _full_body(
            given_name="Kiran",
            surname="Rao",
            age=8,
            gender="male",
            opt_in=True,
            consent_source="In clinic",
            confirm_shared_phone=True,
        ),
    )
    assert added.status_code == 201, added.text
    member = added.json()
    assert member["name"] == "Kiran Rao"
    assert member["phone_number"] == owner["phone_number"]
    assert member["is_primary_contact"] is False
    assert member["age"] == 8
    assert member["date_of_birth"] is None
    assert member["whatsapp_opt_in"] is True
    assert "not_primary_contact" in [block["code"] for block in member["send_eligibility"]["campaign_blocks"]]
    assert member["send_eligibility"]["campaigns_allowed"] is False

    unchanged = client.get(f"/api/patients/{owner['id']}", headers=auth_header).json()
    assert unchanged["name"] == "Asha Rao"
    assert unchanged["is_primary_contact"] is True
    assert unchanged["age"] == 34
    assert unchanged["whatsapp_opt_in"] is True
    assert unchanged["updated_at"] == owner["updated_at"]

    listed = client.get("/api/patients", headers=auth_header, params={"search": "9000000910"}).json()
    assert listed["total"] == 2
    assert {item["name"] for item in listed["items"]} == {"Asha Rao", "Kiran Rao"}


def test_create_without_consent_records_nothing_and_blocks_campaigns(client: TestClient, auth_header):
    response = _create(
        client,
        auth_header,
        {
            "given_name": "Meera",
            "surname": "Joshi",
            "phone_number": "+91 90000 00911",
            "consent_source": "In clinic",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["whatsapp_opt_in"] is False
    assert body["consent"] is None
    assert body["date_of_birth"] is None
    assert body["send_eligibility"]["consent_state"] == "no_opt_in"
    assert body["send_eligibility"]["campaigns_allowed"] is False
    with SessionLocal() as db:
        assert db.query(PatientOptIn).filter(PatientOptIn.patient_id == body["id"]).count() == 0
        assert db.query(PatientConsentEvent).filter(PatientConsentEvent.patient_id == body["id"]).count() == 0

    listed = client.get("/api/patients", headers=auth_header, params={"opt_in": "missing"}).json()
    assert [item["id"] for item in listed["items"]] == [body["id"]]


def test_explicit_consent_is_recorded_and_a_stop_on_the_number_is_not_overridden(client: TestClient, auth_header):
    created = _create(client, auth_header, _full_body(phone_number="9000000912", consent_source="Front desk"))
    assert created.status_code == 201, created.text
    patient = created.json()
    assert patient["consent"]["consent_source"] == "Front desk"
    assert patient["consent"]["opted_out_at"] is None
    with SessionLocal() as db:
        row = db.query(PatientOptIn).filter(PatientOptIn.patient_id == patient["id"]).one()
        assert row.opted_in is True and row.opted_out_at is None
        assert db.query(PatientConsentEvent).filter(PatientConsentEvent.patient_id == patient["id"]).one().event == "opt_in"

    assert client.post(f"/api/patients/{patient['id']}/opt-out", headers=auth_header).status_code == 200
    blocked = _create(
        client,
        auth_header,
        _full_body(
            given_name="Nila",
            surname="Rao",
            phone_number="9000000912",
            opt_in=True,
            consent_source="In clinic",
            confirm_shared_phone=True,
        ),
    )
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["code"] == "phone_opted_out_elsewhere"

    added = _create(
        client,
        auth_header,
        _full_body(
            given_name="Nila",
            surname="Rao",
            phone_number="9000000912",
            age=6,
            gender="female",
            opt_in=False,
            confirm_shared_phone=True,
        ),
    )
    assert added.status_code == 201, added.text
    assert added.json()["whatsapp_opt_in"] is False
    assert added.json()["send_eligibility"]["consent_state"] == "opted_out"
    assert added.json()["send_eligibility"]["campaigns_allowed"] is False
    owner = client.get(f"/api/patients/{patient['id']}", headers=auth_header).json()
    assert owner["send_eligibility"]["consent_state"] == "opted_out"
    assert owner["consent"]["opted_out_at"] is not None
    with SessionLocal() as db:
        assert db.query(PatientOptIn).filter(PatientOptIn.patient_id == added.json()["id"]).count() == 0


def test_another_spelling_of_the_same_phone_is_the_same_patient(client: TestClient, auth_header):
    first = _create(client, auth_header, _full_body(phone_number="9000000920", opt_in=False, consent_source=None))
    assert first.status_code == 201, first.text
    saved = first.json()

    lookup = client.get(
        "/api/patients/lookup",
        headers=auth_header,
        params={"phone_number": "+91 90000 00920", "name": "asha rao"},
    )
    assert lookup.status_code == 200, lookup.text
    assert lookup.json()["phone_number"] == "+919000000920"
    assert lookup.json()["patient_id"] == saved["id"]
    assert lookup.json()["others_on_phone"] == 1

    again = _create(
        client,
        auth_header,
        _full_body(phone_number="+91 90000 00920", given_name="ASHA", surname="rao", age=40, city="Mumbai", opt_in=False),
    )
    assert again.status_code == 409
    assert again.json()["detail"]["patient_id"] == saved["id"]
    assert again.json()["detail"]["message"] == "Patient record already exists. Please open the existing patient profile."

    relative = client.get(
        "/api/patients/lookup",
        headers=auth_header,
        params={"phone_number": "9000000920", "name": "Kiran Rao"},
    )
    assert relative.status_code == 200, relative.text
    assert relative.json()["patient_id"] is None
    assert relative.json()["others_on_phone"] == 1

    current = client.get(f"/api/patients/{saved['id']}", headers=auth_header).json()
    assert current["name"] == "Asha Rao"
    assert current["age"] == 34
    assert current["city"] == "Pune"
    assert client.get("/api/patients", headers=auth_header, params={"search": "9000000920"}).json()["total"] == 1


def test_a_racing_insert_cannot_create_a_second_record(client: TestClient, auth_header, monkeypatch):
    from sqlalchemy import inspect

    from app.core.database import engine
    from app.services.patients import patient_service

    names = {item["name"] for item in inspect(engine).get_unique_constraints("patients")}
    assert "uq_patients_identity" in names

    first = _create(client, auth_header, _full_body(phone_number="9000000921", opt_in=False, consent_source=None))
    assert first.status_code == 201, first.text
    saved = first.json()
    real = patient_service.patients_on_phone
    calls = {"count": 0}

    def hide_the_existing_row_once(db, phone):
        calls["count"] += 1
        if calls["count"] == 1:
            return []
        return real(db, phone)

    monkeypatch.setattr(patient_service, "patients_on_phone", hide_the_existing_row_once)
    again = _create(
        client,
        auth_header,
        _full_body(phone_number="+91 90000 00921", given_name="Asha", surname="Rao", opt_in=False, consent_source=None),
    )
    assert again.status_code == 409, again.text
    assert again.json()["detail"]["code"] == "duplicate_patient"
    assert again.json()["detail"]["patient_id"] == saved["id"]
    assert again.json()["detail"]["message"] == "Patient record already exists. Please open the existing patient profile."
    assert client.get("/api/patients", headers=auth_header, params={"search": "9000000921"}).json()["total"] == 1
    current = client.get(f"/api/patients/{saved['id']}", headers=auth_header).json()
    assert current["name"] == "Asha Rao"
    assert current["age"] == 34
