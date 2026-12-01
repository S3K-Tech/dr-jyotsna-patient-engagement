"""Appointment WhatsApp reminder scheduling, send, dedupe, and cancel behaviour."""

import threading
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.appointment_reminder import AppointmentReminder
from app.models.enums import DeliveryStatus, MessageDirection, MessageType, ReminderStatus, TemplateStatus
from app.models.message import Message
from app.models.whatsapp import WhatsAppTemplate
from app.services.appointments.clinic_hours import next_valid_start
from app.services.appointments.reminder_service import idempotency_key, process_due_reminders, send_reminder
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError, SentMessage

IST = ZoneInfo("Asia/Kolkata")

REMINDER_BODY = (
    "Hello {{1}}, this is a reminder from {{2}}. "
    "Your appointment is on {{3}} at {{4}}. Visit type: {{5}}."
)


@pytest.fixture()
def reminder_meta(monkeypatch):
    payloads: list[dict] = []

    def fake_send(self, payload):
        payloads.append(payload)
        return SentMessage(whatsapp_message_id=f"wamid.reminder.{len(payloads)}")

    monkeypatch.setattr("app.services.whatsapp.meta_whatsapp_service.MetaWhatsAppService._send", fake_send)
    settings = get_settings()
    monkeypatch.setattr(settings, "whatsapp_appointment_reminder_template_name", "appointment_reminder")
    monkeypatch.setattr(settings, "whatsapp_appointment_reminder_template_language", "en")
    monkeypatch.setattr(settings, "clinic_display_name", "Dr. Jyotsna Jagtap ENT Hospital")
    monkeypatch.setattr(settings, "whatsapp_reminder_delivery", "live")
    return payloads


def _seed_template(db=None) -> None:
    own = db is None
    if own:
        db = SessionLocal()
    try:
        row = (
            db.query(WhatsAppTemplate)
            .filter(WhatsAppTemplate.name == "appointment_reminder", WhatsAppTemplate.language == "en")
            .one_or_none()
        )
        if row is None:
            row = WhatsAppTemplate(name="appointment_reminder", language="en")
            db.add(row)
        row.category = "UTILITY"
        row.status = TemplateStatus.approved.value
        row.meta_template_id = "meta-reminder"
        row.components = [{"type": "BODY", "text": REMINDER_BODY}]
        row.body_preview = REMINDER_BODY
        db.commit()
    finally:
        if own:
            db.close()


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
):
    start = next_valid_start(start, minutes)
    return client.post(
        "/api/appointments",
        headers=headers,
        json={
            "patient_id": patient_id,
            "appointment_type": "ent_consultation",
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(minutes=minutes)).isoformat(),
            "notes": "Reminder test",
        },
    )


def _status_map(body: dict) -> dict[str, str]:
    return {item["window"]: item["status"] for item in body.get("reminders") or []}


def _start_utc(body: dict) -> datetime:
    return datetime.fromisoformat(body["start_time"].replace("Z", "+00:00"))


def _within_hour_start(minutes: int = 30) -> datetime:
    now = datetime.now(IST)
    start = next_valid_start(now + timedelta(minutes=5), minutes)
    if start - now >= timedelta(hours=1):
        pytest.skip("No clinic slot is available within the next hour.")
    return start


def _inside_24h_start(minutes: int = 30) -> datetime:
    """Valid start soon enough that the 24-hour reminder is already due."""
    now = datetime.now(IST)
    start = next_valid_start(now + timedelta(hours=2), minutes)
    delta = start - now
    if delta <= timedelta(hours=1) or delta >= timedelta(hours=24):
        pytest.skip("No clinic slot is available between 1 and 24 hours from now.")
    return start


def _open_one_hour_window(monkeypatch, start: datetime | None = None) -> datetime:
    """Return a clinic start whose 1-hour reminder is already due.

    "Thirty minutes from now" is not a clinic slot after the clinic has closed.
    The next real slot can be the following morning, which leaves the 1-hour
    reminder Scheduled instead of sending or suppressing it. The visit stays on
    that clinic slot. When the slot is more than an hour away, the reminder
    clock moves to 30 minutes before the visit so this window is due.
    """
    slot = next_valid_start(start or (datetime.now(IST) + timedelta(minutes=20)))
    if slot - datetime.now(IST) >= timedelta(hours=1):
        frozen = (slot - timedelta(minutes=30)).astimezone(UTC)

        def frozen_now() -> datetime:
            return frozen

        monkeypatch.setattr("app.services.appointments.reminder_service.utcnow", frozen_now)
    return slot


