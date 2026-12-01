"""Unknown questions, human handoff, webhook acknowledgement, and outbound idempotency.

WhatsApp sends are mocked. These tests do not call Meta or a production database.
"""

import json
import time

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.models.conversation import Conversation, ConversationMessage
from app.models.enums import DeliveryStatus
from app.models.message import Message
from app.models.webhook_event import WebhookEvent
from app.services.conversations.conversation_service import TAKEOVER_TEXT, ConversationService
from app.services.faq.flow import HANDOFF_TEXT, UNMATCHED_TEXT
from app.services.faq.matching import decide
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError, SentMessage
from tests.test_faq_flow import APPROVED, _approve_answered, _payload, _record_sends, _signed


def _now_payload(phone: str, message_id: str, text: str) -> bytes:
    payload = json.loads(_payload(phone, message_id, text))
    payload["entry"][0]["changes"][0]["value"]["messages"][0]["timestamp"] = str(int(time.time()))
    return json.dumps(payload).encode()


def _messages() -> list[Message]:
    with SessionLocal() as db:
        return db.query(Message).order_by(Message.created_at.asc()).all()


def _events() -> list[WebhookEvent]:
    with SessionLocal() as db:
        return db.query(WebhookEvent).all()


def _conversation() -> Conversation:
    with SessionLocal() as db:
        row = db.query(Conversation).one()
        db.expunge(row)
        return row


def _thread() -> list[str]:
    with SessionLocal() as db:
        rows = db.query(ConversationMessage).order_by(ConversationMessage.created_at.asc()).all()
        return [row.content for row in rows]


def test_explicit_human_requests_are_handoffs():
    for text in (
        "I want to talk to a human",
        "Can I speak with a receptionist?",
        "Please get me a staff member",
        "I need to talk to the doctor",
    ):
        match = decide(text, None, APPROVED)
        assert match.kind == "handoff", text
        assert match.reason == "human_requested", text


def test_unknown_medical_question_is_handed_to_staff_with_the_original_wording(
    client: TestClient, auth_header, monkeypatch
):
    _approve_answered(client, auth_header)
    sent = _record_sends(monkeypatch)
    question = "Should I take antibiotics for this ear infection?"
    raw = _payload("14155551001", "wamid.med.1", question)
    response = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert response.status_code == 200, response.text
    assert len(sent) == 1
    assert "antibiotic" not in sent[0]["body"].lower() or "clinic" in sent[0]["body"].lower()
    assert "mg" not in sent[0]["body"].lower()
    assert "menu:rhinoplasty" not in json.dumps(sent)

    overview = client.get("/api/conversations/overview", headers=auth_header).json()
    assert overview["needs_attention"] == 1
    assert overview["human_conversations"] == 1
    item = overview["attention_items"][0]
    assert question in item["last_message"]
    assert item["reason"] in {"medical_question", "faq_not_found"}
    assert item["ai_enabled"] is True
    assert item["status"] == "pending_human"

    detail = client.get(f"/api/conversations/{item['id']}", headers=auth_header).json()
    assert question in [row["content"] for row in detail["messages"]]
    assert detail["ai_enabled"] is True
    assert any(row["sender"] == "patient" and row["content"] == question for row in detail["messages"])


def test_unmatched_question_is_acknowledged_once_and_visible_to_staff(
    client: TestClient, auth_header, monkeypatch
):
    _approve_answered(client, auth_header)
    sent = _record_sends(monkeypatch)
    question = "what is the wifi password"
    raw = _payload("14155551002", "wamid.unknown.1", question)
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert sent[0]["body"] == UNMATCHED_TEXT
    follow = _payload("14155551002", "wamid.unknown.2", "hello?")
    assert client.post("/api/webhooks/whatsapp", content=follow, headers=_signed(follow)).status_code == 200
    assert sent[-1]["body"].startswith("Hi! Welcome")
    assert question in _thread()
    stored = _conversation()
    assert stored.status != "pending_human"
    assert stored.attention_required is True
    assert stored.attention_reason == "faq_not_found"


