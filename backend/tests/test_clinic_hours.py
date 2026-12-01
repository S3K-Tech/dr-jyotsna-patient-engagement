from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.services.appointments.clinic_hours import is_valid_clinic_visit
from tests.test_appointments import _book, _patient

IST = ZoneInfo("Asia/Kolkata")


def _at(hour: int, minute: int = 0) -> datetime:
    return datetime(2027, 3, 15, hour, minute, tzinfo=IST)


def test_clinic_hours_accept_allowed_blocks_and_reject_the_break():
    assert is_valid_clinic_visit(_at(8), _at(10))
    assert is_valid_clinic_visit(_at(10), _at(11))
    assert is_valid_clinic_visit(_at(11, 15), _at(11, 45))
    assert is_valid_clinic_visit(_at(14, 45), _at(15))
    assert is_valid_clinic_visit(_at(18, 30), _at(19))
    assert is_valid_clinic_visit(_at(20, 45), _at(21))
    assert not is_valid_clinic_visit(_at(7, 45), _at(8, 15))
    assert not is_valid_clinic_visit(_at(8, 15), _at(8, 45))
    assert not is_valid_clinic_visit(_at(9), _at(10))
    assert not is_valid_clinic_visit(_at(10, 15), _at(10, 45))
    assert not is_valid_clinic_visit(_at(14, 45), _at(15, 15))
    assert not is_valid_clinic_visit(_at(15), _at(15, 30))
    assert not is_valid_clinic_visit(_at(16), _at(16, 30))
    assert not is_valid_clinic_visit(_at(21), _at(21, 15))


def test_api_rejects_break_times_and_defaults_new_clinic(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header, "Hours Patient", "9876500991")
    refused = _book(client, auth_header, patient_id, _at(16), minutes=30)
    assert refused.status_code == 400, refused.text
    assert "clinic appointment time" in refused.json()["detail"]

    created = _book(client, auth_header, patient_id, _at(11), minutes=30)
    assert created.status_code == 201, created.text
    assert created.json()["clinic_location"] == "new_clinic"

    old = client.post(
        "/api/appointments",
        headers=auth_header,
        json={
            "patient_id": patient_id,
            "appointment_type": "follow_up",
            "start_time": _at(18, 30).isoformat(),
            "end_time": _at(19).isoformat(),
            "clinic_location": "old_clinic",
        },
    )
    assert old.status_code == 201, old.text
    assert old.json()["clinic_location"] == "old_clinic"

    late = _book(client, auth_header, patient_id, _at(20, 45), minutes=15, appointment_type="follow_up")
    assert late.status_code == 201, late.text
