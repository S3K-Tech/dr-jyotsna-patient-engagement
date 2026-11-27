"""Rest buffers, closures, and one-winner booking on the existing appointments table."""

import threading
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.models.appointment import Appointment
from app.models.appointment_reminder import AppointmentReminder
from app.models.audit import AuditLog
from app.models.consultation_request import ConsultationRequest
from tests.test_appointments import _book, _patient

IST = ZoneInfo("Asia/Kolkata")
UTC = timezone.utc


def _at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, day, hour, minute, tzinfo=IST)


def _block(client: TestClient, headers: dict[str, str], start: datetime, end: datetime, kind: str = "unavailable", reason: str = "Maintenance"):
    return client.post(
        "/api/appointments/blocks",
        headers=headers,
        json={"kind": kind, "start_time": start.isoformat(), "end_time": end.isoformat(), "reason": reason},
    )


def test_buffer_overlap_rejects_and_touching_boundaries_are_allowed(client: TestClient, auth_header):
    first = _patient(client, auth_header, "Morning Visit", "9876500101")
    second = _patient(client, auth_header, "Later Visit", "9876500102")
    # 09:00–10:00 occupies 08:00–11:00. Touching 11:00 is allowed.
    created = _book(client, auth_header, first, _at(16, 9), minutes=60)
    assert created.status_code == 201, created.text

    adjacent = _book(client, auth_header, second, _at(16, 10), minutes=60)
    assert adjacent.status_code == 409, adjacent.text
    assert adjacent.json()["detail"] == "That time overlaps another appointment, including the rest buffer."

    inside_buffer = _book(client, auth_header, second, _at(16, 10, 30), minutes=60)
    assert inside_buffer.status_code == 409, inside_buffer.text

    touching = _book(client, auth_header, second, _at(16, 12), minutes=60)
    assert touching.status_code == 201, touching.text
    with SessionLocal() as db:
        assert db.query(Appointment).count() == 2


def test_manual_block_and_closure_reject_overlapping_visits(client: TestClient, auth_header):
    patient_id = _patient(client, auth_header, "Blocked Day", "9876500103")
    block = _block(client, auth_header, _at(17, 8, 30), _at(17, 8, 45), reason="Equipment check")
    assert block.status_code == 201, block.text
    blocked = _book(client, auth_header, patient_id, _at(17, 9), minutes=60)
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["detail"] == "That time is marked unavailable."

    # The visit occupies through 11:00, so a block that starts at 11:00 does not overlap.
    clear = _book(client, auth_header, patient_id, _at(18, 9), minutes=60)
    assert clear.status_code == 201, clear.text
    edge = _block(client, auth_header, _at(18, 11), _at(18, 12), reason="After the buffer")
    assert edge.status_code == 201, edge.text

    closure = _block(client, auth_header, _at(19, 0), _at(20, 0), kind="closure", reason="Festival")
    assert closure.status_code == 201, closure.text
    closed = _book(client, auth_header, patient_id, _at(19, 9), minutes=60)
    assert closed.status_code == 409, closed.text
    assert closed.json()["detail"] == "The clinic is closed during that time."
    next_day = _book(client, auth_header, patient_id, _at(20, 9), minutes=60)
    assert next_day.status_code == 201, next_day.text


def test_cancelled_appointment_releases_the_slot_and_completed_still_blocks(client: TestClient, auth_header):
    patient_id = _patient(client, auth_header, "Cancel Slot", "9876500104")
    other = _patient(client, auth_header, "Next Patient", "9876500105")
    created = _book(client, auth_header, patient_id, _at(21, 9), minutes=60)
    appointment_id = created.json()["id"]
    refused = _book(client, auth_header, other, _at(21, 9), minutes=60)
    assert refused.status_code == 409, refused.text

    cancelled = client.post(f"/api/appointments/{appointment_id}/cancel", headers=auth_header)
    assert cancelled.status_code == 200, cancelled.text
    rebooked = _book(client, auth_header, other, _at(21, 9), minutes=60)
    assert rebooked.status_code == 201, rebooked.text

    done = _book(client, auth_header, patient_id, _at(22, 9), minutes=60, status="completed")
    assert done.status_code == 201, done.text
    still_blocked = _book(client, auth_header, other, _at(22, 9, 30), minutes=30)
    assert still_blocked.status_code == 409, still_blocked.text