def test_takeover_stops_the_bot_until_staff_return_it_and_opt_out_still_works(
    client: TestClient, auth_header, monkeypatch
):
    _approve_answered(client, auth_header)
    sent = _record_sends(monkeypatch)
    phone = "14155551003"
    first = _now_payload(phone, "wamid.human.1", "Can I speak with a receptionist?")
    assert client.post("/api/webhooks/whatsapp", content=first, headers=_signed(first)).status_code == 200
    assert sent[-1]["body"] == HANDOFF_TEXT
    conversation_id = client.get("/api/conversations", headers=auth_header).json()["items"][0]["id"]

    during = _now_payload(phone, "wamid.human.2", "What is rhinoplasty?")
    assert client.post("/api/webhooks/whatsapp", content=during, headers=_signed(during)).status_code == 200
    assert len(sent) == 1

    taken = client.post(f"/api/conversations/{conversation_id}/takeover", headers=auth_header)
    assert taken.status_code == 200, taken.text
    body = taken.json()
    assert body["ai_enabled"] is False
    assert body["status"] == "pending_human"
    assert body["assigned_to"]
    assert sent[-1]["body"] == TAKEOVER_TEXT

    with SessionLocal() as db:
        row = db.get(Conversation, conversation_id)
        assert row is not None
        assert row.ai_enabled is False
        assert row.status == "pending_human"

    still = _now_payload(phone, "wamid.human.3", "Are you there?")
    assert client.post("/api/webhooks/whatsapp", content=still, headers=_signed(still)).status_code == 200
    assert len(sent) == 2

    released = client.post(f"/api/conversations/{conversation_id}/release", headers=auth_header)
    assert released.status_code == 200, released.text
    assert released.json()["ai_enabled"] is True
    assert released.json()["status"] == "open"
    assert released.json()["attention_required"] is False

    menu = _now_payload(phone, "wamid.human.4", "Hi")
    assert client.post("/api/webhooks/whatsapp", content=menu, headers=_signed(menu)).status_code == 200
    assert sent[-1]["body"].startswith("Hi! Welcome")

    client.post(f"/api/conversations/{conversation_id}/takeover", headers=auth_header)
    before_stop = len(sent)
    stop = _now_payload(phone, "wamid.human.5", "STOP")
    assert client.post("/api/webhooks/whatsapp", content=stop, headers=_signed(stop)).status_code == 200
    assert "opted out" in sent[-1]["body"].lower()
    assert len(sent) == before_stop + 1
    patient = client.get("/api/patients", headers=auth_header).json()["items"][0]
    assert patient["whatsapp_opt_in"] is False

    after = _now_payload(phone, "wamid.human.6", "What is rhinoplasty?")
    assert client.post("/api/webhooks/whatsapp", content=after, headers=_signed(after)).status_code == 200
    assert len(sent) == before_stop + 1


def test_resolve_after_takeover_does_not_resume_the_bot(client: TestClient, auth_header, monkeypatch):
    _approve_answered(client, auth_header)
    sent = _record_sends(monkeypatch)
    raw = _now_payload("14155551004", "wamid.hold.1", "I want a human")
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    conversation_id = client.get("/api/conversations", headers=auth_header).json()["items"][0]["id"]
    assert client.post(f"/api/conversations/{conversation_id}/takeover", headers=auth_header).status_code == 200
    assert client.post(f"/api/conversations/{conversation_id}/resolve", headers=auth_header).status_code == 200
    before = len(sent)
    follow = _now_payload("14155551004", "wamid.hold.2", "Hi")
    assert client.post("/api/webhooks/whatsapp", content=follow, headers=_signed(follow)).status_code == 200
    assert len(sent) == before
    detail = client.get(f"/api/conversations/{conversation_id}", headers=auth_header).json()
    assert detail["ai_enabled"] is False
    assert detail["attention_required"] is True


