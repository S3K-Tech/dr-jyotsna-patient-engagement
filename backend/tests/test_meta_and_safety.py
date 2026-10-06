import json

import httpx

from app.core.config import Settings
from app.services.ai.gemini_ai_service import HANDOFF_REPLY, GeminiAIService, requires_human_handoff
from app.services.whatsapp.meta_whatsapp_service import MetaWhatsAppService
from app.services.whatsapp.phone import normalize_phone, to_whatsapp_recipient


def test_phone_normalization():
    assert normalize_phone("+1 415 555 2671") == "+14155552671"
    assert normalize_phone("9876543210", default_country_code="91") == "+919876543210"
    assert to_whatsapp_recipient("+919876543210") == "919876543210"


def test_personal_medical_request_is_handoff():
    reply = GeminiAIService().generate_reply(
        db=None,  # type: ignore[arg-type]
        patient_message="Can you diagnose my sinus infection and prescribe a medicine?",
        history=[],
    )
    assert reply.handoff is True
    assert reply.reply == HANDOFF_REPLY
    assert requires_human_handoff("what are clinic hours") is False


def test_interactive_list_uses_graph_api():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"messages": [{"id": "wamid.list"}]})

    settings = Settings(
        jwt_secret="x" * 40,
        whatsapp_phone_number_id="555",
        whatsapp_access_token="super-secret-token",
        whatsapp_api_version="v22.0",
        whatsapp_max_retries=1,
    )
    service = MetaWhatsAppService(settings, client=httpx.Client(transport=httpx.MockTransport(handler)))
    sent = service.send_interactive(
        to_e164="+14155552671",
        body="How can we help you today?",
        kind="list",
        list_button="Choose a topic",
        sections=[
            {
                "title": "Topics",
                "rows": [{"id": "faq:what_is_rhinoplasty", "title": "What is rhinoplasty?", "description": ""}],
            }
        ],
    )
    assert sent.whatsapp_message_id == "wamid.list"
    body = json.loads(seen[0].read().decode())
    assert body["type"] == "interactive"
    assert body["interactive"]["type"] == "list"
    assert body["interactive"]["action"]["button"] == "Choose a topic"
    assert body["interactive"]["action"]["sections"][0]["rows"][0]["id"] == "faq:what_is_rhinoplasty"


def test_template_send_uses_graph_api():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"messages": [{"id": "wamid.HBgL"}]})

    settings = Settings(
        jwt_secret="x" * 40,
        whatsapp_phone_number_id="555",
        whatsapp_access_token="super-secret-token",
        whatsapp_api_version="v22.0",
        whatsapp_max_retries=1,
    )
    service = MetaWhatsAppService(settings, client=httpx.Client(transport=httpx.MockTransport(handler)))
    sent = service.send_template(to_e164="+14155552671", template_name="clinic_update", language_code="en")
    assert sent.whatsapp_message_id == "wamid.HBgL"
    request = seen[0]
    assert request.url.host == "graph.facebook.com"
    assert request.url.path == "/v22.0/555/messages"
    assert request.headers["authorization"] == "Bearer super-secret-token"
    body = request.read().decode()
    assert "clinic_update" in body
    assert "14155552671" in body
    assert "super-secret-token" not in body
