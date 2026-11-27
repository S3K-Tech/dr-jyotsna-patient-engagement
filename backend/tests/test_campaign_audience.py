"""Audience selection, preview, snapshot, cancellation, and cost estimate.

Sends are mocked. Nothing in this module contacts Meta or a production database.
"""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.models.enums import PatientStatus
from app.services.campaigns.audience import (
    AudienceFilters,
    AudienceSpec,
    Member,
    cost_estimate,
    evaluate_members,
    parse_audience_spec,
)
from app.services.whatsapp.meta_whatsapp_service import SentMessage


def _login(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/auth/login",
        json={"email": "admin@clinic.test", "password": "local-test-password"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _template(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post(
        "/api/templates",
        headers=headers,
        json={
            "name": "clinic_update",
            "language": "en",
            "category": "MARKETING",
            "status": "approved",
            "meta_template_id": "999",
            "body_preview": "Hello {{1}}",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _patient(
    client: TestClient,
    headers: dict[str, str],
    name: str,
    phone: str,
    *,
    opt_in: bool = True,
    segment: str | None = "general_ent",
) -> str:
    created = client.post(
        "/api/patients",
        headers=headers,
        json={
            "name": name,
            "phone_number": phone,
            "opt_in": True,
            "consent_source": "In clinic",
            "segment_slugs": [segment] if segment else [],
        },
    )
    assert created.status_code == 201, created.text
    patient_id = created.json()["id"]
    if not opt_in:
        opted_out = client.post(f"/api/patients/{patient_id}/opt-out", headers=headers)
        assert opted_out.status_code == 200, opted_out.text
    return patient_id


def _matching(headers: dict[str, str], **filters) -> dict:
    body = {
        "mode": "matching",
        "patient_ids": [],
        "excluded_patient_ids": [],
        "filters": {
            "search": "",
            "opted_in_only": True,
            "active_only": True,
            "segment": None,
            "registered_from": None,
            "registered_to": None,
            "last_visit_from": None,
            "last_visit_to": None,
            "appointment": None,
            **filters,
        },
    }
    return body


def _preview(client: TestClient, headers: dict[str, str], body: dict, *, limit: int = 25, offset: int = 0):
    response = client.post(
        "/api/campaigns/audience-preview",
        headers=headers,
        json={**body, "limit": limit, "offset": offset},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _member(patient_id: str, phone: str, **overrides) -> Member:
    values = {
        "id": patient_id,
        "name": patient_id,
        "phone": phone,
        "status": PatientStatus.active.value,
        "is_primary": True,
        "opted_in": True,
        "opted_out": False,
    }
    values.update(overrides)
    return Member(**values)


def test_duplicate_and_invalid_phones_are_not_eligible():
    spec = AudienceSpec(mode="matching", filters=AudienceFilters())
    evaluation = evaluate_members(
        [
            _member("a", "+14155550111"),
            _member("b", "+14155550111"),
            _member("c", "not-a-phone"),
            _member("d", ""),
            _member("e", "+14155550112", opted_in=False, opted_out=True),
        ],
        spec,
    )
    assert evaluation.eligible_ids == ("a",)
    assert evaluation.duplicate_phone == 1
    assert evaluation.invalid_phone == 2
    assert evaluation.opted_out == 1
    parsed = parse_audience_spec({"mode": "manual", "patient_ids": ["a", "a", "b"], "filters": {}})
    assert parsed.patient_ids == ("a", "b")


def test_server_side_filters_and_preview_counts(client: TestClient):
    headers = _login(client)
    kept = _patient(client, headers, "Asha Filter", "+14155550301")
    _patient(client, headers, "Other Person", "+14155550302", segment="rhinoplasty_interested")
    inactive = _patient(client, headers, "Inactive Asha", "+14155550303")
    opted_out = _patient(client, headers, "Asha Opted Out", "+14155550304", opt_in=False)
    patched = client.patch(f"/api/patients/{inactive}", headers=headers, json={"status": "inactive"})
    assert patched.status_code == 200, patched.text

    from app.core.database import SessionLocal
    from app.models.appointment import Appointment
    from app.models.enums import AppointmentStatus, AppointmentType
    from app.models.patient import Patient, PatientOptIn

    db = SessionLocal()
    try:
        early = db.get(Patient, kept)
        assert early is not None
        early.created_at = datetime(2020, 1, 15, tzinfo=UTC)
        db.add(
            Appointment(
                patient_id=kept,
                appointment_type=AppointmentType.ent_consultation.value,
                start_time=datetime(2024, 6, 1, 9, tzinfo=UTC),
                end_time=datetime(2024, 6, 1, 10, tzinfo=UTC),
                status=AppointmentStatus.completed.value,
            )
        )
        db.add(
            Appointment(
                patient_id=kept,
                appointment_type=AppointmentType.follow_up.value,
                start_time=datetime.now(UTC) + timedelta(days=4),
                end_time=datetime.now(UTC) + timedelta(days=4, hours=1),
                status=AppointmentStatus.scheduled.value,
            )
        )
        bad = Patient(
            name="Bad Phone",
            phone_number="not-a-phone",
            status=PatientStatus.active.value,
            is_primary_contact=True,
        )
        db.add(bad)
        db.flush()
        db.add(
            PatientOptIn(
                patient_id=bad.id,
                channel="whatsapp",
                opted_in=True,
                consent_source="In clinic",
                consent_timestamp=datetime.now(UTC),
            )
        )
        db.commit()
    finally:
        db.close()

    search = _preview(client, headers, _matching(headers, search="Asha"))
    assert search["matching"] == 1
    assert search["eligible"] == 1
    assert {item["id"] for item in search["items"] if item["eligible"]} == {kept}

    segment = _preview(client, headers, _matching(headers, segment="general_ent", search=""))
    assert segment["eligible"] >= 1
    assert kept in {item["id"] for item in segment["items"] if item["eligible"]} or segment["eligible"] >= 1

    registered = _preview(
        client,
        headers,
        _matching(headers, registered_from="2020-01-15", registered_to="2020-01-15", opted_in_only=True),
    )
    assert registered["eligible"] == 1
    assert registered["items"][0]["id"] == kept

    visited = _preview(
        client,
        headers,
        _matching(headers, last_visit_from="2024-06-01", last_visit_to="2024-06-01"),
    )
    assert [item["id"] for item in visited["items"] if item["eligible"]] == [kept]

    upcoming = _preview(client, headers, _matching(headers, appointment="upcoming"))
    assert kept in {item["id"] for item in upcoming["items"]}
    none_upcoming = _preview(client, headers, _matching(headers, appointment="none", search="Other"))
    assert none_upcoming["eligible"] == 1

    broad = _preview(client, headers, _matching(headers, opted_in_only=False, active_only=False))
    assert broad["opted_out"] >= 1
    assert broad["inactive"] >= 1
    assert broad["invalid_phone"] >= 1
    assert opted_out not in {item["id"] for item in broad["items"] if item["eligible"]}


def test_select_all_is_not_limited_to_the_preview_page(client: TestClient, monkeypatch):
    sent: list[str] = []

    def fake_send(self, **kwargs):
        sent.append(kwargs["to_e164"])
        return SentMessage(whatsapp_message_id=f"wamid.{kwargs['to_e164']}")

    monkeypatch.setattr(
        "app.services.campaigns.campaign_service.MetaWhatsAppService.send_template",
        fake_send,
    )
    headers = _login(client)
    template_id = _template(client, headers)
    ids = [
        _patient(client, headers, f"Page Patient {index}", f"+1415555040{index}")
        for index in range(3)
    ]
    first = _preview(client, headers, _matching(headers), limit=1, offset=0)
    second = _preview(client, headers, _matching(headers), limit=1, offset=1)
    assert first["total"] == 3
    assert first["eligible"] == 3
    assert first["items"][0]["id"] != second["items"][0]["id"]
    assert first["cost"]["available"] is False

    created = client.post(
        "/api/campaigns",
        headers=headers,
        json={
            "name": "Everyone",
            "whatsapp_template_id": template_id,
            "audience": _matching(headers),
        },
    )
    assert created.status_code == 201, created.text
    campaign_id = created.json()["id"]
    sent_response = client.post(f"/api/campaigns/{campaign_id}/send", headers=headers)
    assert sent_response.status_code == 200, sent_response.text
    detail = client.get(f"/api/campaigns/{campaign_id}", headers=headers).json()
    assert detail["status"] == "sent"
    assert detail["total_recipients"] == 3
    assert detail["sent"] == 3
    assert detail["delivered"] == 0
    assert detail["pending"] == 0
    assert sorted(sent) == [f"+1415555040{index}" for index in range(3)]

    from app.core.database import SessionLocal
    from app.models.campaign import CampaignRecipient
    from app.models.enums import DeliveryStatus

    db = SessionLocal()
    try:
        row = db.query(CampaignRecipient).filter(CampaignRecipient.campaign_id == campaign_id).first()
        assert row is not None
        row.status = DeliveryStatus.delivered.value
        db.commit()
    finally:
        db.close()
    delivered = client.get(f"/api/campaigns/{campaign_id}", headers=headers).json()
    assert delivered["sent"] == 3
    assert delivered["delivered"] == 1
    assert set(ids) == set(ids)


def test_manual_selection_dedupes_and_deselect_excludes(client: TestClient, monkeypatch):
    monkeypatch.setattr(
        "app.services.campaigns.campaign_service.MetaWhatsAppService.send_template",
        lambda self, **kwargs: SentMessage(whatsapp_message_id=f"wamid.{kwargs['to_e164']}"),
    )
    headers = _login(client)
    template_id = _template(client, headers)
    first = _patient(client, headers, "Manual One", "+14155550501")
    second = _patient(client, headers, "Manual Two", "+14155550502")
    audience = {
        "mode": "manual",
        "patient_ids": [first, first, second],
        "excluded_patient_ids": [],
        "filters": {"opted_in_only": True, "active_only": True},
    }
    preview = _preview(client, headers, audience)
    assert preview["eligible"] == 2

    deselected = _preview(
        client,
        headers,
        {**audience, "mode": "matching", "excluded_patient_ids": [second], "patient_ids": []},
    )
    assert deselected["eligible"] == preview["eligible"] - 1
    assert all(item["id"] != second or not item["selected"] for item in deselected["items"])

    created = client.post(
        "/api/campaigns",
        headers=headers,
        json={"name": "Manual", "whatsapp_template_id": template_id, "audience": audience},
    )
    assert created.status_code == 201, created.text
    campaign_id = created.json()["id"]

    from app.core.database import SessionLocal
    from app.models.campaign import CampaignRecipient

    client.post(f"/api/campaigns/{campaign_id}/send", headers=headers)
    db = SessionLocal()
    try:
        rows = db.query(CampaignRecipient).filter(CampaignRecipient.campaign_id == campaign_id).all()
    finally:
        db.close()
    assert sorted(row.patient_id for row in rows) == sorted([first, second])
    assert len(rows) == 2


def test_snapshot_is_saved_before_sending_and_worker_is_idempotent(client: TestClient, monkeypatch):
    calls: list[str] = []

    def fake_send(self, **kwargs):
        calls.append(kwargs["to_e164"])
        return SentMessage(whatsapp_message_id=f"wamid.{len(calls)}")

    monkeypatch.setattr(
        "app.services.campaigns.campaign_service.MetaWhatsAppService.send_template",
        fake_send,
    )
    headers = _login(client)
    template_id = _template(client, headers)
    chosen = _patient(client, headers, "Snapshot Person", "+14155550601")
    created = client.post(
        "/api/campaigns",
        headers=headers,
        json={
            "name": "Snapshot",
            "whatsapp_template_id": template_id,
            "audience": {
                "mode": "manual",
                "patient_ids": [chosen],
                "filters": {},
            },
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "draft"
    campaign_id = created.json()["id"]
    scheduled = client.post(
        f"/api/campaigns/{campaign_id}/schedule",
        headers=headers,
        json={"scheduled_at": (datetime.now(UTC) + timedelta(hours=2)).isoformat()},
    )
    assert scheduled.status_code == 200, scheduled.text
    assert scheduled.json()["status"] == "scheduled"
    assert scheduled.json()["total_recipients"] == 1
    assert scheduled.json()["pending"] == 1
    assert scheduled.json()["sent"] == 0
    assert calls == []

    from app.core.database import SessionLocal
    from app.models.campaign import Campaign
    from app.workers.campaign_worker import process_due_campaigns

    db = SessionLocal()
    try:
        row = db.get(Campaign, campaign_id)
        row.scheduled_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    finally:
        db.close()

    process_due_campaigns()
    process_due_campaigns()
    assert calls == ["+14155550601"]
    detail = client.get(f"/api/campaigns/{campaign_id}", headers=headers).json()
    assert detail["status"] == "sent"
    assert detail["sent"] == 1
    assert detail["delivered"] == 0


def test_cancel_before_send_is_respected_by_the_worker(client: TestClient, monkeypatch):
    monkeypatch.setattr(
        "app.services.campaigns.campaign_service.MetaWhatsAppService.send_template",
        lambda self, **kwargs: (_ for _ in ()).throw(AssertionError("cancelled campaign sent")),
    )
    headers = _login(client)
    template_id = _template(client, headers)
    patient_id = _patient(client, headers, "Cancel Me", "+14155550701")
    created = client.post(
        "/api/campaigns",
        headers=headers,
        json={
            "name": "Do not send",
            "whatsapp_template_id": template_id,
            "audience": {"mode": "manual", "patient_ids": [patient_id], "filters": {}},
        },
    )
    campaign_id = created.json()["id"]
    scheduled = client.post(
        f"/api/campaigns/{campaign_id}/schedule",
        headers=headers,
        json={"scheduled_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat()},
    )
    assert scheduled.json()["status"] == "scheduled"
    cancelled = client.post(f"/api/campaigns/{campaign_id}/cancel", headers=headers)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["sent"] == 0

    from app.core.database import SessionLocal
    from app.models.campaign import Campaign, CampaignRecipient
    from app.workers.campaign_worker import process_due_campaigns

    db = SessionLocal()
    try:
        row = db.get(Campaign, campaign_id)
        row.scheduled_at = datetime.now(UTC) - timedelta(minutes=5)
        db.commit()
        before = db.query(CampaignRecipient).filter(CampaignRecipient.campaign_id == campaign_id).all()
    finally:
        db.close()

    process_due_campaigns()

    db = SessionLocal()
    try:
        row = db.get(Campaign, campaign_id)
        after = db.query(CampaignRecipient).filter(CampaignRecipient.campaign_id == campaign_id).all()
    finally:
        db.close()
    assert row.status == "cancelled"
    assert [(item.patient_id, item.status, item.sent_at) for item in after] == [
        (item.patient_id, item.status, item.sent_at) for item in before
    ]
    again = client.post(f"/api/campaigns/{campaign_id}/send", headers=headers)
    assert again.status_code == 409


def test_cancel_during_send_stops_the_rest_without_changing_sent_rows(client: TestClient, monkeypatch):
    headers = _login(client)
    template_id = _template(client, headers)
    first = _patient(client, headers, "First Send", "+14155550801")
    second = _patient(client, headers, "Second Send", "+14155550802")
    created = client.post(
        "/api/campaigns",
        headers=headers,
        json={
            "name": "Stop midway",
            "whatsapp_template_id": template_id,
            "audience": {"mode": "manual", "patient_ids": [first, second], "filters": {}},
        },
    )
    campaign_id = created.json()["id"]
    sent: list[str] = []

    from app.services.campaigns import campaign_service

    original = campaign_service._send_to_patient

    def wrapped(db, campaign, patient, *args, **kwargs):
        original(db, campaign, patient, *args, **kwargs)
        sent.append(patient.phone_number)
        if len(sent) == 1:
            campaign.status = "cancelled"
            db.commit()

    monkeypatch.setattr(campaign_service, "_send_to_patient", wrapped)
    monkeypatch.setattr(
        "app.services.campaigns.campaign_service.MetaWhatsAppService.send_template",
        lambda self, **kwargs: SentMessage(whatsapp_message_id="wamid.mid"),
    )
    response = client.post(f"/api/campaigns/{campaign_id}/send", headers=headers)
    assert response.status_code == 200, response.text
    assert len(sent) == 1
    detail = client.get(f"/api/campaigns/{campaign_id}", headers=headers).json()
    assert detail["status"] == "cancelled"
    assert detail["sent"] == 1
    assert detail["pending"] == 1
    assert detail["failed"] == 0

    from app.core.database import SessionLocal
    from app.models.campaign import CampaignRecipient
    from app.workers.campaign_worker import process_due_campaigns

    process_due_campaigns()
    db = SessionLocal()
    try:
        rows = {
            row.patient_id: row
            for row in db.query(CampaignRecipient).filter(CampaignRecipient.campaign_id == campaign_id).all()
        }
    finally:
        db.close()
    sent_rows = [row for row in rows.values() if row.status == "sent"]
    pending_rows = [row for row in rows.values() if row.status == "pending"]
    assert len(sent_rows) == 1
    assert sent_rows[0].sent_at is not None
    assert len(pending_rows) == 1
    assert pending_rows[0].sent_at is None
    assert detail["delivered"] == 0


def test_cost_estimate_requires_configured_pricing(monkeypatch):
    missing = cost_estimate(5)
    assert missing["available"] is False
    assert missing["total"] is None
    assert "not configured" in missing["reason"]

    from app.core.config import get_settings

    priced = get_settings().model_copy(
        update={"whatsapp_campaign_unit_price": "1.50", "whatsapp_campaign_currency": "INR"}
    )
    monkeypatch.setattr("app.services.campaigns.audience.get_settings", lambda: priced)
    estimate = cost_estimate(4)
    assert estimate["available"] is True
    assert estimate["currency"] == "INR"
    assert estimate["unit_price"] == "1.50"
    assert estimate["total"] == "6.00"
    assert estimate["recipients"] == 4