def test_failed_reschedule_keeps_the_visit_and_its_reminders(client: TestClient, auth_header):
    # The visit has to stay in the future. A past start is marked not applicable on read.
    day = datetime.now(IST).date() + timedelta(days=20)
    def at(hour: int) -> datetime:
        return datetime(day.year, day.month, day.day, hour, tzinfo=IST)

    patient_id = _patient(client, auth_header, "Stay Put", "9876500106")
    other = _patient(client, auth_header, "Already There", "9876500107")
    original = _book(client, auth_header, patient_id, at(14), minutes=60)
    assert original.status_code == 201, original.text
    appointment_id = original.json()["id"]
    other_visit = _book(client, auth_header, other, at(9), minutes=60)
    assert other_visit.status_code == 201, other_visit.text
    before = {item["window"]: item["scheduled_for"] for item in original.json()["reminders"]}
    assert set(before) == {"24h", "1h"}

    moved = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"start_time": at(10).isoformat(), "end_time": at(11).isoformat(), "status": "rescheduled"},
    )
    assert moved.status_code == 409, moved.text
    kept = client.get(f"/api/appointments/{appointment_id}", headers=auth_header).json()
    assert kept["start_time"] == original.json()["start_time"]
    assert kept["end_time"] == original.json()["end_time"]
    assert kept["status"] == "scheduled"
    after = {item["window"]: item["scheduled_for"] for item in kept["reminders"]}
    assert after == before
    assert all(item["status"] == "Scheduled" for item in kept["reminders"])

    shifted = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"start_time": at(16).isoformat(), "end_time": at(17).isoformat(), "status": "rescheduled"},
    )
    assert shifted.status_code == 200, shifted.text
    assert shifted.json()["status"] == "rescheduled"
    new_times = {item["window"]: item["scheduled_for"] for item in shifted.json()["reminders"]}
    assert new_times != before
    with SessionLocal() as db:
        actions = [
            row.action
            for row in db.query(AuditLog).filter(AuditLog.entity_type == "appointment", AuditLog.entity_id == appointment_id)
        ]
        assert "appointment.created" in actions
        assert "appointment.updated" in actions
        reminders = db.query(AppointmentReminder).filter(AppointmentReminder.appointment_id == appointment_id).all()
        assert {row.window for row in reminders} == {"24h", "1h"}
        assert all(row.status == "scheduled" for row in reminders)


def test_confirm_rechecks_availability_and_leaves_the_original_when_it_fails(client: TestClient, auth_header):
    patient_id = _patient(client, auth_header, "Confirm Me", "9876500108")
    created = _book(client, auth_header, patient_id, _at(24, 9), minutes=60)
    appointment_id = created.json()["id"]
    opened = client.put(
        "/api/appointments/settings/rhinoplasty_consultation",
        headers=auth_header,
        json={"duration_minutes": 60, "buffer_before_minutes": 0, "buffer_after_minutes": 0},
    )
    assert opened.status_code == 200, opened.text
    # With no buffer the visit occupies 09:00–10:00, so a closure may start at 10:00.
    closure = _block(client, auth_header, _at(24, 10), _at(24, 11), kind="closure", reason="Late morning closure")
    assert closure.status_code == 201, closure.text
    restored = client.put(
        "/api/appointments/settings/rhinoplasty_consultation",
        headers=auth_header,
        json={"duration_minutes": 30, "buffer_before_minutes": 60, "buffer_after_minutes": 60},
    )
    assert restored.status_code == 200, restored.text
    confirmed = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"status": "confirmed"},
    )
    assert confirmed.status_code == 409, confirmed.text
    assert confirmed.json()["detail"] == "The clinic is closed during that time."
    kept = client.get(f"/api/appointments/{appointment_id}", headers=auth_header).json()
    assert kept["status"] == "scheduled"
    assert kept["start_time"] == created.json()["start_time"]


