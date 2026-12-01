"""Appointment types, custom Other names, and punctual WhatsApp wording.

These tests do not contact WhatsApp. Template text is rendered locally.
"""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.services.appointments.appointment_service import create_appointment
from app.services.appointments.lifecycle_template import (
    punctual_visit_note,
    render_lifecycle_body,
)
from app.services.appointments.reminder_template import reminder_body_values
from app.services.appointments.type_catalog import DEFAULT_DURATION_MINUTES, display_label

IST = ZoneInfo("Asia/Kolkata")

APPOINTMENT_TYPES = [
    "ent_consultation",
    "rhinoplasty_consultation",
    "follow_up",
    "audiogram",
    "post_op_visit",
    "allergy_test",
    "hearing_aid_trial",
    "rhinoplasty_simulation",
    "surgery",
    "other",
]


def _patient(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post(
        "/api/patients",
        headers=headers,
        json={
            "name": "Type Coverage",
            "phone_number": "9876500801",
            "opt_in": True,
            "consent_source": "In clinic",
            "segment_slugs": [],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _book(client, headers, patient_id, kind, start, *, custom_type_name=""):
    return client.post(
        "/api/appointments",
        headers=headers,
        json={
            "patient_id": patient_id,
            "appointment_type": kind,
            "custom_type_name": custom_type_name,
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(minutes=30)).isoformat(),
            "notes": "",
        },
    )


def test_every_appointment_type_can_be_booked(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header)
    for index, kind in enumerate(APPOINTMENT_TYPES, start=1):
        start = datetime(2027, 6, index, 10, 0, tzinfo=IST)
        custom = "CT Scan Review" if kind == "other" else ""
        created = _book(client, auth_header, patient_id, kind, start, custom_type_name=custom)
        assert created.status_code == 201, created.text
        body = created.json()
        assert body["appointment_type"] == kind
        assert body["custom_type_name"] == custom
        assert datetime.fromisoformat(body["start_time"].replace("Z", "+00:00")).astimezone(IST).minute == 0

    settings = client.get("/api/appointments/settings", headers=auth_header)
    assert settings.status_code == 200, settings.text
    stored = {row["appointment_type"]: row["duration_minutes"] for row in settings.json()}
    assert set(APPOINTMENT_TYPES) <= set(stored)
    assert stored["follow_up"] == DEFAULT_DURATION_MINUTES["follow_up"]
    assert stored["surgery"] == 60


def test_other_requires_a_custom_name_and_reschedule_keeps_it(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header)
    start = datetime(2027, 7, 2, 12, 15, tzinfo=IST)
    missing = _book(client, auth_header, patient_id, "other", start)
    assert missing.status_code == 400, missing.text
    assert missing.json()["detail"] == "Enter a name for this appointment."

    created = _book(client, auth_header, patient_id, "other", start, custom_type_name="  CT Scan Review  ")
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["custom_type_name"] == "CT Scan Review"
    assert display_label(body["appointment_type"], body["custom_type_name"]) == "CT Scan Review"

    moved_start = datetime(2027, 7, 9, 12, 45, tzinfo=IST)
    moved = client.patch(
        f"/api/appointments/{body['id']}",
        headers=auth_header,
        json={
            "start_time": moved_start.isoformat(),
            "end_time": (moved_start + timedelta(minutes=30)).isoformat(),
        },
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["status"] == "rescheduled"
    assert moved.json()["appointment_type"] == "other"
    assert moved.json()["custom_type_name"] == "CT Scan Review"

    renamed = client.patch(
        f"/api/appointments/{body['id']}",
        headers=auth_header,
        json={"appointment_type": "surgery", "custom_type_name": "CT Scan Review"},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["appointment_type"] == "surgery"
    assert renamed.json()["custom_type_name"] == ""


def test_existing_irregular_other_visit_is_not_rewritten(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header)
    start = datetime(2027, 8, 4, 13, 7, tzinfo=IST)
    end = start + timedelta(minutes=37)
    db = SessionLocal()
    try:
        appointment = create_appointment(
            db,
            patient_id=patient_id,
            appointment_type="ent_consultation",
            start_time=datetime(2027, 8, 4, 13, 0, tzinfo=IST),
            end_time=datetime(2027, 8, 4, 13, 30, tzinfo=IST),
            notes="Original",
            status="scheduled",
            actor_id=None,
        )
        appointment.appointment_type = "other"
        appointment.custom_type_name = ""
        appointment.start_time = start.astimezone(UTC)
        appointment.end_time = end.astimezone(UTC)
        db.commit()
        appointment_id = appointment.id
    finally:
        db.close()

    updated = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"notes": "Original still"},
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["appointment_type"] == "other"
    assert body["custom_type_name"] == ""
    assert body["notes"] == "Original still"
    stored_start = datetime.fromisoformat(body["start_time"].replace("Z", "+00:00")).astimezone(IST)
    stored_end = datetime.fromisoformat(body["end_time"].replace("Z", "+00:00")).astimezone(IST)
    assert (stored_start.hour, stored_start.minute) == (13, 7)
    assert (stored_end.hour, stored_end.minute) == (13, 44)


def test_whatsapp_wording_does_not_ask_patients_to_arrive_early():
    assert punctual_visit_note("Please arrive 10 minutes before your appointment.") == (
        "Please be on time for your appointment."
    )
    assert punctual_visit_note("Kindly arrive 15 minutes before your appointment.") == (
        "Please be on time for your appointment."
    )
    assert punctual_visit_note("Arrive 10 minutes early.") == "Please be on time for your appointment."
    assert punctual_visit_note("Please be on time for your appointment.") == "Please be on time for your appointment."
    assert punctual_visit_note("Bring previous reports.") == "Bring previous reports."

    template = SimpleNamespace(
        components=[
            {
                "type": "BODY",
                "text": "Hello {{1}}. Your visit is on {{2}} at {{3}} with {{4}}. {{5}} It is a {{6}}.",
            }
        ],
        body_preview="",
    )
    start = datetime(2027, 11, 26, 15, 30, tzinfo=IST)
    body = render_lifecycle_body(
        template,
        "booked",
        patient_name="Meera Shah",
        clinic_name="Dr. Jyotsna Jagtap ENT Hospital",
        start=start,
        instructions="Please arrive 10 minutes before your appointment.",
        contact_phone="+91 20 0000 0000",
        appointment_type="other",
        custom_type_name="CT Scan Review",
    )
    lowered = body.lower()
    assert "CT Scan Review" in body
    assert "Please be on time for your appointment." in body
    assert "arrive" not in lowered
    assert "minutes before" not in lowered
    assert "minutes early" not in lowered
    assert "{{" not in body

    reminder = SimpleNamespace(
        components=[{"type": "BODY", "text": "{{1}} {{2}} {{3}} {{4}} {{5}}"}],
        body_preview="",
    )
    values = reminder_body_values(
        reminder,
        patient=SimpleNamespace(name="Meera Shah"),
        appointment=SimpleNamespace(
            appointment_type="other",
            custom_type_name="CT Scan Review",
            start_time=start,
        ),
        clinic_name="Clinic",
    )
    assert values[-1] == "CT Scan Review"
    assert "arrive" not in " ".join(values).lower()