def test_create_schedules_24h_and_1h_reminders(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header, "Reminder Patient", "9000000001")
    start = datetime.now(IST) + timedelta(hours=48)
    created = _book(client, auth_header, patient_id, start)
    assert created.status_code == 201, created.text
    statuses = _status_map(created.json())
    assert statuses["24h"] == "Scheduled"
    assert statuses["1h"] == "Scheduled"

    detail = client.get(f"/api/appointments/{created.json()['id']}", headers=auth_header)
    assert detail.status_code == 200, detail.text
    reminders = {item["window"]: item for item in detail.json()["reminders"]}
    assert reminders["24h"]["scheduled_for"]
    assert reminders["1h"]["scheduled_for"]
    due_24 = datetime.fromisoformat(reminders["24h"]["scheduled_for"].replace("Z", "+00:00"))
    due_1 = datetime.fromisoformat(reminders["1h"]["scheduled_for"].replace("Z", "+00:00"))
    start_utc = datetime.fromisoformat(created.json()["start_time"].replace("Z", "+00:00"))
    assert abs((start_utc - due_24) - timedelta(hours=24)) < timedelta(seconds=2)
    assert abs((start_utc - due_1) - timedelta(hours=1)) < timedelta(seconds=2)


def test_short_notice_marks_24h_not_applicable(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header, "Short Notice", "9000000002")
    start = datetime.now(IST) + timedelta(hours=12)
    created = _book(client, auth_header, patient_id, start)
    assert created.status_code == 201, created.text
    statuses = _status_map(created.json())
    assert statuses["24h"] == "Not applicable"
    assert statuses["1h"] == "Scheduled"


def test_worker_sends_due_reminder_once(client: TestClient, auth_header: dict[str, str], reminder_meta):
    _seed_template()
    patient_id = _patient(client, auth_header, "Due Reminder", "9000000003")
    start = _inside_24h_start()
    created = _book(client, auth_header, patient_id, start)
    assert created.status_code == 201, created.text
    appointment_id = created.json()["id"]

    db = SessionLocal()
    try:
        row = (
            db.query(AppointmentReminder)
            .filter(
                AppointmentReminder.appointment_id == appointment_id,
                AppointmentReminder.window == "24h",
            )
            .one()
        )
        # Make the 24h window due without waiting a day.
        row.scheduled_for = datetime.now(UTC) - timedelta(minutes=1)
        row.status = ReminderStatus.scheduled.value
        db.commit()
    finally:
        db.close()

    process_due_reminders()
    process_due_reminders()

    assert len(reminder_meta) == 1
    payload = reminder_meta[0]
    assert payload["type"] == "template"
    assert payload["template"]["name"] == "appointment_reminder"
    params = payload["template"]["components"][0]["parameters"]
    assert params[0]["text"] == "Due"
    assert "Jyotsna" in params[1]["text"]

    detail = client.get(f"/api/appointments/{appointment_id}", headers=auth_header)
    statuses = _status_map(detail.json())
    assert statuses["24h"] == "Sent"
    assert statuses["1h"] == "Scheduled"

    db = SessionLocal()
    try:
        messages = db.query(Message).filter(Message.patient_id == patient_id).all()
        assert len(messages) == 1
        assert messages[0].whatsapp_message_id == "wamid.reminder.1"
        assert messages[0].idempotency_key.startswith(f"appointment:{appointment_id}:reminder:24h:")
    finally:
        db.close()


def test_duplicate_send_is_blocked_by_idempotency(
    client: TestClient, auth_header: dict[str, str], reminder_meta
):
    _seed_template()
    patient_id = _patient(client, auth_header, "No Duplicate", "9000000004")
    start = datetime.now(IST) + timedelta(hours=48)
    created = _book(client, auth_header, patient_id, start)
    appointment_id = created.json()["id"]

    db = SessionLocal()
    try:
        row = (
            db.query(AppointmentReminder)
            .filter(
                AppointmentReminder.appointment_id == appointment_id,
                AppointmentReminder.window == "1h",
            )
            .one()
        )
        reminder_id = row.id
    finally:
        db.close()

    for _ in range(2):
        db = SessionLocal()
        try:
            send_reminder(db, reminder_id, force=True)
        finally:
            db.close()
    assert len(reminder_meta) == 1

    again = client.post(
        f"/api/appointments/{appointment_id}/reminders/1h/send",
        headers=auth_header,
    )
    assert again.status_code == 409, again.text
    assert len(reminder_meta) == 1