def test_clinic_time_is_stored_as_utc(client: TestClient, auth_header):
    patient_id = _patient(client, auth_header, "Kolkata Clock", "9876500109")
    start = _at(25, 9)
    created = _book(client, auth_header, patient_id, start, minutes=60)
    assert created.status_code == 201, created.text
    stored = datetime.fromisoformat(created.json()["start_time"].replace("Z", "+00:00"))
    assert stored == datetime(2026, 11, 25, 3, 30, tzinfo=UTC)
    end = datetime.fromisoformat(created.json()["end_time"].replace("Z", "+00:00"))
    assert end == datetime(2026, 11, 25, 4, 30, tzinfo=UTC)


def test_consultation_request_links_only_after_the_appointment_is_booked(client: TestClient, auth_header):
    patient_id = _patient(client, auth_header, "Request Patient", "9876500110")
    other = _patient(client, auth_header, "Other Request", "9876500111")
    request = client.post(
        "/api/consultation-requests",
        headers=auth_header,
        json={
            "patient_id": patient_id,
            "concern": "Would like an ENT consultation",
            "source": "staff",
        },
    )
    assert request.status_code == 201, request.text
    request_id = request.json()["id"]
    assert request.json()["appointment_id"] is None
    assert request.json()["status"] == "new"

    holder = _book(client, auth_header, other, _at(26, 9), minutes=60)
    assert holder.status_code == 201, holder.text
    refused = client.post(
        "/api/appointments",
        headers=auth_header,
        json={
            "patient_id": patient_id,
            "appointment_type": "ent_consultation",
            "start_time": _at(26, 10).isoformat(),
            "end_time": _at(26, 11).isoformat(),
            "consultation_request_id": request_id,
        },
    )
    assert refused.status_code == 409, refused.text
    with SessionLocal() as db:
        stored = db.get(ConsultationRequest, request_id)
        assert stored is not None
        assert stored.appointment_id is None
        assert stored.status == "new"
        assert db.query(Appointment).count() == 1

    booked = client.post(
        "/api/appointments",
        headers=auth_header,
        json={
            "patient_id": patient_id,
            "appointment_type": "ent_consultation",
            "start_time": _at(26, 12).isoformat(),
            "end_time": _at(26, 13).isoformat(),
            "consultation_request_id": request_id,
        },
    )
    assert booked.status_code == 201, booked.text
    linked = client.get(f"/api/consultation-requests/{request_id}", headers=auth_header).json()
    assert linked["status"] == "scheduled"
    assert linked["appointment_id"] == booked.json()["id"]
    assert linked["patient_id"] == patient_id


def test_concurrent_bookings_cannot_both_take_the_slot(client: TestClient, auth_header):
    first = _patient(client, auth_header, "Race One", "9876500112")
    second = _patient(client, auth_header, "Race Two", "9876500113")
    start = _at(27, 9)
    barrier = threading.Barrier(2)
    outcomes: list[int] = []

    def book(patient_id: str) -> None:
        barrier.wait(timeout=5)
        response = _book(client, auth_header, patient_id, start, minutes=60)
        outcomes.append(response.status_code)

    threads = [threading.Thread(target=book, args=(first,)), threading.Thread(target=book, args=(second,))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
        assert not thread.is_alive()
    assert sorted(outcomes) == [201, 409]
    with SessionLocal() as db:
        assert db.query(Appointment).filter(Appointment.start_time == start.astimezone(UTC)).count() == 1


def test_block_cannot_cover_an_existing_visit(client: TestClient, auth_header):
    patient_id = _patient(client, auth_header, "Held Visit", "9876500114")
    created = _book(client, auth_header, patient_id, _at(28, 9), minutes=60)
    assert created.status_code == 201, created.text
    covered = _block(client, auth_header, _at(28, 8), _at(28, 9), reason="Too close")
    assert covered.status_code == 409, covered.text
    assert "existing appointment" in covered.json()["detail"]
