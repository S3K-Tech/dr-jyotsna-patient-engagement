"""Patient age, city and demographic filters, plus the age/city backfill for earlier imports.

All names and numbers are synthetic.
"""

import csv
import io
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.models.audit import AuditLog
from app.models.message import Message
from app.models.patient import Patient, PatientConsentEvent, PatientOptIn
from app.services.patient_import.backfill import backfill_age_and_city


@pytest.fixture(autouse=True)
def no_whatsapp(monkeypatch):
    def tripwire(self, payload):
        raise AssertionError("A WhatsApp message was about to be sent during a patient test.")

    monkeypatch.setattr("app.services.whatsapp.meta_whatsapp_service.MetaWhatsAppService._send", tripwire)


PEOPLE = [
    # name, phone suffix, age, gender, city
    ("Asha Synthetic", "01", 34, "female", "Pune"),
    ("Ravi Synthetic", "02", 8, "male", "pune"),
    ("Meera Synthetic", "03", 61, "female", "Nashik"),
    ("Kiran Synthetic", "04", None, "male", None),
    ("Noor Synthetic", "05", 40, None, "Mumbai"),
    ("Tara Synthetic", "06", 18, "transgender", "Pune"),
]


def _seed() -> dict[str, str]:
    ids = {}
    with SessionLocal() as db:
        for name, suffix, age, gender, city in PEOPLE:
            patient = Patient(
                name=name,
                phone_number=f"+9190000009{suffix}",
                age=age,
                age_recorded_on=date(2026, 10, 1) if age is not None else None,
                gender=gender,
                city=city,
                address="1 Example Road" if city else None,
                source="import",
            )
            db.add(patient)
            db.flush()
            ids[name] = patient.id
        db.commit()
    return ids


def _names(client, headers, **params) -> tuple[set[str], int]:
    response = client.get("/api/patients", headers=headers, params={"limit": 200, **params})
    assert response.status_code == 200, response.text
    body = response.json()
    return {item["name"] for item in body["items"]}, body["total"]


def test_age_range_excludes_patients_without_an_age(client: TestClient, auth_header):
    _seed()
    names, total = _names(client, auth_header, age_min=18, age_max=40)
    assert names == {"Asha Synthetic", "Noor Synthetic", "Tara Synthetic"}
    assert total == 3
    names, _ = _names(client, auth_header, age_min=60)
    assert names == {"Meera Synthetic"}
    names, _ = _names(client, auth_header, age_max=10)
    assert names == {"Ravi Synthetic"}
    names, _ = _names(client, auth_header, age_unknown="true")
    assert names == {"Kiran Synthetic"}


def test_invalid_age_filters_are_refused(client: TestClient, auth_header):
    assert client.get("/api/patients", headers=auth_header, params={"age_min": 50, "age_max": 20}).status_code == 422
    assert client.get("/api/patients", headers=auth_header, params={"age_min": -1}).status_code == 422
    assert client.get("/api/patients", headers=auth_header, params={"age_unknown": "true", "age_min": 5}).status_code == 422
    assert client.get("/api/patients", headers=auth_header, params={"gender": "robot"}).status_code == 422


def test_gender_and_city_filters_include_unknown_values(client: TestClient, auth_header):
    _seed()
    names, _ = _names(client, auth_header, gender="female")
    assert names == {"Asha Synthetic", "Meera Synthetic"}
    names, _ = _names(client, auth_header, gender="unknown")
    assert names == {"Noor Synthetic"}
    names, _ = _names(client, auth_header, city="PUNE")
    assert names == {"Asha Synthetic", "Ravi Synthetic", "Tara Synthetic"}
    names, _ = _names(client, auth_header, city="unknown")
    assert names == {"Kiran Synthetic"}
    names, total = _names(client, auth_header, city="pune", gender="male", age_max=10)
    assert names == {"Ravi Synthetic"} and total == 1


def test_filters_apply_to_every_page_not_just_the_first(client: TestClient, auth_header):
    with SessionLocal() as db:
        for index in range(130):
            db.add(
                Patient(
                    name=f"Page Synthetic {index:03d}",
                    phone_number=f"+919000008{index:03d}",
                    age=index % 90,
                    city="Pune" if index % 2 else "Nashik",
                )
            )
        db.commit()
    seen: list[str] = []
    for offset in (0, 50, 100):
        response = client.get("/api/patients", headers=auth_header, params={"city": "pune", "limit": 50, "offset": offset})
        body = response.json()
        assert body["total"] == 65
        seen.extend(item["id"] for item in body["items"])
    assert len(seen) == 65 and len(set(seen)) == 65


def test_filter_options_list_real_values_with_counts(client: TestClient, auth_header):
    _seed()
    response = client.get("/api/patients/filter-options", headers=auth_header)
    assert response.status_code == 200, response.text
    body = response.json()
    cities = {item["value"].lower(): item["count"] for item in body["cities"]}
    assert cities == {"pune": 3, "nashik": 1, "mumbai": 1}
    genders = {item["value"]: item["count"] for item in body["genders"]}
    assert genders == {"female": 2, "male": 2, "transgender": 1, "unknown": 1}
    assert body["age_known"] == 5 and body["age_unknown"] == 1
    assert body["age_min"] == 8 and body["age_max"] == 61