def test_cancelled_appointment_does_not_send_reminder(
    client: TestClient, auth_header: dict[str, str], reminder_meta
):
    _seed_template()
    patient_id = _patient(client, auth_header, "Cancel Reminder", "9000000005")
    start = datetime.now(IST) + timedelta(hours=48)
    created = _book(client, auth_header, patient_id, start)
    appointment_id = created.json()["id"]

    cancelled = client.post(f"/api/appointments/{appointment_id}/cancel", headers=auth_header)
    assert cancelled.status_code == 200, cancelled.text
    statuses = _status_map(cancelled.json())
    assert statuses["24h"] == "Not applicable"
    assert statuses["1h"] == "Not applicable"

    db = SessionLocal()
    try:
        rows = db.query(AppointmentReminder).filter(AppointmentReminder.appointment_id == appointment_id).all()
        for row in rows:
            row.scheduled_for = datetime.now(UTC) - timedelta(minutes=1)
            row.status = ReminderStatus.scheduled.value
        db.commit()
        reminder_ids = [row.id for row in rows]
    finally:
        db.close()

    process_due_reminders()
    assert reminder_meta == []

    for reminder_id in reminder_ids:
        db = SessionLocal()
        try:
            send_reminder(db, reminder_id, force=True)
        finally:
            db.close()
    assert reminder_meta == []

    detail = client.get(f"/api/appointments/{appointment_id}", headers=auth_header)
    statuses = _status_map(detail.json())
    assert statuses["24h"] == "Not applicable"
    assert statuses["1h"] == "Not applicable"


def test_completed_and_no_show_skip_reminders(
    client: TestClient, auth_header: dict[str, str], reminder_meta
):
    _seed_template()
    for index, (status, phone) in enumerate((("completed", "9000000006"), ("no_show", "9000000007"))):
        patient_id = _patient(client, auth_header, f"Status {status}", phone)
        # A few hours apart can snap to the same next morning slot once the clinic is closed.
        start = datetime.now(IST) + timedelta(days=3 + index)
        created = _book(client, auth_header, patient_id, start)
        assert created.status_code == 201, created.text
        appointment_id = created.json()["id"]
        patched = client.patch(
            f"/api/appointments/{appointment_id}",
            headers=auth_header,
            json={"status": status},
        )
        assert patched.status_code == 200, patched.text
        statuses = _status_map(patched.json())
        assert statuses["24h"] == "Not applicable"
        assert statuses["1h"] == "Not applicable"

    process_due_reminders()
    assert reminder_meta == []


def test_manual_send_uses_approved_template(
    client: TestClient, auth_header: dict[str, str], reminder_meta
):
    _seed_template()
    patient_id = _patient(client, auth_header, "Manual Send", "9000000008")
    start = datetime.now(IST) + timedelta(hours=48)
    created = _book(client, auth_header, patient_id, start)
    appointment_id = created.json()["id"]

    sent = client.post(
        f"/api/appointments/{appointment_id}/reminders/24h/send",
        headers=auth_header,
    )
    assert sent.status_code == 200, sent.text
    assert _status_map(sent.json())["24h"] == "Sent"
    assert len(reminder_meta) == 1
    assert reminder_meta[0]["template"]["name"] == "appointment_reminder"


def _move(client: TestClient, headers: dict[str, str], appointment_id: str, start: datetime, *, minutes: int = 30):
    start = next_valid_start(start, minutes)
    return client.patch(
        f"/api/appointments/{appointment_id}",
        headers=headers,
        json={
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(minutes=minutes)).isoformat(),
        },
    )


def _due(body: dict, window: str) -> datetime:
    item = next(row for row in body["reminders"] if row["window"] == window)
    return datetime.fromisoformat(item["scheduled_for"].replace("Z", "+00:00"))


def _rows(appointment_id: str) -> list[AppointmentReminder]:
    with SessionLocal() as db:
        return (
            db.query(AppointmentReminder)
            .filter(AppointmentReminder.appointment_id == appointment_id)
            .all()
        )


def _message_count(patient_id: str) -> int:
    with SessionLocal() as db:
        return db.query(Message).filter(Message.patient_id == patient_id).count()


