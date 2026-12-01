"""Historical patient import: staging, dry run, commit, consent, shared phones, rollback.

All names and numbers are synthetic. A tripwire fails any test that tries to reach Meta.
"""

import csv
import io
import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.admin_user import AdminUser
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.message import Message
from app.models.patient import Patient, PatientConsentEvent, PatientOptIn
from app.models.patient_import import PatientImportBatch
from app.services.appointments.clinic_hours import next_valid_start
from app.services.campaigns.analytics import overview
from app.services.campaigns.campaign_service import audience_count
from app.services.conversations.conversation_service import ConversationService
from app.services.patients.patient_service import get_patient_by_phone
from app.services.whatsapp.meta_whatsapp_service import SentMessage

HEADER = ["phone1", "givenname", "surname", "birthdate", "gender", "fulladdress", "email", "referredbyname"]
CONSENT_HEADER = HEADER + ["whatsapp_consent", "consent_date", "consent_source", "consent_evidence"]


@pytest.fixture(autouse=True)
def no_whatsapp(monkeypatch):
    def tripwire(self, payload):
        raise AssertionError("A WhatsApp message was about to be sent during an import test.")

    monkeypatch.setattr("app.services.whatsapp.meta_whatsapp_service.MetaWhatsAppService._send", tripwire)


@pytest.fixture()
def consent_import(monkeypatch):
    monkeypatch.setattr(get_settings(), "patient_import_consent_enabled", True)


