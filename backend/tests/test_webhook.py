import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.services.whatsapp.signatures import verify_meta_signature, verify_subscription


def test_signature_round_trip():
    body = b'{"object":"whatsapp_business_account"}'
    secret = "test-app-secret"
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_meta_signature(body, f"sha256={digest}", secret)
    assert not verify_meta_signature(body, f"sha256={digest}", "other")
    assert not verify_meta_signature(body, None, secret)


def test_verify_token():
    assert verify_subscription("subscribe", "test-verify-token", "test-verify-token")
    assert not verify_subscription("subscribe", "nope", "test-verify-token")
    assert not verify_subscription("unsubscribe", "test-verify-token", "test-verify-token")


def test_webhook_handshake(client: TestClient):
    ok = client.get(
        "/api/webhooks/whatsapp",
        params={"hub.mode": "subscribe", "hub.verify_token": "test-verify-token", "hub.challenge": "12345"},
    )
    assert ok.status_code == 200
    assert ok.text == "12345"
    denied = client.get(
        "/api/webhooks/whatsapp",
        params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "12345"},
    )
    assert denied.status_code == 403


def test_webhook_rejects_bad_signature(client: TestClient):
    response = client.post("/api/webhooks/whatsapp", content=b"{}", headers={"X-Hub-Signature-256": "sha256=deadbeef"})
    assert response.status_code == 403


def _signed(body: bytes) -> dict[str, str]:
    digest = hmac.new(b"test-app-secret", body, hashlib.sha256).hexdigest()
    return {"X-Hub-Signature-256": f"sha256={digest}", "Content-Type": "application/json"}


def test_inbound_message_does_not_opt_in(client: TestClient, monkeypatch):
    from app.services.whatsapp.meta_whatsapp_service import SentMessage

    counter = {"n": 0}

    def send(self, **kwargs):
        counter["n"] += 1
        return SentMessage(whatsapp_message_id=f"wamid.reply.{counter['n']}")

    monkeypatch.setattr(
        "app.services.conversations.conversation_service.MetaWhatsAppService.send_text",
        send,
    )
    monkeypatch.setattr(
        "app.services.conversations.conversation_service.MetaWhatsAppService.send_interactive",
        send,
    )
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "contacts": [{"wa_id": "14155552671", "profile": {"name": "Asha"}}],
                            "messages": [
                                {
                                    "from": "14155552671",
                                    "id": "wamid.inbound",
                                    "timestamp": "1710000000",
                                    "type": "text",
                                    "text": {"body": "What are your clinic hours?"},
                                }
                            ],
                        }
                    }
                ]
            }
        ],
    }
    raw = json.dumps(payload).encode()
    response = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert response.status_code == 200, response.text

    login = client.post("/api/auth/login", json={"email": "admin@clinic.test", "password": "local-test-password"})
    token = login.json()["access_token"]
    patients = client.get("/api/patients", headers={"Authorization": f"Bearer {token}"})
    assert patients.status_code == 200
    body = patients.json()
    assert body["total"] == 1
    assert body["items"][0]["whatsapp_opt_in"] is False
    assert body["items"][0]["name"] == "Asha"