def test_reschedule_before_send_updates_due_times(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header, "Move Early", "9000000301")
    start = datetime.now(IST) + timedelta(days=10)
    created = _book(client, auth_header, patient_id, start)
    assert created.status_code == 201, created.text
    appointment_id = created.json()["id"]
    new_start = start + timedelta(days=3)

    moved = _move(client, auth_header, appointment_id, new_start)
    assert moved.status_code == 200, moved.text
    assert moved.json()["status"] == "rescheduled"
    body = moved.json()
    assert _status_map(body) == {"24h": "Scheduled", "1h": "Scheduled"}
    new_start_utc = _start_utc(body)
    assert abs((new_start_utc - _due(body, "24h")) - timedelta(hours=24)) < timedelta(seconds=2)
    assert abs((new_start_utc - _due(body, "1h")) - timedelta(hours=1)) < timedelta(seconds=2)
    assert {row.window for row in _rows(appointment_id)} == {"24h", "1h"}


def test_confirmed_appointment_keeps_its_reminders(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header, "Confirm Reminders", "9000000302")
    start = datetime.now(IST) + timedelta(days=8)
    created = _book(client, auth_header, patient_id, start)
    appointment_id = created.json()["id"]
    before = {item["window"]: item["scheduled_for"] for item in created.json()["reminders"]}

    confirmed = client.patch(
        f"/api/appointments/{appointment_id}",
        headers=auth_header,
        json={"status": "confirmed"},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "confirmed"
    after = {item["window"]: item["scheduled_for"] for item in confirmed.json()["reminders"]}
    assert after == before
    assert _status_map(confirmed.json()) == {"24h": "Scheduled", "1h": "Scheduled"}


def test_reschedule_after_24h_sent_rearms_only_while_that_window_is_open(
    client: TestClient, auth_header: dict[str, str], reminder_meta
):
    _seed_template()
    patient_id = _patient(client, auth_header, "Sent Day Before", "9000000303")
    start = datetime.now(IST) + timedelta(days=6)
    created = _book(client, auth_header, patient_id, start)
    appointment_id = created.json()["id"]
    sent = client.post(f"/api/appointments/{appointment_id}/reminders/24h/send", headers=auth_header)
    assert sent.status_code == 200, sent.text
    assert len(reminder_meta) == 1

    later = start + timedelta(days=4)
    moved = _move(client, auth_header, appointment_id, later)
    assert moved.status_code == 200, moved.text
    assert _status_map(moved.json()) == {"24h": "Scheduled", "1h": "Scheduled"}
    later_utc = _start_utc(moved.json())
    assert abs((later_utc - _due(moved.json(), "24h")) - timedelta(hours=24)) < timedelta(seconds=2)
    assert abs((later_utc - _due(moved.json(), "1h")) - timedelta(hours=1)) < timedelta(seconds=2)
    assert _message_count(patient_id) == 1
    process_due_reminders()
    assert len(reminder_meta) == 1

    nearer = datetime.now(IST) + timedelta(hours=10)
    other = _patient(client, auth_header, "Sent Then Soon", "9000000304")
    soon = _book(client, auth_header, other, datetime.now(IST) + timedelta(days=5))
    soon_id = soon.json()["id"]
    assert client.post(f"/api/appointments/{soon_id}/reminders/24h/send", headers=auth_header).status_code == 200
    pulled = _move(client, auth_header, soon_id, nearer)
    assert pulled.status_code == 200, pulled.text
    assert _status_map(pulled.json())["24h"] == "Not applicable"
    assert _status_map(pulled.json())["1h"] == "Scheduled"
    assert abs((_start_utc(pulled.json()) - _due(pulled.json(), "1h")) - timedelta(hours=1)) < timedelta(seconds=2)
    process_due_reminders()
    assert len(reminder_meta) == 2
    assert _message_count(other) == 1


def test_reschedule_after_1h_sent_does_not_reuse_that_send(
    client: TestClient, auth_header: dict[str, str], reminder_meta, monkeypatch
):
    _seed_template()
    patient_id = _patient(client, auth_header, "Sent Hour Before", "9000000305")
    start = datetime.now(IST) + timedelta(days=4)
    created = _book(client, auth_header, patient_id, start)
    appointment_id = created.json()["id"]
    sent = client.post(f"/api/appointments/{appointment_id}/reminders/1h/send", headers=auth_header)
    assert sent.status_code == 200, sent.text
    old_due = _due(sent.json(), "1h")

    later = start + timedelta(days=3)
    moved = _move(client, auth_header, appointment_id, later)
    assert moved.status_code == 200, moved.text
    assert _status_map(moved.json())["1h"] == "Scheduled"
    assert _due(moved.json(), "1h") != old_due
    assert abs((_start_utc(moved.json()) - _due(moved.json(), "1h")) - timedelta(hours=1)) < timedelta(seconds=2)
    assert _status_map(moved.json())["24h"] == "Scheduled"
    assert len(_rows(appointment_id)) == 2
    assert _message_count(patient_id) == 1
    process_due_reminders()
    assert len(reminder_meta) == 1

    soon_patient = _patient(client, auth_header, "Hour Then Soon", "9000000306")
    soon = _book(client, auth_header, soon_patient, datetime.now(IST) + timedelta(days=4))
    soon_id = soon.json()["id"]
    assert client.post(f"/api/appointments/{soon_id}/reminders/1h/send", headers=auth_header).status_code == 200
    pulled = _move(client, auth_header, soon_id, _open_one_hour_window(monkeypatch))
    assert pulled.status_code == 200, pulled.text
    assert _status_map(pulled.json())["24h"] == "Not applicable"
    assert _status_map(pulled.json())["1h"] == "Sent"
    process_due_reminders()
    assert len(reminder_meta) == 3


def test_repeated_reschedules_do_not_create_duplicate_reminders(
    client: TestClient, auth_header: dict[str, str], reminder_meta
):
    _seed_template()
    patient_id = _patient(client, auth_header, "Move Often", "9000000307")
    start = (datetime.now(IST) + timedelta(days=20)).replace(hour=11, minute=0, second=0, microsecond=0)
    created = _book(client, auth_header, patient_id, start)
    appointment_id = created.json()["id"]
    current = start
    for extra in (1, 2, 3):
        current = start + timedelta(days=extra)
        moved = _move(client, auth_header, appointment_id, current)
        assert moved.status_code == 200, moved.text
        assert moved.json()["status"] == "rescheduled"
    rows = _rows(appointment_id)
    assert sorted(row.window for row in rows) == ["1h", "24h"]
    detail = client.get(f"/api/appointments/{appointment_id}", headers=auth_header).json()
    assert abs((_start_utc(detail) - _due(detail, "24h")) - timedelta(hours=24)) < timedelta(seconds=2)

    assert client.post(f"/api/appointments/{appointment_id}/reminders/24h/send", headers=auth_header).status_code == 200
    for extra in (4, 5):
        current = start + timedelta(days=extra)
        assert _move(client, auth_header, appointment_id, current).status_code == 200
    assert sorted(row.window for row in _rows(appointment_id)) == ["1h", "24h"]
    assert _message_count(patient_id) == 1
    again = client.get(f"/api/appointments/{appointment_id}", headers=auth_header).json()
    assert _status_map(again)["24h"] == "Scheduled"
    assert len(reminder_meta) == 1


def test_two_workers_send_a_due_reminder_once(
    client: TestClient, auth_header: dict[str, str], reminder_meta
):
    _seed_template()
    patient_id = _patient(client, auth_header, "Two Workers", "9000000308")
    created = _book(client, auth_header, patient_id, datetime.now(IST) + timedelta(days=3))
    appointment_id = created.json()["id"]
    with SessionLocal() as db:
        row = (
            db.query(AppointmentReminder)
            .filter(
                AppointmentReminder.appointment_id == appointment_id,
                AppointmentReminder.window == "1h",
            )
            .one()
        )
        row.scheduled_for = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=1)
        row.status = ReminderStatus.scheduled.value
        row_due = row.scheduled_for
        db.commit()
        reminder_id = row.id

    errors: list[BaseException] = []

    def run() -> None:
        db = SessionLocal()
        try:
            send_reminder(db, reminder_id)
        except BaseException as exc:  # noqa: BLE001 — the test reports worker failures
            errors.append(exc)
        finally:
            db.close()

    workers = [threading.Thread(target=run) for _ in range(2)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()

    assert errors == []
    assert len(reminder_meta) == 1
    detail = client.get(f"/api/appointments/{appointment_id}", headers=auth_header).json()
    assert _status_map(detail)["1h"] == "Sent"
    with SessionLocal() as db:
        messages = db.query(Message).filter(Message.patient_id == patient_id).all()
        assert len(messages) == 1
        assert messages[0].idempotency_key == idempotency_key(appointment_id, "1h", row_due)
        assert messages[0].idempotency_key.startswith(f"appointment:{appointment_id}:reminder:1h:")


def test_ist_due_times_match_the_clinic_clock(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header, "Clinic Clock", "9000000309")
    start = datetime(2027, 6, 15, 11, 0, tzinfo=IST)
    created = _book(client, auth_header, patient_id, start)
    assert created.status_code == 201, created.text
    assert _due(created.json(), "24h") == datetime(2027, 6, 14, 5, 30, tzinfo=UTC)
    assert _due(created.json(), "1h") == datetime(2027, 6, 15, 4, 30, tzinfo=UTC)

    evening = datetime(2027, 6, 16, 18, 30, tzinfo=IST)
    other = _patient(client, auth_header, "After Midnight", "9000000310")
    booked = _book(client, auth_header, other, evening)
    assert booked.status_code == 201, booked.text
    assert _due(booked.json(), "24h") == datetime(2027, 6, 15, 13, 0, tzinfo=UTC)
    assert _due(booked.json(), "1h") == datetime(2027, 6, 16, 12, 0, tzinfo=UTC)


def test_dry_run_records_a_reminder_without_calling_meta(
    client: TestClient, auth_header: dict[str, str], reminder_meta, monkeypatch
):
    settings = get_settings()
    monkeypatch.setattr(settings, "whatsapp_reminder_delivery", "")
    assert settings.reminder_dry_run is True
    monkeypatch.setattr(settings, "whatsapp_reminder_delivery", "dry_run")

    def tripwire(self, payload):
        raise AssertionError(f"dry run tried to reach WhatsApp with {payload['type']}")

    monkeypatch.setattr("app.services.whatsapp.meta_whatsapp_service.MetaWhatsAppService._send", tripwire)
    _seed_template()
    patient_id = _patient(client, auth_header, "Dry Run", "9000000311")
    # Inside 24 hours the 24-hour row is not applicable until the worker is asked to send it.
    created = _book(client, auth_header, patient_id, _inside_24h_start())
    appointment_id = created.json()["id"]
    with SessionLocal() as db:
        row = (
            db.query(AppointmentReminder)
            .filter(
                AppointmentReminder.appointment_id == appointment_id,
                AppointmentReminder.window == "24h",
            )
            .one()
        )
        row.scheduled_for = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=1)
        row.status = ReminderStatus.scheduled.value
        db.commit()

    process_due_reminders()
    process_due_reminders()
    detail = client.get(f"/api/appointments/{appointment_id}", headers=auth_header).json()
    sent = next(item for item in detail["reminders"] if item["window"] == "24h")
    assert sent["status"] == "Sent"
    assert sent["whatsapp_message_id"].startswith("dry-run:")
    assert _message_count(patient_id) == 1
    assert reminder_meta == []


