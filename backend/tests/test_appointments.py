from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.services.appointments.appointment_service import create_appointment

IST = ZoneInfo("Asia/Kolkata")


def _patient(client: TestClient, headers: dict[str, str], name: str, phone: str) -> str:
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
    return response.json()["id"]


def _book(
    client: TestClient,
    headers: dict[str, str],
    patient_id: str,
    start: datetime,
    *,
    minutes: int = 30,
    appointment_type: str = "rhinoplasty_consultation",
    notes: str = "Bring previous reports",
    status: str | None = None,
):
    body = {
        "patient_id": patient_id,
        "appointment_type": appointment_type,
        "start_time": start.isoformat(),
        "end_time": (start + timedelta(minutes=minutes)).isoformat(),
        "notes": notes,
    }
    if status is not None:
        body["status"] = status
    return client.post("/api/appointments", headers=headers, json=body)


def _clock(day_offset: int, hour: int, minute: int = 0) -> datetime:
    now = datetime.now(IST)
    return (now + timedelta(days=day_offset)).replace(hour=hour, minute=minute, second=0, microsecond=0)


def test_create_appointment_defaults_to_scheduled(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header, "Rachel Fernandes", "9876543210")
    start = _clock(1, 18, 30)
    created = _book(client, auth_header, patient_id, start, notes="  First visit  ")
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["patient_id"] == patient_id
    assert body["patient_name"] == "Rachel Fernandes"
    assert body["patient_phone"].endswith("9876543210")
    assert body["appointment_type"] == "rhinoplasty_consultation"
    assert body["status"] == "scheduled"
    assert body["notes"] == "First visit"
    assert body["calendar_event_id"] is None
    assert body["id"]
    stored_start = datetime.fromisoformat(body["start_time"].replace("Z", "+00:00"))
    assert stored_start.tzinfo is not None
    assert stored_start == start.astimezone(stored_start.tzinfo)
    fetched = client.get(f"/api/appointments/{body['id']}", headers=auth_header)
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["status"] == "scheduled"


def test_create_rejects_unknown_patient(client: TestClient, auth_header: dict[str, str]):
    start = _clock(1, 10)
    created = _book(client, auth_header, "00000000-0000-0000-0000-000000000000", start)
    assert created.status_code == 404, created.text
    assert created.json()["detail"] == "Choose a patient who is already on file."


def test_create_rejects_end_before_start(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header, "End Before Start", "9876543211")
    start = _clock(1, 11)
    created = _book(client, auth_header, patient_id, start, minutes=-15)
    assert created.status_code == 400, created.text
    assert created.json()["detail"] == "The end time must be after the start time."

    same = client.post(
        "/api/appointments",
        headers=auth_header,
        json={
            "patient_id": patient_id,
            "appointment_type": "follow_up",
            "start_time": start.isoformat(),
            "end_time": start.isoformat(),
        },
    )
    assert same.status_code == 400, same.text
    assert same.json()["detail"] == "The end time must be after the start time."


def test_create_rejects_time_without_timezone(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header, "No Zone", "9876543212")
    created = client.post(
        "/api/appointments",
        headers=auth_header,
        json={
            "patient_id": patient_id,
            "appointment_type": "ent_consultation",
            "start_time": "2026-10-15T18:30:00",
            "end_time": "2026-10-15T19:00:00",
        },
    )
    assert created.status_code == 400, created.text
    assert "start time" in created.json()["detail"]


def test_list_and_filter_appointments(client: TestClient, auth_header: dict[str, str]):
    rachel = _patient(client, auth_header, "Rachel Fernandes", "9876543213")
    other = _patient(client, auth_header, "Other Patient", "9876543214")
    today = _book(client, auth_header, rachel, _clock(0, 15), appointment_type="ent_consultation")
    upcoming = _book(client, auth_header, rachel, _clock(2, 10, 30), appointment_type="follow_up")
    completed = _book(client, auth_header, rachel, _clock(-3, 9), status="completed")
    cancelled = _book(client, auth_header, other, _clock(4, 16), status="cancelled")
    for response in (today, upcoming, completed, cancelled):
        assert response.status_code == 201, response.text

    listed = client.get("/api/appointments", headers=auth_header)
    assert listed.status_code == 200, listed.text
    payload = listed.json()
    assert payload["total"] == 4
    assert {item["id"] for item in payload["items"]} == {
        today.json()["id"],
        upcoming.json()["id"],
        completed.json()["id"],
        cancelled.json()["id"],
    }

    today_view = client.get("/api/appointments?view=today", headers=auth_header)
    assert today_view.status_code == 200, today_view.text
    assert [item["id"] for item in today_view.json()["items"]] == [today.json()["id"]]

    upcoming_view = client.get("/api/appointments?view=upcoming", headers=auth_header)
    assert upcoming_view.status_code == 200, upcoming_view.text
    upcoming_ids = {item["id"] for item in upcoming_view.json()["items"]}
    assert upcoming.json()["id"] in upcoming_ids
    assert completed.json()["id"] not in upcoming_ids
    assert cancelled.json()["id"] not in upcoming_ids

    completed_view = client.get("/api/appointments?view=completed", headers=auth_header)
    assert [item["id"] for item in completed_view.json()["items"]] == [completed.json()["id"]]

    cancelled_view = client.get("/api/appointments?view=cancelled", headers=auth_header)
    assert [item["id"] for item in cancelled_view.json()["items"]] == [cancelled.json()["id"]]

    by_status = client.get("/api/appointments?status=completed", headers=auth_header)
    assert [item["id"] for item in by_status.json()["items"]] == [completed.json()["id"]]

    on_date = _clock(2, 10, 30).date().isoformat()
    by_date = client.get(f"/api/appointments?on_date={on_date}", headers=auth_header)
    assert [item["id"] for item in by_date.json()["items"]] == [upcoming.json()["id"]]

    by_patient = client.get(f"/api/appointments?patient_id={other}", headers=auth_header)
    assert [item["patient_name"] for item in by_patient.json()["items"]] == ["Other Patient"]


