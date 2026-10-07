import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.services.faq.content import STARTER_FAQS
from app.services.faq.flow import plan_turn
from app.services.faq.matching import decide
from app.services.whatsapp.meta_whatsapp_service import SentMessage


FAQS = list(STARTER_FAQS)


def test_exact_question_matches_saved_faq():
    match = decide("What is rhinoplasty?", None, FAQS)
    assert match.kind == "faq"
    assert match.faq_slug == "what_is_rhinoplasty"


def test_keyword_maps_nose_surgery_to_rhinoplasty():
    match = decide("tell me about nose surgery", None, FAQS)
    assert match.kind == "faq"
    assert match.faq_slug == "what_is_rhinoplasty"


def test_button_id_wins_over_typed_text():
    match = decide("hello there", "faq:recovery", FAQS)
    assert match.faq_slug == "recovery"


def test_typed_faq_id_matches():
    match = decide("what_is_rhinoplasty", None, FAQS)
    assert match.faq_slug == "what_is_rhinoplasty"


def test_personal_medical_question_is_not_answered_as_fact():
    plan = plan_turn("Do I have a deviated septum?", None, FAQS)
    body = plan.parts[0].body
    assert plan.attention_reason == "medical_question"
    assert "deviated septum" in body
    assert "only a clinical assessment" in body
    assert "A deviated septum means" not in body
    assert "yes" not in body.lower().split()
    assert plan.set_status == "pending_human"
    assert "passed your question to the clinic team" in body


def test_personal_suitability_and_medication_questions_go_to_the_clinic():
    for text in ("Am I a good candidate for rhinoplasty?", "Which medicine should I take for my sinus?"):
        plan = plan_turn(text, None, FAQS)
        assert plan.set_status == "pending_human", text
        assert plan.attention_reason == "medical_question", text
        assert plan.auto_resolved is False, text


def test_unknown_question_offers_the_clinic():
    plan = plan_turn("what is the wifi password", None, FAQS)
    assert plan.attention_reason == "faq_not_found"
    assert "don't have an answer" in plan.parts[0].body
    titles = [row.title for section in plan.parts[0].sections for row in section.rows]
    assert "Talk to clinic" in titles
    assert "View FAQs" in titles


def test_greeting_shows_welcome_options():
    plan = plan_turn("Hi", None, FAQS)
    assert "Welcome to Dr. Jyotsna Jagtap" in plan.parts[0].body
    titles = [row.title for section in plan.parts[0].sections for row in section.rows]
    assert titles[:5] == [
        "What is rhinoplasty?",
        "Who is a good candidate?",
        "What is recovery like?",
        "How consultation works",
        "ENT treatments",
    ]
    assert "Other question" in titles


def test_faq_answer_is_stored_text_and_offers_follow_ups():
    plan = plan_turn("What is rhinoplasty?", None, FAQS)
    assert plan.parts[0].body.startswith("Rhinoplasty is a surgical procedure")
    assert plan.auto_resolved is True
    titles = [row.title for section in plan.parts[1].sections for row in section.rows]
    assert "Who is a good candidate?" in titles
    assert "What is recovery like?" in titles
    assert "Talk to the clinic" in titles
    assert "Ask another question" in titles


def test_talk_to_clinic_is_a_handoff():
    plan = plan_turn("please talk to the clinic about my case", None, FAQS)
    assert plan.set_status == "pending_human"
    assert plan.attention_reason == "human_requested"
    assert "passed your request" in plan.parts[0].body


def _signed(body: bytes) -> dict[str, str]:
    digest = hmac.new(b"test-app-secret", body, hashlib.sha256).hexdigest()
    return {"X-Hub-Signature-256": f"sha256={digest}", "Content-Type": "application/json"}


def _payload(phone: str, message_id: str, text: str, interactive: dict | None = None) -> bytes:
    message: dict = {"from": phone, "id": message_id, "timestamp": "1710000000"}
    if interactive:
        message["type"] = "interactive"
        message["interactive"] = interactive
    else:
        message["type"] = "text"
        message["text"] = {"body": text}
    body = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "contacts": [{"wa_id": phone, "profile": {"name": "Rachy"}}],
                            "messages": [message],
                        }
                    }
                ]
            }
        ],
    }
    return json.dumps(body).encode()


def _mock_sends(monkeypatch):
    counter = {"n": 0}

    def send(self, **kwargs):
        counter["n"] += 1
        return SentMessage(whatsapp_message_id=f"wamid.faq.{counter['n']}")

    monkeypatch.setattr(
        "app.services.conversations.conversation_service.MetaWhatsAppService.send_text",
        send,
    )
    monkeypatch.setattr(
        "app.services.conversations.conversation_service.MetaWhatsAppService.send_interactive",
        send,
    )
    return counter