def test_cancel_or_reschedule_before_due_send_does_not_deliver(
    client: TestClient, auth_header: dict[str, str], reminder_meta
):
    _seed_template()
    patient_id = _patient(client, auth_header, "Cancel Before Due", "9000000312")
    created = _book(client, auth_header, patient_id, datetime.now(IST) + timedelta(days=3))
    appointment_id = created.json()["id"]
    with SessionLocal() as db:
        rows = db.query(AppointmentReminder).filter(AppointmentReminder.appointment_id == appointment_id).all()
        for row in rows:
            row.scheduled_for = datetime.now(UTC) - timedelta(minutes=1)
            row.status = ReminderStatus.scheduled.value
        db.commit()
        reminder_ids = [row.id for row in rows]

    cancelled = client.post(f"/api/appointments/{appointment_id}/cancel", headers=auth_header)
    assert cancelled.status_code == 200, cancelled.text
    process_due_reminders()
    for reminder_id in reminder_ids:
        with SessionLocal() as db:
            send_reminder(db, reminder_id, force=True)
    assert reminder_meta == []
    assert _status_map(client.get(f"/api/appointments/{appointment_id}", headers=auth_header).json()) == {
        "24h": "Not applicable",
        "1h": "Not applicable",
    }

    other = _patient(client, auth_header, "Move Before Due", "9000000313")
    booked = _book(client, auth_header, other, datetime.now(IST) + timedelta(days=3))
    moved_id = booked.json()["id"]
    with SessionLocal() as db:
        row = (
            db.query(AppointmentReminder)
            .filter(AppointmentReminder.appointment_id == moved_id, AppointmentReminder.window == "24h")
            .one()
        )
        row.scheduled_for = datetime.now(UTC) - timedelta(minutes=1)
        row.status = ReminderStatus.scheduled.value
        db.commit()
        reminder_id = row.id

    new_start = datetime.now(IST) + timedelta(days=9)
    moved = _move(client, auth_header, moved_id, new_start)
    assert moved.status_code == 200, moved.text
    process_due_reminders()
    with SessionLocal() as db:
        send_reminder(db, reminder_id)
    assert reminder_meta == []
    detail = client.get(f"/api/appointments/{moved_id}", headers=auth_header).json()
    assert _status_map(detail)["24h"] == "Scheduled"
    assert _due(detail, "24h") > datetime.now(UTC) + timedelta(days=7)