def test_patient_detail_returns_demographics_and_marks_missing_values(client: TestClient, auth_header):
    ids = _seed()
    asha = client.get(f"/api/patients/{ids['Asha Synthetic']}", headers=auth_header).json()
    assert asha["age"] == 34
    assert asha["age_recorded_on"] == "2026-10-01"
    assert asha["date_of_birth"] is None
    assert asha["city"] == "Pune" and asha["address"] == "1 Example Road"
    assert asha["whatsapp_opt_in"] is False and asha["consent"] is None
    kiran = client.get(f"/api/patients/{ids['Kiran Synthetic']}", headers=auth_header).json()
    assert kiran["age"] is None and kiran["age_recorded_on"] is None
    assert kiran["city"] is None and kiran["address"] is None


HEADER = ["phone1", "recordnumber", "givenname", "surname", "Age", "gender", "fulladdress", "city"]


def _legacy_import(client, headers) -> dict:
    """Commit an import the way it ran before age and city were mappable."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(HEADER)
    writer.writerows(
        [
            ["+91 9000000951", "NULL", "Asha", "Legacy", "34", "F", "12 Example Lane", "Pune"],
            ["+91 9000000952", "NULL", "Ravi", "Legacy", "NULL", "M", "NULL", "NULL"],
            ["+91 9000000953", "NULL", "Meera", "Legacy", "abc", "F", "NULL", "Nashik"],
            ["+91 9000000954", "NULL", "Kept", "Legacy", "50", "M", "NULL", "Satara"],
        ]
    )
    uploaded = client.post(
        "/api/patient-imports", headers=headers, files={"file": ("legacy.csv", out.getvalue().encode(), "text/csv")}
    ).json()
    mapping = {"phone": "phone1", "given_name": "givenname", "surname": "surname", "gender": "gender", "address": "fulladdress"}
    batch = client.post(
        f"/api/patient-imports/{uploaded['id']}/validate", headers=headers, json={"mapping": mapping}
    ).json()
    summary = batch["summary"]
    response = client.post(
        f"/api/patient-imports/{batch['id']}/commit",
        headers=headers,
        json={"confirm": True, "expected_create": summary["to_create"], "expected_update": summary["to_update"]},
    )
    assert response.status_code == 200, response.text
    return client.get(f"/api/patient-imports/{batch['id']}", headers=headers).json()


def _snapshot() -> dict[str, tuple]:
    with SessionLocal() as db:
        return {
            patient.phone_number: (patient.id, patient.name, patient.updated_at, patient.age, patient.city, patient.date_of_birth)
            for patient in db.query(Patient).all()
        }


def test_backfill_fills_only_blank_age_and_city_without_touching_anything_else(client: TestClient, auth_header):
    batch = _legacy_import(client, auth_header)
    assert batch["status"] == "committed" and batch["created_count"] == 4
    with SessionLocal() as db:
        kept = db.query(Patient).filter(Patient.phone_number == "+919000000954").one()
        kept.city = "Chosen by staff"
        db.commit()
    before = _snapshot()
    assert all(values[3] is None for values in before.values())

    with SessionLocal() as db:
        dry = backfill_age_and_city(db, apply=False)
    assert dry.age_filled == 2 and dry.city_filled == 2
    assert dry.outcomes["invalid_age"] == 1
    assert dry.outcomes["city_already_set"] == 1
    assert _snapshot() == before

    with SessionLocal() as db:
        applied = backfill_age_and_city(db, apply=True)
    assert applied.as_dict() == dry.as_dict()
    after = _snapshot()
    assert set(after) == set(before)
    assert after["+919000000951"][3:5] == (34, "Pune")
    assert after["+919000000952"][3:5] == (None, None)
    assert after["+919000000953"][3:5] == (None, "Nashik")
    assert after["+919000000954"][3:5] == (50, "Chosen by staff")
    for phone, values in after.items():
        assert values[:3] == before[phone][:3], "id, name and updated_at must not change"
        assert values[5] is None, "a date of birth must never be derived from age"
    with SessionLocal() as db:
        asha = db.query(Patient).filter(Patient.phone_number == "+919000000951").one()
        assert asha.age_recorded_on is not None
        assert db.query(PatientOptIn).count() == 0
        assert db.query(PatientConsentEvent).count() == 0
        assert db.query(Message).count() == 0
        assert db.query(AuditLog).filter(AuditLog.action == "patient_import.demographics_backfilled").count() == 1

    with SessionLocal() as db:
        again = backfill_age_and_city(db, apply=True)
    assert again.age_filled == 0 and again.city_filled == 0
    assert _snapshot() == after

    undo = client.post(f"/api/patient-imports/{batch['id']}/rollback", headers=auth_header, json={"confirm": True})
    assert undo.status_code == 200, undo.text
    outcomes = undo.json()["rollback_summary"]["outcomes"]
    assert outcomes.get("deleted") == 3, outcomes