def test_valid_webhook_is_stored_and_a_bad_signature_is_rejected(client: TestClient, monkeypatch):
    _record_sends(monkeypatch)
    raw = _payload("14155551005", "wamid.valid.1", "Hi")
    response = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert response.status_code == 200, response.text
    assert response.json()["ok"] is True
    stored = _events()
    assert len(stored) == 1
    assert stored[0].processed is True
    assert stored[0].processing_error is None

    rejected = client.post(
        "/api/webhooks/whatsapp",
        content=raw,
        headers={"X-Hub-Signature-256": "sha256=deadbeef", "Content-Type": "application/json"},
    )
    assert rejected.status_code == 403
    assert len(_events()) == 1


def test_invalid_payload_is_acknowledged_without_a_retryable_failure(client: TestClient):
    raw = b"this is not json"
    response = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert response.status_code == 200
    assert response.json()["ignored"] == "invalid_payload"
    assert _events() == []
    listed = client.post(
        "/api/webhooks/whatsapp",
        content=b"[1, 2, 3]",
        headers=_signed(b"[1, 2, 3]"),
    )
    assert listed.status_code == 200
    assert listed.json()["ignored"] == "invalid_payload"


def test_duplicate_event_does_not_duplicate_the_inbound_or_the_reply(client: TestClient, monkeypatch):
    sent = _record_sends(monkeypatch)
    raw = _payload("14155551006", "wamid.dup.1", "Hi")
    headers = _signed(raw)
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=headers).status_code == 200
    again = client.post("/api/webhooks/whatsapp", content=raw, headers=headers)
    assert again.status_code == 200
    assert again.json()["duplicate"] is True
    assert len(sent) == 1
    inbound = [row for row in _messages() if row.direction == "inbound"]
    outbound = [row for row in _messages() if row.direction == "outbound"]
    assert len(inbound) == 1
    assert len(outbound) == 1
    assert outbound[0].idempotency_key == "reply:wamid.dup.1:0"
    assert _thread().count("Hi") == 1


def test_processing_failure_returns_503_and_a_retry_keeps_the_inbound_message(
    client: TestClient, monkeypatch
):
    sent = _record_sends(monkeypatch)
    calls = {"n": 0}
    original = ConversationService.ingest_inbound

    def flaky(self, db, raw, contacts):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("database blip")
        return original(self, db, raw, contacts)

    monkeypatch.setattr(ConversationService, "ingest_inbound", flaky)
    raw = _payload("14155551007", "wamid.fail.1", "Hi")
    failed = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert failed.status_code == 503
    assert failed.json()["retry"] is True
    assert _events()[0].processed is False
    assert "database blip" in (_events()[0].processing_error or "")
    assert sent == []

    monkeypatch.setattr(ConversationService, "ingest_inbound", original)
    recovered = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert recovered.status_code == 200, recovered.text
    assert _events()[0].processed is True
    inbound = [row for row in _messages() if row.direction == "inbound"]
    assert len(inbound) == 1
    assert inbound[0].content == "Hi"
    assert len(sent) == 1


def test_failure_before_the_provider_call_is_retried(client: TestClient, monkeypatch):
    sent = _record_sends(monkeypatch)
    original_claim = ConversationService._claim_pending

    def fail_claim(self, db, message):
        raise RuntimeError("stopped before send")

    monkeypatch.setattr(ConversationService, "_claim_pending", fail_claim)
    raw = _payload("14155551008", "wamid.before.1", "Hi")
    failed = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert failed.status_code == 503
    assert sent == []
    reserved = [row for row in _messages() if row.direction == "outbound"]
    assert len(reserved) == 1
    assert reserved[0].status == DeliveryStatus.pending.value
    assert reserved[0].whatsapp_message_id is None

    monkeypatch.setattr(ConversationService, "_claim_pending", original_claim)
    recovered = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert recovered.status_code == 200, recovered.text
    assert len(sent) == 1
    outbound = [row for row in _messages() if row.direction == "outbound"]
    assert len(outbound) == 1
    assert outbound[0].status == DeliveryStatus.sent.value
    assert outbound[0].whatsapp_message_id