def test_failed_reminder_send_is_recorded(
    client: TestClient, auth_header: dict[str, str], reminder_meta, monkeypatch
):
    _seed_template()
    calls = {"count": 0}

    def fail(self, **kwargs):
        calls["count"] += 1
        raise MetaAPIError("The reminder template was rejected.")

    monkeypatch.setattr("app.services.whatsapp.meta_whatsapp_service.MetaWhatsAppService.send_template", fail)
    patient_id = _patient(client, auth_header, "Send Failed", "9000000314")
    created = _book(client, auth_header, patient_id, _within_hour_start())
    appointment_id = created.json()["id"]
    assert calls["count"] == 1
    process_due_reminders()
    process_due_reminders()
    detail = client.get(f"/api/appointments/{appointment_id}", headers=auth_header).json()
    failed = next(item for item in detail["reminders"] if item["window"] == "1h")
    assert failed["status"] == "Failed"
    assert "rejected" in failed["error_message"]
    assert calls["count"] == 1
    assert reminder_meta == []
    with SessionLocal() as db:
        message = db.query(Message).filter(Message.patient_id == patient_id).one()
        assert message.status == DeliveryStatus.failed.value
        assert message.whatsapp_message_id is None
        assert message.direction == MessageDirection.outbound.value
        assert message.message_type == MessageType.template.value


