"""Inbox listing, unread state, and the doctor's daily conversation overview."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.models.conversation import Conversation
from tests.test_conversation_reply import _inbound, _open_conversation, _patient, _reply
from tests.test_faq_flow import _approve_answered, _record_sends


def test_all_conversations_include_needs_attention_and_faq(
    client: TestClient, auth_header, monkeypatch
):
    _approve_answered(client, auth_header)
    _record_sends(monkeypatch)
    faq = _patient(client, auth_header, "Faq Patient", "+14155554001")
    _inbound(client, "14155554001", "wamid.inbox.faq", "What is rhinoplasty?")
    waiting = _patient(client, auth_header, "Waiting Patient", "+14155554002")
    _inbound(client, "14155554002", "wamid.inbox.wait", "Please talk to a receptionist")

    listed = client.get("/api/conversations", headers=auth_header).json()
    names = {item["patient_name"] for item in listed["items"]}
    assert "Faq Patient" in names
    assert "Waiting Patient" in names
    attention = client.get("/api/conversations?kind=attention", headers=auth_header).json()
    assert {item["patient_name"] for item in attention["items"]} == {"Waiting Patient"}
    overview = client.get("/api/conversations/overview", headers=auth_header).json()
    assert overview["needs_attention"] == 1
    assert overview["faq_conversations"] == 1


def test_search_matches_name_or_phone(client: TestClient, auth_header, monkeypatch):
    _record_sends(monkeypatch)
    _patient(client, auth_header, "Meera Shah", "+14155554003")
    _inbound(client, "14155554003", "wamid.inbox.search", "Hello")
    _patient(client, auth_header, "Other Person", "+14155554004")
    _inbound(client, "14155554004", "wamid.inbox.other", "Hi")

    by_name = client.get("/api/conversations?q=Meera", headers=auth_header).json()["items"]
    assert [item["patient_name"] for item in by_name] == ["Meera Shah"]
    by_phone = client.get("/api/conversations?q=4155554003", headers=auth_header).json()["items"]
    assert [item["patient_name"] for item in by_phone] == ["Meera Shah"]


def test_unread_clears_on_open_without_resolving_attention(
    client: TestClient, auth_header, monkeypatch
):
    _record_sends(monkeypatch)
    patient = _patient(client, auth_header, "Unread Patient", "+14155554005")
    _inbound(client, "14155554005", "wamid.inbox.unread", "Please talk to a receptionist")
    listed = client.get("/api/conversations", headers=auth_header).json()["items"]
    match = next(item for item in listed if item["patient_id"] == patient["id"])
    assert match["unread"] is True
    unread = client.get("/api/conversations?kind=unread", headers=auth_header).json()["items"]
    assert any(item["id"] == match["id"] for item in unread)

    opened = client.get(f"/api/conversations/{match['id']}", headers=auth_header).json()
    assert opened["attention_required"] is True
    refreshed = client.get("/api/conversations", headers=auth_header).json()["items"]
    after = next(item for item in refreshed if item["id"] == match["id"])
    assert after["unread"] is False
    overview = client.get("/api/conversations/overview", headers=auth_header).json()
    assert overview["needs_attention"] == 1


def test_daily_overview_uses_stored_activity(client: TestClient, auth_header, monkeypatch):
    _record_sends(monkeypatch)
    patient = _patient(client, auth_header, "Today Patient", "+14155554006")
    _inbound(client, "14155554006", "wamid.inbox.today", "Please talk to a receptionist")
    conversation = _open_conversation(client, auth_header, patient["id"])
    overview = client.get("/api/conversations/overview", headers=auth_header).json()
    assert overview["active_today"] == 1
    assert overview["new_today"] == 1
    assert overview["incoming_today"] == 1
    assert overview["awaiting_staff_reply"] == 1
    assert overview["needs_attention"] >= 1
    assert overview["resolved_today"] == 0
    assert overview["today_items"][0]["patient_name"] == "Today Patient"
    assert overview["today_items"][0]["last_message"]

    resolved = client.post(f"/api/conversations/{conversation['id']}/resolve", headers=auth_header)
    assert resolved.status_code == 200, resolved.text
    after = client.get("/api/conversations/overview", headers=auth_header).json()
    assert after["resolved_today"] == 1
    assert after["needs_attention"] == 0


def test_list_preview_is_the_latest_message_not_only_the_patient(
    client: TestClient, auth_header, monkeypatch
):
    _record_sends(monkeypatch)
    patient = _patient(client, auth_header, "Preview Patient", "+14155554007")
    _inbound(client, "14155554007", "wamid.inbox.preview", "Patient said this")
    conversation = _open_conversation(client, auth_header, patient["id"])
    assert _reply(client, auth_header, conversation["id"], "Clinic said this").status_code == 200
    listed = client.get("/api/conversations", headers=auth_header).json()["items"]
    match = next(item for item in listed if item["id"] == conversation["id"])
    assert match["last_message"] == "Clinic said this"
    assert match["last_message_sender"] == "admin"
    assert match["last_patient_message"] == "Patient said this"


def test_old_conversation_is_not_counted_as_today(client: TestClient, auth_header, monkeypatch):
    _record_sends(monkeypatch)
    patient = _patient(client, auth_header, "Yesterday Patient", "+14155554008")
    _inbound(client, "14155554008", "wamid.inbox.old", "Old hello")
    listed = client.get("/api/conversations", headers=auth_header).json()["items"]
    conversation_id = next(item["id"] for item in listed if item["patient_id"] == patient["id"])
    with SessionLocal() as db:
        row = db.get(Conversation, conversation_id)
        past = datetime.now(UTC) - timedelta(days=2)
        row.created_at = past
        row.updated_at = past
        row.last_message_at = past
        row.last_inbound_at = past
        db.commit()
    overview = client.get("/api/conversations/overview", headers=auth_header).json()
    assert overview["active_today"] == 0
    assert overview["new_today"] == 0
    assert overview["incoming_today"] == 1