def test_permanent_provider_failure_is_not_sent_again(client: TestClient, monkeypatch):
    calls = {"n": 0}

    def fail(self, **kwargs):
        calls["n"] += 1
        raise MetaAPIError("template rejected", retryable=False, ambiguous=False)

    monkeypatch.setattr("app.services.conversations.conversation_service.MetaWhatsAppService.send_text", fail)
    monkeypatch.setattr(
        "app.services.conversations.conversation_service.MetaWhatsAppService.send_interactive",
        fail,
    )
    raw = _payload("14155551009", "wamid.perm.1", "Hi")
    first = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert first.status_code == 200, first.text
    assert calls["n"] == 2
    outbound = [row for row in _messages() if row.direction == "outbound"]
    assert outbound[0].status == DeliveryStatus.failed.value
    assert outbound[0].error_code == "permanent"
    second = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert second.status_code == 200
    assert calls["n"] == 2


def test_retryable_provider_failure_is_sent_once_on_recovery(client: TestClient, monkeypatch):
    calls = {"n": 0}

    def flaky(self, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise MetaAPIError("busy", status_code=503, retryable=True, ambiguous=False)
        return SentMessage(whatsapp_message_id="wamid.out.retry")

    monkeypatch.setattr("app.services.conversations.conversation_service.MetaWhatsAppService.send_text", flaky)
    monkeypatch.setattr(
        "app.services.conversations.conversation_service.MetaWhatsAppService.send_interactive",
        flaky,
    )
    raw = _payload("14155551010", "wamid.retry.1", "Hi")
    failed = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert failed.status_code == 503
    assert calls["n"] == 1
    assert [row for row in _messages() if row.direction == "outbound"][0].error_code == "retryable"

    recovered = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert recovered.status_code == 200, recovered.text
    assert calls["n"] == 2
    outbound = [row for row in _messages() if row.direction == "outbound"]
    assert len(outbound) == 1
    assert outbound[0].status == DeliveryStatus.sent.value
    assert outbound[0].whatsapp_message_id == "wamid.out.retry"
    assert sum(1 for text in _thread() if text.startswith("Hi! Welcome")) == 1


def test_uncertain_delivery_is_not_resent(client: TestClient, monkeypatch):
    calls = {"n": 0}

    def accept(self, **kwargs):
        calls["n"] += 1
        return SentMessage(whatsapp_message_id="wamid.out.uncertain")

    monkeypatch.setattr("app.services.conversations.conversation_service.MetaWhatsAppService.send_text", accept)
    monkeypatch.setattr(
        "app.services.conversations.conversation_service.MetaWhatsAppService.send_interactive",
        accept,
    )

    def lose_ack(self, db, patient, conversation, message, whatsapp_message_id, *, sender, message_type):
        raise RuntimeError("crashed after Meta accepted the message")

    monkeypatch.setattr(ConversationService, "_complete_outbound", lose_ack)
    raw = _payload("14155551011", "wamid.uncertain.1", "Hi")
    failed = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert failed.status_code == 503
    assert calls["n"] == 1
    outbound = [row for row in _messages() if row.direction == "outbound"]
    assert len(outbound) == 1
    assert outbound[0].status == DeliveryStatus.sending.value
    assert outbound[0].whatsapp_message_id is None

    recovered = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert recovered.status_code == 200, recovered.text
    assert calls["n"] == 1
    outbound = [row for row in _messages() if row.direction == "outbound"]
    assert len(outbound) == 1
    assert outbound[0].status == DeliveryStatus.uncertain.value
    assert outbound[0].whatsapp_message_id is None
    assert any("not sent again" in text.lower() for text in _thread())