def test_unsent_2h_row_becomes_the_1h_reminder(client: TestClient, auth_header: dict[str, str], reminder_meta):
    _seed_template()
    patient_id = _patient(client, auth_header, "Legacy Window", "9000000315")
    start = datetime.now(IST) + timedelta(days=5)
    created = _book(client, auth_header, patient_id, start)
    appointment_id = created.json()["id"]
    with SessionLocal() as db:
        row = (
            db.query(AppointmentReminder)
            .filter(AppointmentReminder.appointment_id == appointment_id, AppointmentReminder.window == "1h")
            .one()
        )
        row.window = "2h"
        row.scheduled_for = _start_utc(created.json()) - timedelta(hours=2)
        row.status = ReminderStatus.scheduled.value
        db.commit()

    process_due_reminders()
    detail = client.get(f"/api/appointments/{appointment_id}", headers=auth_header).json()
    assert _status_map(detail)["1h"] == "Scheduled"
    assert abs((_start_utc(detail) - _due(detail, "1h")) - timedelta(hours=1)) < timedelta(seconds=2)
    assert all(row.window != "2h" for row in _rows(appointment_id))
    assert reminder_meta == []


def test_sent_2h_row_is_kept_and_a_new_1h_reminder_is_armed(client: TestClient, auth_header: dict[str, str]):
    patient_id = _patient(client, auth_header, "Legacy Sent", "9000000316")
    start = datetime.now(IST) + timedelta(days=5)
    created = _book(client, auth_header, patient_id, start)
    appointment_id = created.json()["id"]
    with SessionLocal() as db:
        row = (
            db.query(AppointmentReminder)
            .filter(AppointmentReminder.appointment_id == appointment_id, AppointmentReminder.window == "1h")
            .one()
        )
        message = Message(
            patient_id=patient_id,
            direction=MessageDirection.outbound.value,
            message_type=MessageType.template.value,
            content="Earlier 2-hour reminder",
            status=DeliveryStatus.sent.value,
            whatsapp_message_id=f"wamid.legacy.{appointment_id}",
            idempotency_key=f"appointment:{appointment_id}:reminder:2h:legacy",
            sent_at=datetime.now(UTC),
        )
        db.add(message)
        db.flush()
        row.window = "2h"
        row.status = ReminderStatus.sent.value
        row.message_id = message.id
        row.sent_at = message.sent_at
        db.commit()

    detail = client.get(f"/api/appointments/{appointment_id}", headers=auth_header)
    assert detail.status_code == 200, detail.text
    statuses = _status_map(detail.json())
    assert statuses["1h"] == "Scheduled"
    assert statuses["24h"] == "Scheduled"
    assert statuses["2h"] == "Sent"
    stored = {row.window: row.status for row in _rows(appointment_id)}
    assert stored["2h"] == "sent"
    assert stored["1h"] == "scheduled"
    assert abs((_start_utc(detail.json()) - _due(detail.json(), "1h")) - timedelta(hours=1)) < timedelta(seconds=2)