def test_update_appointment_keeps_record_when_times_are_invalid(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header, "Update Me", "9876543215")
    start = _clock(3, 14)
    created = _book(client, auth_header, patient_id, start, appointment_type="ent_consultation", notes="Original")
    assert created.status_code == 201, created.text
    appointment_id = created.json()["id"]

    invalid = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"end_time": start.isoformat(), "notes": "Should not save"},
    )
    assert invalid.status_code == 400, invalid.text
    assert invalid.json()["detail"] == "The end time must be after the start time."
    unchanged = client.get(f"/api/appointments/{appointment_id}", headers=auth_header)
    assert unchanged.json()["notes"] == "Original"
    assert unchanged.json()["end_time"] == created.json()["end_time"]

    new_end = (start + timedelta(minutes=45)).isoformat()
    updated = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={
            "appointment_type": "follow_up",
            "notes": "Moved to a longer visit",
            "end_time": new_end,
        },
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["appointment_type"] == "follow_up"
    assert body["notes"] == "Moved to a longer visit"
    assert body["status"] == "scheduled"
    assert body["patient_id"] == patient_id


def test_cancel_appointment(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header, "Cancel Me", "9876543216")
    created = _book(client, auth_header, patient_id, _clock(5, 12))
    appointment_id = created.json()["id"]
    cancelled = client.post(f"/api/appointments/{appointment_id}/cancel", headers=auth_header)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"

    again = client.post(f"/api/appointments/{appointment_id}/cancel", headers=auth_header)
    assert again.status_code == 409, again.text
    assert again.json()["detail"] == "This appointment is already cancelled."

    fetched = client.get(f"/api/appointments/{appointment_id}", headers=auth_header)
    assert fetched.json()["status"] == "cancelled"
    upcoming = client.get("/api/appointments?view=upcoming", headers=auth_header)
    assert appointment_id not in {item["id"] for item in upcoming.json()["items"]}
    cancelled_view = client.get("/api/appointments?view=cancelled", headers=auth_header)
    assert appointment_id in {item["id"] for item in cancelled_view.json()["items"]}


def test_appointment_status_changes(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header, "Status Changes", "9876543217")
    created = _book(client, auth_header, patient_id, _clock(6, 9))
    appointment_id = created.json()["id"]
    assert created.json()["status"] == "scheduled"

    for status in ("confirmed", "rescheduled", "no_show", "completed"):
        updated = client.patch(
            f"/api/appointments/{appointment_id}",
            headers=auth_header,
            json={"status": status},
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["status"] == status

    fetched = client.get(f"/api/appointments/{appointment_id}", headers=auth_header)
    assert fetched.json()["status"] == "completed"


class _CalendarStub:
    def __init__(self) -> None:
        self.created: list[dict] = []
        self.updated: list[dict] = []
        self.cancelled: list[str] = []

    def check_availability(self, start_time: datetime, end_time: datetime) -> bool:
        return True

    def create_event(self, **kwargs) -> str:
        self.created.append(kwargs)
        return "gcal-event-1"

    def update_event(self, **kwargs) -> None:
        self.updated.append(kwargs)

    def cancel_event(self, *, calendar_event_id: str) -> None:
        self.cancelled.append(calendar_event_id)


def test_calendar_gateway_stores_returned_event_id(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header, "Calendar Later", "9876543218")
    start = _clock(7, 11)
    gateway = _CalendarStub()
    db = SessionLocal()
    try:
        appointment = create_appointment(
            db,
            patient_id=patient_id,
            appointment_type="ent_consultation",
            start_time=start,
            end_time=start + timedelta(minutes=20),
            notes="",
            status="scheduled",
            actor_id=None,
            calendar=gateway,
        )
        appointment_id = appointment.id
        assert appointment.calendar_event_id == "gcal-event-1"
        assert gateway.created[0]["appointment_id"] == appointment_id
        create_appointment(
            db,
            patient_id=patient_id,
            appointment_type="other",
            start_time=start + timedelta(hours=2),
            end_time=start + timedelta(hours=2, minutes=20),
            notes="",
            status="scheduled",
            actor_id=None,
        )
    finally:
        db.close()

    via_api = client.get(f"/api/appointments/{appointment_id}", headers=auth_header)
    assert via_api.status_code == 200, via_api.text
    assert via_api.json()["calendar_event_id"] == "gcal-event-1"
    plain = client.get("/api/appointments?patient_id=" + patient_id, headers=auth_header)
    without_calendar = [item for item in plain.json()["items"] if item["id"] != appointment_id]
    assert without_calendar[0]["calendar_event_id"] is None
