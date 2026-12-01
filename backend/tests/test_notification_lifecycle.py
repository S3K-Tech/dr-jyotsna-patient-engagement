"""Needs Attention stays until staff mark the conversation resolved.

WhatsApp sends are mocked. Opening, reading, and replying must not clear the flag.
"""

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.conversation import Conversation
from tests.test_conversation_reply import _inbound, _open_conversation, _patient, _reply
from tests.test_faq_flow import _approve_answered, _record_sends


def test_notification_lifecycle_survives_open_and_reply(
    client: TestClient, auth_header, monkeypatch
):
    _approve_answered(client, auth_header)
    monkeypatch.setattr(get_settings(), "whatsapp_reply_delivery", "live")
    monkeypatch.setattr(get_settings(), "whatsapp_test_recipients", "")
    sent = _record_sends(monkeypatch)
    patient = _patient(client, auth_header, "Needs Person", "+14155553001")
    _inbound(client, "14155553001", "wamid.note.1", "Please talk to a receptionist")

    overview = client.get("/api/conversations/overview", headers=auth_header).json()
    assert overview["needs_attention"] == 1
    item = overview["attention_items"][0]
    assert item["reason"] == "human_requested"
    assert item["attention_at"]
    first_flagged = item["attention_at"]
    conversation_id = item["id"]

    opened = client.get(f"/api/conversations/{conversation_id}", headers=auth_header)
    assert opened.status_code == 200
    assert opened.json()["attention_required"] is True
    still = client.get("/api/conversations/overview", headers=auth_header).json()
    assert still["needs_attention"] == 1
    assert still["attention_items"][0]["attention_at"] == first_flagged

    replied = _reply(client, auth_header, conversation_id, "We will call you shortly.")
    assert replied.status_code == 200, replied.text
    assert replied.json()["attention_required"] is True
    after_reply = client.get("/api/conversations/overview", headers=auth_header).json()
    assert after_reply["needs_attention"] == 1
    assert after_reply["attention_items"][0]["id"] == conversation_id
    assert after_reply["attention_items"][0]["attention_at"] == first_flagged

    _inbound(client, "14155553001", "wamid.note.2", "Also I am very disappointed")
    duplicate = client.get("/api/conversations/overview", headers=auth_header).json()
    assert duplicate["needs_attention"] == 1
    assert len(duplicate["attention_items"]) == 1
    assert duplicate["attention_items"][0]["id"] == conversation_id
    assert duplicate["attention_items"][0]["attention_at"] == first_flagged

    resolved = client.post(f"/api/conversations/{conversation_id}/resolve", headers=auth_header)
    assert resolved.status_code == 200
    assert resolved.json()["attention_required"] is False
    cleared = client.get("/api/conversations/overview", headers=auth_header).json()
    assert cleared["needs_attention"] == 0
    assert cleared["attention_items"] == []

    _inbound(client, "14155553001", "wamid.note.3", "Can I speak with a receptionist again?")
    reopened = client.get("/api/conversations/overview", headers=auth_header).json()
    assert reopened["needs_attention"] == 1
    assert reopened["attention_items"][0]["id"] == conversation_id
    assert reopened["attention_items"][0]["reason"] == "human_requested"
    assert reopened["attention_items"][0]["attention_at"] != first_flagged

    with SessionLocal() as db:
        row = db.get(Conversation, conversation_id)
        assert row is not None
        assert row.attention_required is True
        assert row.attention_at is not None

    assert any(item.get("body") == "We will call you shortly." for item in sent)


def test_faq_answer_does_not_create_a_needs_attention_item(
    client: TestClient, auth_header, monkeypatch
):
    _approve_answered(client, auth_header)
    _record_sends(monkeypatch)
    _inbound(client, "14155553002", "wamid.note.faq", "What is rhinoplasty?")
    overview = client.get("/api/conversations/overview", headers=auth_header).json()
    assert overview["needs_attention"] == 0
    assert overview["faq_conversations"] == 1