def _seed_named(name: str, body: str) -> None:
    db = SessionLocal()
    try:
        row = (
            db.query(WhatsAppTemplate)
            .filter(WhatsAppTemplate.name == name, WhatsAppTemplate.language == "en")
            .one_or_none()
        )
        if row is None:
            row = WhatsAppTemplate(name=name, language="en")
            db.add(row)
        row.category = "UTILITY"
        row.status = TemplateStatus.approved.value
        row.meta_template_id = f"meta-{name}"
        row.components = [{"type": "BODY", "text": body}]
        row.body_preview = body
        db.commit()
    finally:
        db.close()


def test_one_hour_reminder_is_sent_immediately_when_booked_inside_the_hour(
    client: TestClient, auth_header: dict[str, str], reminder_meta, monkeypatch
):
    _seed_named("appointment_reminder_1h", "Hello {{1}}, your visit is at {{2}}.")
    settings = get_settings()
    monkeypatch.setattr(settings, "whatsapp_appointment_reminder_1h_template_name", "appointment_reminder_1h")
    monkeypatch.setattr(settings, "whatsapp_test_recipients", "")
    patient_id = _patient(client, auth_header, "Soon Visit", "9000000317")
    start = _within_hour_start()
    created = _book(client, auth_header, patient_id, start)
    assert created.status_code == 201, created.text
    statuses = _status_map(created.json())
    assert statuses["24h"] == "Not applicable"
    assert statuses["1h"] == "Sent"
    assert len(reminder_meta) == 1
    assert reminder_meta[0]["template"]["name"] == "appointment_reminder_1h"
    params = [item["text"] for item in reminder_meta[0]["template"]["components"][0]["parameters"]]
    assert params[0] == "Soon"
    assert params[1].endswith("PM") or params[1].endswith("AM")
    assert "Hospital" not in params[1]
    due = _due(created.json(), "1h")
    assert abs((_start_utc(created.json()) - due) - timedelta(hours=1)) < timedelta(seconds=2)
    process_due_reminders()
    assert len(reminder_meta) == 1

    cancelled = client.post(f"/api/appointments/{created.json()['id']}/cancel", headers=auth_header)
    assert cancelled.status_code == 200, cancelled.text
    assert _status_map(cancelled.json())["1h"] == "Sent"
    process_due_reminders()
    assert len(reminder_meta) == 1


def test_a_normal_one_hour_reminder_stays_scheduled_until_it_is_due(
    client: TestClient, auth_header: dict[str, str], reminder_meta
):
    _seed_template()
    patient_id = _patient(client, auth_header, "Later Visit", "9000000318")
    start = datetime.now(IST) + timedelta(days=2)
    created = _book(client, auth_header, patient_id, start)
    assert created.status_code == 201, created.text
    assert _status_map(created.json())["1h"] == "Scheduled"
    assert abs((_start_utc(created.json()) - _due(created.json(), "1h")) - timedelta(hours=1)) < timedelta(seconds=2)
    process_due_reminders()
    assert reminder_meta == []
    assert _status_map(client.get(f"/api/appointments/{created.json()['id']}", headers=auth_header).json())["1h"] == "Scheduled"


def test_reminder_outside_the_test_list_is_not_sent(
    client: TestClient, auth_header: dict[str, str], reminder_meta, monkeypatch
):
    _seed_template()
    monkeypatch.setattr(get_settings(), "whatsapp_test_recipients", "9000000319")
    allowed = _patient(client, auth_header, "Allowed", "9000000319")
    blocked = _patient(client, auth_header, "Blocked", "9000000320")
    start = _open_one_hour_window(monkeypatch)
    blocked_visit = _book(client, auth_header, blocked, start)
    assert blocked_visit.status_code == 201, blocked_visit.text
    assert _status_map(blocked_visit.json())["1h"] == "Suppressed"
    assert reminder_meta == []
    assert _message_count(blocked) == 0
    assert client.post(f"/api/appointments/{blocked_visit.json()['id']}/cancel", headers=auth_header).status_code == 200
    allowed_visit = _book(client, auth_header, allowed, start + timedelta(minutes=5))
    assert allowed_visit.status_code == 201, allowed_visit.text
    assert _status_map(allowed_visit.json())["1h"] == "Sent"
    assert len(reminder_meta) == 1