def _bulk_household_contacts(client, headers, batch: dict, expected: int) -> dict:
    preview = client.get(f"/api/patient-imports/{batch['id']}/bulk/household-contacts", headers=headers).json()
    assert preview["households"] == expected, preview
    response = client.post(
        f"/api/patient-imports/{batch['id']}/bulk/household-contacts",
        headers=headers,
        json={"confirm": True, "expected": expected},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _report(client, headers, batch_id: str, kind: str) -> list[list[str]]:
    response = client.get(f"/api/patient-imports/{batch_id}/report.csv", headers=headers, params={"kind": kind})
    assert response.status_code == 200, response.text
    return list(csv.reader(io.StringIO(response.text)))


def _row(phone, given, surname="Testpatient", birth="1985-06-01 00:00:00", gender="F", address="NULL", email="NULL"):
    return [phone, given, surname, birth, gender, address, email, "NULL"]


def _csv(rows, header=HEADER) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue().encode("utf-8")


def _upload(client, headers, content: bytes, name: str = "patients.csv"):
    return client.post("/api/patient-imports", headers=headers, files={"file": (name, content, "text/csv")})


def _validate(client, headers, batch: dict, mapping=None, **options):
    response = client.post(
        f"/api/patient-imports/{batch['id']}/validate",
        headers=headers,
        json={"mapping": mapping or batch["column_mapping"], **options},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _commit(client, headers, batch: dict):
    summary = batch["summary"]
    response = client.post(
        f"/api/patient-imports/{batch['id']}/commit",
        headers=headers,
        json={"confirm": True, "expected_create": summary["to_create"], "expected_update": summary["to_update"]},
    )
    assert response.status_code == 200, response.text
    final = client.get(f"/api/patient-imports/{batch['id']}", headers=headers).json()
    assert final["status"] == "committed", final
    return final


def _import(client, headers, rows, header=HEADER, mapping=None, **options):
    uploaded = _upload(client, headers, _csv(rows, header))
    assert uploaded.status_code == 201, uploaded.text
    validated = _validate(client, headers, uploaded.json(), mapping, **options)
    return validated


def _rows(client, headers, batch_id, **params):
    response = client.get(f"/api/patient-imports/{batch_id}/rows", headers=headers, params={"limit": 100, **params})
    assert response.status_code == 200, response.text
    return {item["row_number"]: item for item in response.json()["items"]}


def _codes(row) -> set[str]:
    return {issue["code"] for issue in row["issues"]}


def _count(model) -> int:
    with SessionLocal() as db:
        return db.query(model).count()


def _patients(phone: str) -> list[Patient]:
    with SessionLocal() as db:
        return db.query(Patient).filter(Patient.phone_number == phone).order_by(Patient.name).all()


def _manual_patient(client, headers, name, phone):
    response = client.post(
        "/api/patients",
        headers=headers,
        json={"name": name, "phone_number": phone, "opt_in": True, "consent_source": "In clinic", "segment_slugs": []},
    )
    assert response.status_code == 201, response.text
    return response.json()


CONSENT_MAPPING = {
    "phone": "phone1",
    "given_name": "givenname",
    "surname": "surname",
    "date_of_birth": "birthdate",
    "gender": "gender",
    "email": "email",
    "consent_status": "whatsapp_consent",
    "consent_date": "consent_date",
    "consent_source": "consent_source",
    "consent_evidence": "consent_evidence",
}


def test_import_is_admin_only(client: TestClient, auth_header):
    with SessionLocal() as db:
        db.add(
            AdminUser(
                email="staff@clinic.test",
                full_name="Front Desk",
                password_hash=hash_password("staff-password-123"),
                role="staff",
                is_active=True,
            )
        )
        db.commit()
    token = client.post("/api/auth/login", json={"email": "staff@clinic.test", "password": "staff-password-123"})
    staff = {"Authorization": f"Bearer {token.json()['access_token']}"}
    assert _upload(client, staff, _csv([_row("+91 9000000001", "Asha")])).status_code == 403
    assert client.get("/api/patient-imports", headers=staff).status_code == 403
    assert client.get("/api/patient-imports").status_code == 401


def test_rejects_unsupported_and_unreadable_files(client: TestClient, auth_header):
    assert _upload(client, auth_header, b"a,b\n1,2\n", "patients.xls").status_code == 400
    assert _upload(client, auth_header, b"", "patients.csv").status_code == 400
    latin1 = "phone1,givenname\n+91 9000000001,Jos\xe9\n".encode("latin-1")
    response = _upload(client, auth_header, latin1)
    assert response.status_code == 400
    assert "UTF-8" in response.json()["detail"]
    assert _upload(client, auth_header, b"PK\x03\x04broken", "patients.xlsx").status_code == 400


EXPORT_2026_HEADER = ["phone1", "recordnumber", "givenname", "surname", "Age", "gender", "fulladdress", "city"]


def test_age_and_city_are_imported_without_a_birth_date_or_consent(client: TestClient, auth_header):
    """The 2026 export has age and city. Age is stored as years, never as a date of birth."""
    rows = [
        ["+91 9000000701", "MRN-1", "Asha", "Synthetic", "34", "F", "12 Example Lane", "Pune"],
        ["+91 9000000702", "NULL", "Ravi", "Synthetic", "NULL", "M", "NULL", "NULL"],
        ["+91 9000000703", "NULL", "Meera", "Synthetic", "34.5", "F", "NULL", "Nashik"],
        ["+91 9000000704", "NULL", "Old", "Synthetic", "131", "M", "NULL", "NULL"],
    ]
    uploaded = _upload(client, auth_header, _csv(rows, EXPORT_2026_HEADER), "clinic-2026.csv")
    assert uploaded.status_code == 201, uploaded.text
    body = uploaded.json()
    assert body["source_columns"] == EXPORT_2026_HEADER
    assert body["column_mapping"] == {
        "phone": "phone1",
        "given_name": "givenname",
        "surname": "surname",
        "age": "Age",
        "gender": "gender",
        "city": "city",
    }
    assert "recordnumber" not in body["column_mapping"].values()
    assert "consent_status" not in body["target_fields"]
    checked = _validate(client, auth_header, body, {**body["column_mapping"], "address": "fulladdress"})
    summary = checked["summary"]
    assert summary["new"] == 4 and summary["invalid"] == 0
    assert summary["consent_grant"] == 0 and summary["consent_review"] == 4
    assert summary["issue_counts"]["invalid_age"] == 1
    assert summary["issue_counts"]["age_out_of_range"] == 1

    final = _commit(client, auth_header, checked)
    assert final["created_count"] == 4
    [asha] = _patients("+919000000701")
    assert asha.age == 34 and asha.age_recorded_on is not None
    assert asha.date_of_birth is None
    assert asha.city == "Pune" and asha.address == "12 Example Lane"
    assert asha.gender == "female" and asha.source == "import"
    [ravi] = _patients("+919000000702")
    assert ravi.age is None and ravi.age_recorded_on is None and ravi.city is None and ravi.address is None
    [meera] = _patients("+919000000703")
    assert meera.age is None and meera.city == "Nashik"
    [old] = _patients("+919000000704")
    assert old.age is None
    assert _count(PatientOptIn) == 0
    assert _count(PatientConsentEvent) == 0
    assert _count(Message) == 0


def test_age_column_cannot_be_mapped_to_date_of_birth(client: TestClient, auth_header):
    uploaded = _upload(
        client,
        auth_header,
        _csv([["+91 9000000711", "NULL", "Asha", "Synthetic", "34", "F", "NULL", "Pune"]], EXPORT_2026_HEADER),
    )
    body = uploaded.json()
    mapping = {key: value for key, value in body["column_mapping"].items() if key != "age"}
    response = client.post(
        f"/api/patient-imports/{body['id']}/validate",
        headers=auth_header,
        json={"mapping": {**mapping, "date_of_birth": "Age"}},
    )
    assert response.status_code == 400
    assert "not a date of birth" in response.json()["detail"]


def test_suggested_mapping_matches_the_clinic_export(client: TestClient, auth_header):
    uploaded = _upload(client, auth_header, _csv([_row("+91 9000000001", "Asha")]))
    assert uploaded.status_code == 201, uploaded.text
    mapping = uploaded.json()["column_mapping"]
    assert mapping == {
        "phone": "phone1",
        "given_name": "givenname",
        "surname": "surname",
        "date_of_birth": "birthdate",
        "gender": "gender",
        "email": "email",
    }
    assert "address" not in mapping


def test_dry_run_does_not_alter_patients(client: TestClient, auth_header):
    existing = _manual_patient(client, auth_header, "Asha Testpatient", "+919000000001")
    before = (_count(Patient), _count(PatientOptIn), _count(PatientConsentEvent))
    batch = _import(
        client,
        auth_header,
        [_row("+91 9000000001", "Asha", gender="F"), _row("+91 9000000002", "Ravi", gender="M")],
    )
    assert batch["status"] == "validated"
    assert batch["summary"]["new"] == 1
    assert batch["summary"]["safe_update"] == 1
    assert (_count(Patient), _count(PatientOptIn), _count(PatientConsentEvent)) == before
    with SessionLocal() as db:
        unchanged = db.get(Patient, existing["id"])
        assert unchanged.date_of_birth is None
        assert unchanged.gender is None
        audits = db.query(AuditLog).filter(AuditLog.action.like("patient_import.%")).all()
    assert {row.action for row in audits} == {"patient_import.uploaded", "patient_import.validated"}
    assert "9000000002" not in json.dumps([row.details for row in audits])


def test_valid_records_import_without_consent(client: TestClient, auth_header):
    batch = _import(
        client,
        auth_header,
        [
            _row("+91 9000000011", "Meera", "Kulkarni", "1990-02-03 00:00:00", "F", email="meera@example.test"),
            _row("+91 9000000012", "Arjun", "Patil", "1975-11-30 00:00:00", "M"),
            _row("9000000013", "  Sunil ", "Deshmukh", "NULL", "NULL"),
        ],
    )
    assert batch["summary"]["to_create"] == 3
    assert batch["summary"]["consent_review"] == 3
    final = _commit(client, auth_header, batch)
    assert final["created_count"] == 3
    assert final["processed_rows"] == 3

    [meera] = _patients("+919000000011")
    assert meera.name == "Meera Kulkarni"
    assert meera.date_of_birth.isoformat() == "1990-02-03"
    assert meera.gender == "female"
    assert meera.email == "meera@example.test"
    assert meera.source == "import"
    assert meera.is_primary_contact is True
    assert meera.import_batch_id == batch["id"]
    [sunil] = _patients("+919000000013")
    assert sunil.name == "Sunil Deshmukh"
    assert sunil.date_of_birth is None and sunil.gender is None

    assert _count(PatientOptIn) == 0
    with SessionLocal() as db:
        assert audience_count(db, "all_opted_in") == 0
        assert db.query(Message).count() == 0
        actions = {row.action for row in db.query(AuditLog).filter(AuditLog.entity_id == batch["id"]).all()}
    assert {"patient_import.confirmed", "patient_import.committed"} <= actions


def test_invalid_rows_and_conflicts_are_reported(client: TestClient, auth_header):
    rows = [
        _row("+91 9000000021", "Valid"),
        _row("020-24451234", "Landline"),
        _row("9.87654E+09", "Scientific"),
        _row("9000000022.0", "Decimal"),
        _row("NULL", "Nophone"),
        _row("+1 9000000023", "Wrongcode"),
        _row("9000000024 / 9000000025", "Twonumbers"),
        _row("+91 9000000026", "Dupe", birth="1980-01-01 00:00:00"),
        _row("+91 9000000026", "Dupe", birth="1980-01-01 00:00:00"),
        _row("+91 9000000027", "Twin", birth="1980-01-01 00:00:00"),
        _row("+91 9000000027", "Twin", birth="1999-09-09 00:00:00"),
        _row("+91 9000000028", "Future", birth="2043-01-01 00:00:00"),
        _row("+91 9000000029", "Bracket (Baby)"),
        _row("+91 09000000030", "Trunk"),
        _row("+91 9000000031", "NULL"),
    ]
    batch = _import(client, auth_header, rows)
    summary = batch["summary"]
    assert summary["invalid"] == 6
    assert summary["conflict"] == 3
    assert summary["new"] == 6
    by_row = _rows(client, auth_header, batch["id"])
    assert "phone_landline" in _codes(by_row[3])
    assert "phone_scientific_notation" in _codes(by_row[4])
    assert "phone_decimal_suffix" in _codes(by_row[5])
    assert "phone_missing" in _codes(by_row[6])
    assert "phone_not_indian" in _codes(by_row[7])
    assert "phone_multiple_numbers" in _codes(by_row[8])
    assert by_row[9]["classification"] == "new"
    assert "duplicate_in_file" in _codes(by_row[10])
    assert "in_file_same_name_different_dob" in _codes(by_row[11])
    assert "in_file_same_name_different_dob" in _codes(by_row[12])
    assert by_row[13]["classification"] == "new" and "date_out_of_range" in _codes(by_row[13])
    assert by_row[13]["preview"]["date_of_birth"] is None
    assert "name_unusual_characters" in _codes(by_row[14])
    assert by_row[14]["preview"]["name"] == "Bracket (Baby) Testpatient"
    assert by_row[15]["classification"] == "new" and "phone_trunk_zero_removed" in _codes(by_row[15])
    assert by_row[16]["classification"] == "new" and by_row[16]["preview"]["name"] == "Testpatient"

    report = client.get(f"/api/patient-imports/{batch['id']}/report.csv", headers=auth_header)
    assert report.status_code == 200
    assert report.headers["cache-control"] == "no-store"
    lines = list(csv.reader(io.StringIO(report.text)))
    assert lines[0][:5] == ["row_number", "classification", "decision", "issue_codes", "issue_details"]
    assert "fulladdress" not in lines[0] and "referredbyname" not in lines[0]
    reported = {int(line[0]) for line in lines[1:]}
    assert {3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15} <= reported
    assert 2 not in reported
    landline = next(line for line in lines[1:] if line[0] == "3")
    assert landline[5] == "020-24451234"
    wrong_code = next(line for line in lines[1:] if line[0] == "7")
    assert wrong_code[5].startswith("'+1")

    final = _commit(client, auth_header, batch)
    assert final["created_count"] == 6
    assert len(_patients("+919000000026")) == 1
    assert _patients("+919000000027") == []


def test_unicode_names_and_explicit_date_order(client: TestClient, auth_header):
    rows = [
        _row("+91 9000000041", "आशा", "पाटील", birth="03/04/1990"),
        _row("+91 9000000042", "Zoë", "D'Souza", birth="25/12/1988"),
    ]
    auto = _import(client, auth_header, rows)
    by_row = _rows(client, auth_header, auto["id"])
    assert "ambiguous_date" in _codes(by_row[2])
    assert by_row[2]["preview"]["date_of_birth"] is None
    assert by_row[2]["preview"]["name"] == "आशा पाटील"
    assert "name_unusual_characters" not in _codes(by_row[2])
    assert by_row[3]["preview"]["date_of_birth"] == "1988-12-25"

    day_first = _validate(client, auth_header, auto, date_order="dmy")
    by_row = _rows(client, auth_header, day_first["id"])
    assert by_row[2]["preview"]["date_of_birth"] == "1990-04-03"
    _commit(client, auth_header, day_first)
    [asha] = _patients("+919000000041")
    assert asha.name == "आशा पाटील"


def test_xlsx_cells_are_read_as_text(client: TestClient, auth_header):
    book = Workbook()
    sheet = book.active
    sheet.append(HEADER)
    sheet.append(["09000000051", "Textcell", "Testpatient", datetime(1980, 5, 6), "F", None, None, None])
    sheet.append([9000000052, "Intcell", "Testpatient", "1981-01-01", "M", None, None, None])
    sheet.append([9000000053.0, "Wholefloat", "Testpatient", None, "M", None, None, None])
    sheet.append(["9000000055.0", "Textdecimal", "Testpatient", None, "M", None, None, None])
    sheet.append(["+91 9000000054", "राहुल", "जोशी", None, "M", None, None, None])
    buffer = io.BytesIO()
    book.save(buffer)
    uploaded = client.post(
        "/api/patient-imports",
        headers=auth_header,
        files={"file": ("patients.xlsx", buffer.getvalue(), "application/octet-stream")},
    )
    assert uploaded.status_code == 201, uploaded.text
    assert uploaded.json()["file_format"] == "xlsx"
    batch = _validate(client, auth_header, uploaded.json())
    by_row = _rows(client, auth_header, batch["id"])
    assert by_row[2]["preview"]["phone"] == "+919000000051"
    assert "phone_trunk_zero_removed" in _codes(by_row[2])
    assert by_row[2]["preview"]["date_of_birth"] == "1980-05-06"
    assert by_row[3]["preview"]["phone"] == "+919000000052"
    assert by_row[4]["preview"]["phone"] == "+919000000053"
    assert by_row[5]["classification"] == "invalid" and "phone_decimal_suffix" in _codes(by_row[5])
    assert by_row[6]["preview"]["name"] == "राहुल जोशी"


def test_shared_phone_keeps_separate_patients_without_guessing_the_contact(client: TestClient, auth_header, monkeypatch):
    batch = _import(
        client,
        auth_header,
        [
            _row("+91 9000000061", "Kavita", "Joshi", "1970-01-01 00:00:00", "F"),
            _row("+91 9000000061", "Rohan", "Joshi", "2001-01-01 00:00:00", "M"),
            _row("+91 9000000061", "Ira", "Joshi", "2012-01-01 00:00:00", "F"),
            _row("+91 9000000062", "Solo", "Patient"),
        ],
    )
    summary = batch["summary"]
    assert summary["to_create"] == 4
    assert summary["shared_phone_rows"] == 3
    assert summary["households"] == 1 and summary["households_needing_contact"] == 1
    blocked = client.post(
        f"/api/patient-imports/{batch['id']}/commit",
        headers=auth_header,
        json={"confirm": True, "expected_create": 4, "expected_update": 0},
    )
    assert blocked.status_code == 409
    assert "WhatsApp contact" in blocked.json()["detail"]
    assert _count(Patient) == 0

    households = client.get(f"/api/patient-imports/{batch['id']}/households", headers=auth_header).json()
    assert households["total"] == 1
    assert households["items"][0]["decision"] is None
    assert len(households["items"][0]["members"]) == 3
    batch = _bulk_household_contacts(client, auth_header, batch, expected=1)
    assert batch["summary"]["household_contacts_to_create"] == 1
    _commit(client, auth_header, batch)

    on_phone = _patients("+919000000061")
    family = [patient for patient in on_phone if patient.source == "import"]
    [contact] = [patient for patient in on_phone if patient.source == "household_contact"]
    assert [patient.name for patient in family] == ["Ira Joshi", "Kavita Joshi", "Rohan Joshi"]
    assert all(patient.is_primary_contact is False for patient in family)
    assert contact.is_primary_contact is True and contact.name == "Household WhatsApp contact"
    [solo] = _patients("+919000000062")
    assert solo.is_primary_contact is True

    sent: list[dict] = []
    monkeypatch.setattr(
        "app.services.whatsapp.meta_whatsapp_service.MetaWhatsAppService._send",
        lambda self, payload: sent.append(payload) or SentMessage(whatsapp_message_id=f"wamid.out.{len(sent)}"),
    )
    with SessionLocal() as db:
        ConversationService().ingest_inbound(
            db,
            {"id": "wamid.in.family", "from": "919000000061", "type": "text", "text": {"body": "Hello"}},
            {"919000000061": "Joshi Home"},
        )
        inbound = db.query(Message).filter(Message.whatsapp_message_id == "wamid.in.family").one()
        assert inbound.patient_id == contact.id
        assert get_patient_by_phone(db, "+919000000061").id == contact.id
        assert overview(db)["total_patients"] == 4
    assert len(_patients("+919000000061")) == 4


def test_household_member_can_be_chosen_as_the_contact(client: TestClient, auth_header):
    batch = _import(
        client,
        auth_header,
        [_row("+91 9000000071", "Anil", "Rao"), _row("+91 9000000071", "Sneha", "Rao")],
    )
    members = client.get(f"/api/patient-imports/{batch['id']}/households", headers=auth_header).json()["items"][0]["members"]
    sneha_row = next(member for member in members if member["name"] == "Sneha Rao")
    response = client.post(
        f"/api/patient-imports/{batch['id']}/households/contact",
        headers=auth_header,
        json={"phone": "+919000000071", "row_id": sneha_row["row_id"]},
    )
    assert response.status_code == 200, response.text
    batch = response.json()
    assert batch["summary"]["households_needing_contact"] == 0
    assert batch["summary"]["households_with_member_contact"] == 1
    _commit(client, auth_header, batch)
    anil, sneha = _patients("+919000000071")
    assert sneha.is_primary_contact is True and anil.is_primary_contact is False
    assert client.post(f"/api/patients/{anil.id}/primary-contact", headers=auth_header).status_code == 409
    assert len(_patients("+919000000071")) == 2


def test_legacy_household_without_contact_is_never_guessed(client: TestClient, auth_header, monkeypatch):
    with SessionLocal() as db:
        for name in ("Legacy One", "Legacy Two"):
            db.add(Patient(name=name, phone_number="+919000000075", is_primary_contact=False, source="import"))
        db.commit()
    monkeypatch.setattr(
        "app.services.whatsapp.meta_whatsapp_service.MetaWhatsAppService._send",
        lambda self, payload: SentMessage(whatsapp_message_id="wamid.out.legacy"),
    )
    with SessionLocal() as db:
        ConversationService().ingest_inbound(
            db,
            {"id": "wamid.in.legacy", "from": "919000000075", "type": "text", "text": {"body": "Hi"}},
            {"919000000075": "Someone"},
        )
        writer = get_patient_by_phone(db, "+919000000075")
        assert writer.source == "whatsapp" and writer.name == "Someone"
        inbound = db.query(Message).filter(Message.whatsapp_message_id == "wamid.in.legacy").one()
        assert inbound.patient_id == writer.id
    legacy = [patient for patient in _patients("+919000000075") if patient.source == "import"]
    one, two = legacy
    assert client.post(f"/api/patients/{one.id}/primary-contact", headers=auth_header).status_code == 409


def test_existing_whatsapp_contact_is_not_overwritten(client: TestClient, auth_header, monkeypatch):
    monkeypatch.setattr(
        "app.services.whatsapp.meta_whatsapp_service.MetaWhatsAppService._send",
        lambda self, payload: SentMessage(whatsapp_message_id="wamid.out.reply"),
    )
    with SessionLocal() as db:
        ConversationService().ingest_inbound(
            db,
            {"id": "wamid.in.contact", "from": "919000000081", "type": "text", "text": {"body": "Hi"}},
            {"919000000081": "Neha"},
        )
        contact_id = get_patient_by_phone(db, "+919000000081").id
    monkeypatch.setattr(
        "app.services.whatsapp.meta_whatsapp_service.MetaWhatsAppService._send",
        lambda self, payload: (_ for _ in ()).throw(AssertionError("sent during import")),
    )

    batch = _import(client, auth_header, [_row("+91 9000000081", "Neha", "Kapoor", gender="F")])
    by_row = _rows(client, auth_header, batch["id"])
    row = by_row[2]
    assert row["classification"] == "conflict"
    assert "existing_phone_name_mismatch" in _codes(row)
    assert "incoming WhatsApp message" in row["issues"][-1]["message"]
    final = _commit(client, auth_header, batch)
    assert final["created_count"] == 0
    [contact] = _patients("+919000000081")
    assert contact.id == contact_id
    assert contact.name == "Neha"
    assert contact.gender is None

    second = _import(client, auth_header, [_row("+91 9000000081", "Neha", "Kapoor", gender="F"), _row("+91 9000000082", "Other", "Person")])
    conflict_id = _rows(client, auth_header, second["id"])[2]["id"]
    resolved = client.post(
        f"/api/patient-imports/{second['id']}/rows/{conflict_id}/resolution",
        headers=auth_header,
        json={"resolution": "import_as_new"},
    )
    assert resolved.status_code == 200, resolved.text
    second = client.get(f"/api/patient-imports/{second['id']}", headers=auth_header).json()
    assert second["summary"]["to_create"] == 2
    _commit(client, auth_header, second)
    patients = _patients("+919000000081")
    assert {patient.name for patient in patients} == {"Neha", "Neha Kapoor"}
    imported = next(patient for patient in patients if patient.name == "Neha Kapoor")
    assert imported.is_primary_contact is False
    with SessionLocal() as db:
        assert get_patient_by_phone(db, "+919000000081").id == contact_id


def test_safe_update_only_fills_blank_fields(client: TestClient, auth_header):
    existing = _manual_patient(client, auth_header, "Pooja Shah", "+919000000091")
    client.patch(f"/api/patients/{existing['id']}", headers=auth_header, json={"email": "kept@example.test"})
    batch = _import(
        client,
        auth_header,
        [_row("+91 9000000091", "POOJA", "shah", "1992-07-08 00:00:00", "F", email="other@example.test")],
    )
    assert batch["summary"]["safe_update"] == 1 and batch["summary"]["to_update"] == 1
    _commit(client, auth_header, batch)
    [pooja] = _patients("+919000000091")
    assert pooja.name == "Pooja Shah"
    assert pooja.email == "kept@example.test"
    assert pooja.date_of_birth.isoformat() == "1992-07-08"
    assert pooja.gender == "female"


def test_consent_columns_are_refused_by_default(client: TestClient, auth_header):
    rows = [_row("+91 9000000099", "Consent", "Column") + ["Yes", "2021-03-15", "Registration form", "Form 1"]]
    uploaded = _upload(client, auth_header, _csv(rows, CONSENT_HEADER)).json()
    assert "consent_status" not in uploaded["column_mapping"]
    assert "consent_status" not in uploaded["target_fields"]
    refused = client.post(
        f"/api/patient-imports/{uploaded['id']}/validate", headers=auth_header, json={"mapping": CONSENT_MAPPING}
    )
    assert refused.status_code == 400
    assert "Consent columns cannot be imported" in refused.json()["detail"]
    batch = _validate(client, auth_header, uploaded)
    assert batch["summary"]["consent_review"] == 1 and batch["summary"]["consent_grant"] == 0
    _commit(client, auth_header, batch)
    assert _count(PatientOptIn) == 0
    assert _count(PatientConsentEvent) == 0


def test_historical_consent_dates_and_evidence_are_preserved(client: TestClient, auth_header, consent_import):
    rows = [
        _row("+91 9000000101", "Dated", "Consent") + ["Yes", "2021-03-15", "Registration form", "Form 2021/118"],
        _row("+91 9000000102", "Undated", "Consent") + ["yes", "", "", "Signed WhatsApp consent slip"],
        _row("+91 9000000103", "Noevidence", "Consent") + ["Yes", "2021-03-15", "", ""],
        _row("+91 9000000104", "Ambiguous", "Consent") + ["Yes", "03/04/2021", "Registration form", "Form 7"],
        _row("+91 9000000105", "Blank", "Consent") + ["", "", "", ""],
        _row("+91 9000000106", "Withdrew", "Consent") + ["No", "2022-01-10", "Front desk", "Asked to stop"],
        _row("+91 9000000107", "Unclear", "Consent") + ["maybe", "", "Front desk", ""],
    ]
    batch = _import(client, auth_header, rows, header=CONSENT_HEADER, mapping=CONSENT_MAPPING)
    summary = batch["summary"]
    assert summary["consent_grant"] == 2
    assert summary["consent_withdraw"] == 1
    assert summary["consent_review"] == 4
    by_row = _rows(client, auth_header, batch["id"])
    assert "consent_evidence_missing" in _codes(by_row[4])
    assert "ambiguous_date" in _codes(by_row[5])
    assert "consent_date_unknown" in _codes(by_row[3])
    _commit(client, auth_header, batch)

    with SessionLocal() as db:
        def consent(phone):
            patient = db.query(Patient).filter(Patient.phone_number == phone).one()
            return db.query(PatientOptIn).filter(PatientOptIn.patient_id == patient.id).one_or_none()

        dated = consent("+919000000101")
        assert dated.opted_in is True and dated.opted_out_at is None
        stamp = dated.consent_timestamp.replace(tzinfo=dated.consent_timestamp.tzinfo or UTC)
        assert stamp == datetime(2021, 3, 14, 18, 30, tzinfo=UTC)
        assert dated.consent_source == "Registration form"
        assert dated.consent_evidence == "Form 2021/118"
        assert dated.import_batch_id == batch["id"]
        undated = consent("+919000000102")
        assert undated.opted_in is True and undated.consent_timestamp is None
        assert undated.consent_evidence == "Signed WhatsApp consent slip"
        for phone in ("+919000000103", "+919000000104", "+919000000105", "+919000000107"):
            assert consent(phone) is None
        withdrew = consent("+919000000106")
        assert withdrew.opted_in is False
        out = withdrew.opted_out_at.replace(tzinfo=withdrew.opted_out_at.tzinfo or UTC)
        assert out == datetime(2022, 1, 9, 18, 30, tzinfo=UTC)
        events = {row.event for row in db.query(PatientConsentEvent).all()}
        assert events == {"historical_opt_in", "historical_opt_out"}
        assert audience_count(db, "all_opted_in") == 2


def test_household_consent_does_not_make_members_campaign_recipients(client: TestClient, auth_header, consent_import):
    rows = [
        _row("+91 9000000111", "Mother", "Iyer") + ["Yes", "2020-05-05", "Registration form", "Form 1"],
        _row("+91 9000000111", "Son", "Iyer") + ["Yes", "2020-05-05", "Registration form", "Form 2"],
    ]
    batch = _import(client, auth_header, rows, header=CONSENT_HEADER, mapping=CONSENT_MAPPING)
    batch = _bulk_household_contacts(client, auth_header, batch, expected=1)
    _commit(client, auth_header, batch)
    with SessionLocal() as db:
        assert db.query(PatientOptIn).filter(PatientOptIn.opted_in.is_(True)).count() == 2
        assert audience_count(db, "all_opted_in") == 0


def test_existing_opt_out_is_never_reversed(client: TestClient, auth_header, consent_import):
    existing = _manual_patient(client, auth_header, "Stopped Patient", "+919000000121")
    assert client.post(f"/api/patients/{existing['id']}/opt-out", headers=auth_header).status_code == 200
    rows = [
        _row("+91 9000000121", "Stopped", "Patient") + ["Yes", "2019-01-01", "Registration form", "Form 9"],
        _row("+91 9000000121", "Family", "Member") + ["Yes", "2019-01-01", "Registration form", "Form 10"],
    ]
    batch = _import(client, auth_header, rows, header=CONSENT_HEADER, mapping=CONSENT_MAPPING)
    by_row = _rows(client, auth_header, batch["id"])
    assert by_row[2]["classification"] == "safe_update"
    assert "consent_not_applied_opt_out" in _codes(by_row[2])
    member_id = by_row[3]["id"]
    client.post(
        f"/api/patient-imports/{batch['id']}/rows/{member_id}/resolution",
        headers=auth_header,
        json={"resolution": "import_as_new"},
    )
    batch = client.get(f"/api/patient-imports/{batch['id']}", headers=auth_header).json()
    assert batch["summary"]["consent_to_apply"] == 0
    _commit(client, auth_header, batch)

    with SessionLocal() as db:
        stopped = db.query(PatientOptIn).filter(PatientOptIn.patient_id == existing["id"]).one()
        assert stopped.opted_in is False and stopped.opted_out_at is not None
        assert stopped.import_batch_id is None
        member = db.query(Patient).filter(Patient.name == "Family Member").one()
        assert db.query(PatientOptIn).filter(PatientOptIn.patient_id == member.id).one_or_none() is None
        events = [row.event for row in db.query(PatientConsentEvent).filter(PatientConsentEvent.import_batch_id == batch["id"])]
        assert sorted(events) == ["historical_opt_in_not_applied", "historical_opt_in_not_applied"]
        assert audience_count(db, "all_opted_in") == 0


def test_reimporting_does_not_duplicate_records(client: TestClient, auth_header):
    rows = [_row("+91 9000000131", "Repeat", "One"), _row("+91 9000000132", "Repeat", "Two")]
    content = _csv(rows)
    first = _upload(client, auth_header, content)
    _commit(client, auth_header, _validate(client, auth_header, first.json()))

    again = _upload(client, auth_header, content)
    assert again.status_code == 409

    edited = _csv(rows + [_row("+91 9000000133", "Repeat", "Three")])
    second = _validate(client, auth_header, _upload(client, auth_header, edited).json())
    assert second["summary"]["safe_update"] == 2
    assert second["summary"]["unchanged"] == 2
    assert second["summary"]["to_create"] == 1
    final = _commit(client, auth_header, second)
    assert final["created_count"] == 1 and final["unchanged_count"] == 2
    assert _count(Patient) == 3

    replay = client.post(
        f"/api/patient-imports/{second['id']}/commit",
        headers=auth_header,
        json={"confirm": True, "expected_create": 1, "expected_update": 0},
    )
    assert replay.status_code == 409
    assert _count(Patient) == 3


def test_commit_requires_matching_confirmation(client: TestClient, auth_header):
    batch = _import(client, auth_header, [_row("+91 9000000141", "Confirm", "Me")])
    wrong = client.post(
        f"/api/patient-imports/{batch['id']}/commit",
        headers=auth_header,
        json={"confirm": True, "expected_create": 5, "expected_update": 0},
    )
    assert wrong.status_code == 409
    unconfirmed = client.post(
        f"/api/patient-imports/{batch['id']}/commit",
        headers=auth_header,
        json={"confirm": False, "expected_create": 1, "expected_update": 0},
    )
    assert unconfirmed.status_code == 400
    assert _count(Patient) == 0


def test_discard_removes_staged_values(client: TestClient, auth_header):
    batch = _import(client, auth_header, [_row("+91 9000000151", "Discard", "Me")])
    discarded = client.post(f"/api/patient-imports/{batch['id']}/discard", headers=auth_header)
    assert discarded.status_code == 200 and discarded.json()["status"] == "discarded"
    assert client.get(f"/api/patient-imports/{batch['id']}/rows", headers=auth_header).json()["total"] == 0
    assert _count(Patient) == 0


def test_rollback_preserves_records_with_linked_activity(client: TestClient, auth_header):
    existing = _manual_patient(client, auth_header, "Pre Existing", "+919000000161")
    rows = [
        _row("+91 9000000162", "Booked", "Patient"),
        _row("+91 9000000163", "Edited", "Patient"),
        _row("+91 9000000164", "Untouched", "Patient") + [],
        _row("+91 9000000161", "Pre", "Existing", "1960-02-02 00:00:00", "M"),
    ]
    batch = _import(client, auth_header, rows)
    _commit(client, auth_header, batch)
    [booked] = _patients("+919000000162")
    [edited] = _patients("+919000000163")
    start = next_valid_start(datetime.now(UTC) + timedelta(days=3))
    appointment = client.post(
        "/api/appointments",
        headers=auth_header,
        json={
            "patient_id": booked.id,
            "appointment_type": "ent_consultation",
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(minutes=30)).isoformat(),
        },
    )
    assert appointment.status_code == 201, appointment.text
    assert client.patch(f"/api/patients/{edited.id}", headers=auth_header, json={"status": "inactive"}).status_code == 200

    response = client.post(f"/api/patient-imports/{batch['id']}/rollback", headers=auth_header, json={"confirm": True})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "rolled_back"
    assert result["rollback_summary"]["outcomes"] == {"deleted": 1, "kept": 2, "reverted": 1}
    assert result["rollback_summary"]["kept_because"] == {"appointments": 1, "edited since import": 1}

    assert _patients("+919000000164") == []
    assert len(_patients("+919000000162")) == 1
    assert len(_patients("+919000000163")) == 1
    with SessionLocal() as db:
        assert db.query(Appointment).filter(Appointment.patient_id == booked.id).count() == 1
        restored = db.get(Patient, existing["id"])
        assert restored.date_of_birth is None and restored.gender is None
        assert db.query(PatientOptIn).filter(PatientOptIn.patient_id == existing["id"]).one().opted_in is True
        assert db.get(PatientImportBatch, batch["id"]).rolled_back_by is not None
    by_row = _rows(client, auth_header, batch["id"])
    assert by_row[2]["result"] == "preserved"
    assert by_row[4]["result"] == "rolled_back"
    second = client.post(f"/api/patient-imports/{batch['id']}/rollback", headers=auth_header, json={"confirm": True})
    assert second.status_code == 409


def test_rollback_reverts_imported_consent_but_keeps_later_changes(client: TestClient, auth_header, consent_import):
    rows = [
        _row("+91 9000000171", "Consent", "Kept") + ["Yes", "2021-01-01", "Registration form", "Form A"],
        _row("+91 9000000172", "Consent", "Removed") + ["Yes", "2021-01-01", "Registration form", "Form B"],
    ]
    batch = _import(client, auth_header, rows, header=CONSENT_HEADER, mapping=CONSENT_MAPPING)
    _commit(client, auth_header, batch)
    [kept] = _patients("+919000000171")
    assert client.post(f"/api/patients/{kept.id}/opt-out", headers=auth_header).status_code == 200

    result = client.post(f"/api/patient-imports/{batch['id']}/rollback", headers=auth_header, json={"confirm": True}).json()
    assert result["rollback_summary"]["outcomes"] == {"deleted": 1, "kept": 1}
    assert result["rollback_summary"]["kept_because"] == {"consent changed outside this import": 1}
    with SessionLocal() as db:
        row = db.query(PatientOptIn).filter(PatientOptIn.patient_id == kept.id).one()
        assert row.opted_out_at is not None
        events = [event.event for event in db.query(PatientConsentEvent).filter(PatientConsentEvent.patient_id == kept.id)]
        assert "historical_opt_in" in events and "opt_out" in events
    assert _patients("+919000000172") == []


def test_purge_removes_copied_values_after_commit(client: TestClient, auth_header):
    batch = _import(client, auth_header, [_row("+91 9000000181", "Purge", "Me")])
    assert client.post(f"/api/patient-imports/{batch['id']}/purge-staging", headers=auth_header).status_code == 409
    _commit(client, auth_header, batch)
    assert client.post(f"/api/patient-imports/{batch['id']}/purge-staging", headers=auth_header).status_code == 200
    rows = _rows(client, auth_header, batch["id"])
    assert rows[2]["preview"] is None
    assert len(_patients("+919000000181")) == 1


def test_bulk_separates_different_birth_dates_after_preview(client: TestClient, auth_header):
    _manual_patient(client, auth_header, "Existing Contact", "+919000000202")
    rows = [
        _row("+91 9000000201", "Asha", "Rao", "1980-01-01 00:00:00"),
        _row("+91 9000000201", "Asha", "Rao", "2010-05-05 00:00:00"),
        _row("+91 9000000201", "Asha", "Rao", "1980-01-01 00:00:00"),
        _row("+91 9000000201", "Asha", "Rao", "NULL"),
        _row("+91 9000000202", "Ravi", "Shah", "1970-01-01 00:00:00"),
        _row("+91 9000000202", "Ravi", "Shah", "1999-01-01 00:00:00"),
        _row("+91 9000000203", "Kiran", "Das", "1990-03-03 00:00:00"),
        _row("+91 9000000203", "Kiran", "Das", "1990-03-03 00:00:00"),
    ]
    batch = _import(client, auth_header, rows)
    summary = batch["summary"]
    assert summary["duplicates_skipped"] == 2
    assert summary["awaiting_decision"] == 5
    assert summary["to_create"] == 1
    by_row = _rows(client, auth_header, batch["id"])
    assert "in_file_same_name_different_dob" in _codes(by_row[2])
    assert "in_file_same_name_different_dob" in _codes(by_row[3])
    assert "duplicate_in_file" in _codes(by_row[4])
    assert "in_file_same_name_dob_missing" in _codes(by_row[5])
    assert "duplicate_in_file" in _codes(by_row[9])

    preview = client.get(f"/api/patient-imports/{batch['id']}/bulk/separate-different-dob", headers=auth_header).json()
    assert preview["eligible_rows"] == 2 and preview["eligible_groups"] == 1
    assert preview["held_for_review"] == {"existing_patient_on_phone": 2, "missing_birth_date": 1}
    stale = client.post(
        f"/api/patient-imports/{batch['id']}/bulk/separate-different-dob",
        headers=auth_header,
        json={"confirm": True, "expected": 3},
    )
    assert stale.status_code == 409
    assert _rows(client, auth_header, batch["id"], view="separate") == {}
    applied = client.post(
        f"/api/patient-imports/{batch['id']}/bulk/separate-different-dob",
        headers=auth_header,
        json={"confirm": True, "expected": 2},
    )
    assert applied.status_code == 200, applied.text
    batch = applied.json()
    assert batch["summary"]["flagged_for_review"] == 2
    assert batch["summary"]["awaiting_decision"] == 3
    assert batch["summary"]["households_needing_contact"] == 1
    separate = _rows(client, auth_header, batch["id"], view="separate")
    assert set(separate) == {2, 3}
    assert all("in_file_same_name_different_dob" in _codes(row) for row in separate.values())

    duplicate_id = by_row[4]["id"]
    refused = client.post(
        f"/api/patient-imports/{batch['id']}/rows/{duplicate_id}/resolution",
        headers=auth_header,
        json={"resolution": "import_as_new"},
    )
    assert refused.status_code == 409

    batch = _bulk_household_contacts(client, auth_header, batch, expected=1)
    final = _commit(client, auth_header, batch)
    assert final["created_count"] == 3
    asha = [patient for patient in _patients("+919000000201") if patient.source == "import"]
    assert sorted(patient.date_of_birth.isoformat() for patient in asha) == ["1980-01-01", "2010-05-05"]
    assert {patient.review_reason for patient in asha} == {"same_name_phone_different_dob"}
    assert all(not patient.is_primary_contact for patient in asha)
    assert [patient.name for patient in _patients("+919000000202")] == ["Existing Contact"]
    assert len(_patients("+919000000203")) == 1

    skipped = _report(client, auth_header, batch["id"], "skipped")
    assert {int(line[0]) for line in skipped[1:]} == {4, 5, 6, 7, 9}
    review = _report(client, auth_header, batch["id"], "review")
    assert {int(line[0]) for line in review[1:]} == {2, 3}
    assert review[0][5] == "phone1" and review[1][5] == "'+91 9000000201"

    assert client.post(f"/api/patient-imports/{batch['id']}/purge-staging", headers=auth_header).status_code == 200
    after = _rows(client, auth_header, batch["id"])
    assert after[2]["preview"] is not None and after[3]["preview"] is not None
    assert after[4]["preview"] is None and after[8]["preview"] is None


def test_household_contacts_are_explicit_and_rolled_back_safely(client: TestClient, auth_header, monkeypatch):
    rows = [
        _row("+91 9000000211", "Meena", "Pillai"),
        _row("+91 9000000211", "Arun", "Pillai"),
        _row("+91 9000000212", "Gita", "Nair"),
        _row("+91 9000000212", "Hari", "Nair"),
    ]
    batch = _import(client, auth_header, rows)
    preview = client.get(f"/api/patient-imports/{batch['id']}/bulk/household-contacts", headers=auth_header).json()
    assert preview == {"households": 2, "patients": 4}
    stale = client.post(
        f"/api/patient-imports/{batch['id']}/bulk/household-contacts",
        headers=auth_header,
        json={"confirm": True, "expected": 1},
    )
    assert stale.status_code == 409
    batch = _bulk_household_contacts(client, auth_header, batch, expected=2)
    _commit(client, auth_header, batch)
    with SessionLocal() as db:
        contacts = db.query(Patient).filter(Patient.source == "household_contact").all()
        assert len(contacts) == 2 and all(contact.is_primary_contact for contact in contacts)
        assert overview(db)["total_patients"] == 4
        assert audience_count(db, "all_opted_in") == 0

    monkeypatch.setattr(
        "app.services.whatsapp.meta_whatsapp_service.MetaWhatsAppService._send",
        lambda self, payload: SentMessage(whatsapp_message_id="wamid.out.household"),
    )
    with SessionLocal() as db:
        ConversationService().ingest_inbound(
            db,
            {"id": "wamid.in.household", "from": "919000000211", "type": "text", "text": {"body": "Hello"}},
            {"919000000211": "Pillai"},
        )
    monkeypatch.setattr(
        "app.services.whatsapp.meta_whatsapp_service.MetaWhatsAppService._send",
        lambda self, payload: (_ for _ in ()).throw(AssertionError("sent during rollback")),
    )

    result = client.post(f"/api/patient-imports/{batch['id']}/rollback", headers=auth_header, json={"confirm": True}).json()
    outcomes = result["rollback_summary"]["outcomes"]
    assert outcomes == {"deleted": 4, "household_contact_deleted": 1, "household_contact_kept": 1}
    assert _patients("+919000000212") == []
    [kept] = _patients("+919000000211")
    assert kept.source == "household_contact"
    with SessionLocal() as db:
        assert db.query(Message).filter(Message.patient_id == kept.id).count() >= 1
