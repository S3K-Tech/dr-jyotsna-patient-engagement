"""Staff free-form replies respect STOP and the 24-hour window, not marketing rules."""

import json
import time
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.patient import Patient
from tests.test_faq_flow import _approve_answered, _payload, _record_sends, _signed


@pytest.fixture(autouse=True)
def live_staff_replies(monkeypatch):
    monkeypatch.setattr(get_settings(), "whatsapp_reply_delivery", "live")
    monkeypatch.setattr(get_settings(), "whatsapp_test_recipients", "")


def _patient(client: TestClient, headers: dict[str, str], name: str, phone: str) -> dict:
    response = client.post(
        "/api/patients",
        headers=headers,
        json={"name": name, "phone_number": phone, "opt_in": True, "consent_source": "Front desk"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _inbound(client: TestClient, phone: str, message_id: str, text: str) -> None:
    payload = json.loads(_payload(phone, message_id, text))
    payload["entry"][0]["changes"][0]["value"]["messages"][0]["timestamp"] = str(int(time.time()))
    raw = json.dumps(payload).encode()
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200


def _open_conversation(client: TestClient, headers: dict[str, str], patient_id: str) -> dict:
    listed = client.get("/api/conversations", headers=headers).json()["items"]
    match = next(item for item in listed if item["patient_id"] == patient_id)
    return client.get(f"/api/conversations/{match['id']}", headers=headers).json()


def _reply(client: TestClient, headers: dict[str, str], conversation_id: str, body: str = "We can see you at 4pm."):
    return client.post(
        f"/api/conversations/{conversation_id}/reply",
        headers=headers,
        json={"body": body},
    )


def test_admin_can_reply_inside_the_service_window(client: TestClient, auth_header, monkeypatch):
    sent = _record_sends(monkeypatch)
    patient = _patient(client, auth_header, "Window Open", "+14155550801")
    _inbound(client, "14155550801", "wamid.in.reply.801", "Can I come today?")
    conversation = _open_conversation(client, auth_header, patient["id"])
    assert conversation["service_window_open"] is True
    assert conversation["replies_allowed"] is True
    assert conversation["reply_block"] is None

    before = len(sent)
    response = _reply(client, auth_header, conversation["id"])
    assert response.status_code == 200, response.text
    assert response.json()["replies_allowed"] is True
    assert any(item.get("body") == "We can see you at 4pm." for item in sent[before:])


def test_opt_out_blocks_a_staff_reply_even_inside_the_window(client: TestClient, auth_header, monkeypatch):
    sent = _record_sends(monkeypatch)
    patient = _patient(client, auth_header, "Said Stop", "+14155550802")
    _inbound(client, "14155550802", "wamid.in.stop.802", "STOP")
    conversation = _open_conversation(client, auth_header, patient["id"])
    assert conversation["service_window_open"] is True
    assert conversation["replies_allowed"] is False
    assert conversation["reply_block"]["code"] == "opted_out"

    before = len(sent)
    response = _reply(client, auth_header, conversation["id"])
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "opted_out"
    assert "opted out" in detail["message"].lower()
    assert not any(item.get("body") == "We can see you at 4pm." for item in sent[before:])


def test_closed_service_window_still_blocks_an_eligible_patient(client: TestClient, auth_header, monkeypatch):
    _record_sends(monkeypatch)
    patient = _patient(client, auth_header, "Window Closed", "+14155550803")
    _inbound(client, "14155550803", "wamid.in.old.803", "Hello")
    conversation = _open_conversation(client, auth_header, patient["id"])
    with SessionLocal() as db:
        row = db.get(Conversation, conversation["id"])
        row.last_inbound_at = datetime.now(UTC) - timedelta(hours=25)
        db.commit()

    refreshed = client.get(f"/api/conversations/{conversation['id']}", headers=auth_header).json()
    assert refreshed["service_window_open"] is False
    assert refreshed["replies_allowed"] is True

    response = _reply(client, auth_header, conversation["id"])
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "service_window_closed"
    assert "24-hour" in detail["message"]


def test_inactive_patient_can_still_receive_a_support_reply(client: TestClient, auth_header, monkeypatch):
    sent = _record_sends(monkeypatch)
    patient = _patient(client, auth_header, "Inactive Writer", "+14155550804")
    assert client.patch(
        f"/api/patients/{patient['id']}",
        headers=auth_header,
        json={"status": "inactive"},
    ).status_code == 200
    shown = client.get(f"/api/patients/{patient['id']}", headers=auth_header).json()
    assert shown["send_eligibility"]["replies_allowed"] is True
    assert shown["send_eligibility"]["campaigns_allowed"] is False
    assert shown["send_eligibility"]["reminders_allowed"] is False

    _inbound(client, "14155550804", "wamid.in.inactive.804", "I still need help")
    conversation = _open_conversation(client, auth_header, patient["id"])
    assert conversation["replies_allowed"] is True
    response = _reply(client, auth_header, conversation["id"])
    assert response.status_code == 200, response.text
    assert any(item.get("body") == "We can see you at 4pm." for item in sent)


def test_unknown_number_without_marketing_opt_in_can_receive_a_support_reply(
    client: TestClient, auth_header, monkeypatch
):
    sent = _record_sends(monkeypatch)
    _inbound(client, "14155550805", "wamid.in.unknown.805", "Are you open today?")
    listed = client.get("/api/conversations", headers=auth_header).json()["items"]
    conversation = client.get(f"/api/conversations/{listed[0]['id']}", headers=auth_header).json()
    patient = client.get(f"/api/patients/{conversation['patient_id']}", headers=auth_header).json()
    assert patient["send_eligibility"]["consent_state"] == "no_opt_in"
    assert patient["send_eligibility"]["replies_allowed"] is True
    assert conversation["replies_allowed"] is True

    response = _reply(client, auth_header, conversation["id"])
    assert response.status_code == 200, response.text
    assert any(item.get("body") == "We can see you at 4pm." for item in sent)


def test_household_stop_blocks_a_reply_on_the_shared_number(client: TestClient, auth_header, monkeypatch):
    sent = _record_sends(monkeypatch)
    owner = _patient(client, auth_header, "Phone Owner", "+14155550806")
    with SessionLocal() as db:
        member = Patient(
            name="Household Member",
            phone_number=owner["phone_number"],
            is_primary_contact=False,
            source="import",
        )
        db.add(member)
        db.commit()
        member_id = member.id
    assert client.post(f"/api/patients/{member_id}/opt-out", headers=auth_header).status_code == 200

    _inbound(client, "14155550806", "wamid.in.house.806", "Hello from the family phone")
    conversation = _open_conversation(client, auth_header, owner["id"])
    assert conversation["reply_block"]["code"] == "phone_opted_out"

    before = len(sent)
    response = _reply(client, auth_header, conversation["id"])
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "phone_opted_out"
    assert not any(item.get("body") == "We can see you at 4pm." for item in sent[before:])


def test_start_after_stop_allows_a_staff_reply_again(client: TestClient, auth_header, monkeypatch):
    sent = _record_sends(monkeypatch)
    patient = _patient(client, auth_header, "Back Again", "+14155550807")
    _inbound(client, "14155550807", "wamid.in.stop.807", "STOP")
    conversation = _open_conversation(client, auth_header, patient["id"])
    assert _reply(client, auth_header, conversation["id"]).status_code == 409

    _inbound(client, "14155550807", "wamid.in.start.807", "START")
    refreshed = client.get(f"/api/conversations/{conversation['id']}", headers=auth_header).json()
    assert refreshed["replies_allowed"] is True
    assert refreshed["reply_block"] is None
    before = len(sent)
    response = _reply(client, auth_header, conversation["id"])
    assert response.status_code == 200, response.text
    assert any(item.get("body") == "We can see you at 4pm." for item in sent[before:])


def test_faq_does_not_keep_replying_after_a_stop(client: TestClient, auth_header, monkeypatch):
    _approve_answered(client, auth_header)
    sent = _record_sends(monkeypatch)
    patient = _patient(client, auth_header, "No More Faq", "+14155550808")
    _inbound(client, "14155550808", "wamid.in.stop.808", "STOP")
    after_stop = len(sent)
    _inbound(client, "14155550808", "wamid.in.faq.808", "What is rhinoplasty?")
    assert len(sent) == after_stop
    conversation = _open_conversation(client, auth_header, patient["id"])
    assert conversation["replies_allowed"] is False
    assert all("surgical procedure" not in str(item.get("body") or "") for item in sent)


def test_dry_run_staff_reply_is_stored_but_not_sent(client: TestClient, auth_header, monkeypatch):
    monkeypatch.setattr(get_settings(), "whatsapp_reply_delivery", "dry_run")
    sent = _record_sends(monkeypatch)
    patient = _patient(client, auth_header, "Dry Run", "+14155550809")
    _inbound(client, "14155550809", "wamid.in.dry.809", "Can someone help?")
    conversation = _open_conversation(client, auth_header, patient["id"])
    before = len(sent)
    response = _reply(client, auth_header, conversation["id"], "This is only a simulation.")
    assert response.status_code == 200, response.text
    assert len(sent) == before
    messages = response.json()["messages"]
    staff = [item for item in messages if item["sender"] == "admin"]
    assert staff
    assert staff[-1]["content"] == "This is only a simulation."
    assert staff[-1]["delivery_status"] == "skipped"
    assert "not sent" in (staff[-1]["delivery_note"] or "").lower()
    with SessionLocal() as db:
        transport = db.query(Message).filter(Message.conversation_id == conversation["id"], Message.direction == "outbound").order_by(Message.created_at.desc()).first()
        assert transport is not None
        assert transport.whatsapp_message_id is None
        assert transport.status == "skipped"
        assert transport.error_code == "dry_run"


def test_test_recipient_allowlist_blocks_an_unauthorized_staff_reply(
    client: TestClient, auth_header, monkeypatch
):
    monkeypatch.setattr(get_settings(), "whatsapp_reply_delivery", "live")
    monkeypatch.setattr(get_settings(), "whatsapp_test_recipients", "+14155550810")
    sent = _record_sends(monkeypatch)
    patient = _patient(client, auth_header, "Not On List", "+14155550811")
    _inbound(client, "14155550811", "wamid.in.block.811", "Hello")
    conversation = _open_conversation(client, auth_header, patient["id"])
    before = len(sent)
    response = _reply(client, auth_header, conversation["id"], "Should not leave the clinic.")
    assert response.status_code == 200, response.text
    assert len(sent) == before
    staff = [item for item in response.json()["messages"] if item["sender"] == "admin"]
    assert staff[-1]["delivery_status"] == "skipped"
    assert "test number" in (staff[-1]["delivery_note"] or "").lower()


def test_authorized_test_recipient_is_sent_when_live(client: TestClient, auth_header, monkeypatch):
    monkeypatch.setattr(get_settings(), "whatsapp_reply_delivery", "live")
    monkeypatch.setattr(get_settings(), "whatsapp_test_recipients", "+14155550812")
    sent = _record_sends(monkeypatch)
    patient = _patient(client, auth_header, "On List", "+14155550812")
    _inbound(client, "14155550812", "wamid.in.allow.812", "Hello")
    conversation = _open_conversation(client, auth_header, patient["id"])
    response = _reply(client, auth_header, conversation["id"], "Allowed live reply.")
    assert response.status_code == 200, response.text
    assert any(item.get("body") == "Allowed live reply." for item in sent)
    staff = [item for item in response.json()["messages"] if item["sender"] == "admin"]
    assert staff[-1]["delivery_status"] == "sent"