def test_webhook_answers_from_faq_without_gemini(client: TestClient, auth_header, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Gemini must not answer patient FAQs")

    monkeypatch.setattr("app.services.ai.gemini_ai_service.GeminiAIService.generate_reply", forbidden)
    _mock_sends(monkeypatch)
    raw = _payload("14155552671", "wamid.in.rhino", "What is rhinoplasty?")
    response = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert response.status_code == 200, response.text

    overview = client.get("/api/conversations/overview", headers=auth_header)
    assert overview.status_code == 200, overview.text
    body = overview.json()
    assert body["faq_conversations"] == 1
    assert body["resolved_automatically"] == 1
    assert body["needs_attention"] == 0
    assert body["human_conversations"] == 0

    listed = client.get("/api/conversations?kind=faq", headers=auth_header)
    conversation_id = listed.json()["items"][0]["id"]
    detail = client.get(f"/api/conversations/{conversation_id}", headers=auth_header)
    contents = [item["content"] for item in detail.json()["messages"]]
    senders = {item["sender"] for item in detail.json()["messages"]}
    assert any(text.startswith("Rhinoplasty is a surgical procedure") for text in contents)
    assert "ai" not in senders


def test_unmatched_question_lands_in_needs_attention(client: TestClient, auth_header, monkeypatch):
    _mock_sends(monkeypatch)
    raw = _payload("14155550002", "wamid.in.unknown", "I have another question about my case.")
    response = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert response.status_code == 200, response.text
    overview = client.get("/api/conversations/overview", headers=auth_header)
    body = overview.json()
    assert body["needs_attention"] == 1
    assert body["human_conversations"] == 1
    item = body["attention_items"][0]
    assert item["patient_name"] == "Rachy"
    assert item["reason_label"] == "Patient requested human assistance"
    assert "my case" in item["last_message"]


def test_whatsapp_hi_to_answer_to_handoff_journey(client: TestClient, auth_header, monkeypatch):
    sent: list[dict] = []

    def record(self, **kwargs):
        sent.append(kwargs)
        return SentMessage(whatsapp_message_id=f"wamid.journey.{len(sent)}")

    monkeypatch.setattr("app.services.conversations.conversation_service.MetaWhatsAppService.send_text", record)
    monkeypatch.setattr("app.services.conversations.conversation_service.MetaWhatsAppService.send_interactive", record)
    phone = "14155550009"

    def post(message_id: str, text: str, interactive: dict | None = None) -> None:
        raw = _payload(phone, message_id, text, interactive)
        response = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
        assert response.status_code == 200, response.text

    post("wamid.j1", "Hi")
    welcome = sent[-1]
    assert welcome["body"].startswith("Hi! Welcome to Dr. Jyotsna Jagtap ENT Hospital & Rhinoplasty Center. 👋")
    assert "How can we help you today?" in welcome["body"]
    assert welcome["kind"] == "list"
    welcome_rows = [row["title"] for section in welcome["sections"] for row in section["rows"]]
    assert welcome_rows == [
        "What is rhinoplasty?",
        "Who is a good candidate?",
        "What is recovery like?",
        "How consultation works",
        "ENT treatments",
        "Other question",
    ]

    post("wamid.j2", "", {"type": "list_reply", "list_reply": {"id": "faq:what_is_rhinoplasty", "title": "What is rhinoplasty?"}})
    answer, follow_up = sent[-2], sent[-1]
    assert answer["body"].startswith("Rhinoplasty is a surgical procedure")
    assert follow_up["body"] == "Would you like to know more?"
    follow_rows = [row["title"] for section in follow_up["sections"] for row in section["rows"]]
    assert "Ask another question" in follow_rows
    assert "Talk to the clinic" in follow_rows

    post("wamid.j3", "Tell me about nose surgery")
    assert sent[-2]["body"].startswith("Rhinoplasty is a surgical procedure")

    overview = client.get("/api/conversations/overview", headers=auth_header).json()
    assert overview["needs_attention"] == 0
    assert overview["resolved_automatically"] == 1

    post("wamid.j4", "", {"type": "button_reply", "button_reply": {"id": "action:talk", "title": "Talk to the clinic"}})
    assert "passed your request" in sent[-1]["body"]
    count_after_handoff = len(sent)

    post("wamid.j5", "Hello?")
    assert len(sent) == count_after_handoff

    overview = client.get("/api/conversations/overview", headers=auth_header).json()
    assert overview["needs_attention"] == 1
    assert overview["human_conversations"] == 1
    item = overview["attention_items"][0]
    assert item["reason_label"] == "Patient requested human assistance"
    assert item["status"] == "pending_human"
    assert item["patient_phone"] == "+14155550009"


def test_diagnosis_question_lands_in_needs_attention(client: TestClient, auth_header, monkeypatch):
    _mock_sends(monkeypatch)
    raw = _payload("14155550010", "wamid.in.dx", "Do I have a deviated septum?")
    response = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert response.status_code == 200, response.text
    body = client.get("/api/conversations/overview", headers=auth_header).json()
    assert body["needs_attention"] == 1
    assert body["human_conversations"] == 1
    assert body["attention_items"][0]["reason_label"] == "Personal medical question"


def test_turning_faq_off_keeps_needs_review(client: TestClient, auth_header):
    faqs = client.get("/api/faqs", headers=auth_header).json()
    assert len(faqs) == 14
    assert all(item["needs_review"] for item in faqs)
    target = faqs[0]
    toggled = client.patch(f"/api/faqs/{target['id']}", headers=auth_header, json={"active": False})
    assert toggled.status_code == 200, toggled.text
    assert toggled.json()["needs_review"] is True
    edited = client.patch(f"/api/faqs/{target['id']}", headers=auth_header, json={"answer": "Clinic-approved answer."})
    assert edited.json()["needs_review"] is False


def test_button_selection_uses_the_saved_answer(client: TestClient, auth_header, monkeypatch):
    _mock_sends(monkeypatch)
    raw = _payload(
        "14155550003",
        "wamid.in.button",
        "",
        {"type": "list_reply", "list_reply": {"id": "faq:what_is_rhinoplasty", "title": "What is rhinoplasty?"}},
    )
    response = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert response.status_code == 200, response.text
    listed = client.get("/api/conversations?kind=faq", headers=auth_header)
    conversation_id = listed.json()["items"][0]["id"]
    detail = client.get(f"/api/conversations/{conversation_id}", headers=auth_header)
    contents = "\n".join(item["content"] for item in detail.json()["messages"])
    assert "Rhinoplasty is a surgical procedure" in contents
