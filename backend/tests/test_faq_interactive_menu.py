"""WhatsApp interactive FAQ menu, typed matching, takeover, and delivery.

All WhatsApp Cloud API calls are mocked. No live messages are sent.
"""

from dataclasses import replace

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.conversation import Conversation
from app.models.enums import DeliveryStatus
from app.models.message import Message
from app.services.conversations.conversation_service import extract_incoming
from app.services.faq.flow import MORE_QUESTIONS, UNMATCHED_TEXT, plan_turn
from app.services.faq.matching import decide
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError, SentMessage
from tests.test_faq_flow import APPROVED, _approve_answered, _ids, _payload, _record_sends, _signed, _titles


READY = [faq for faq in APPROVED if faq.active]


def test_first_contact_sends_welcome_with_featured_faqs_and_more_questions():
    plan = plan_turn("Hi", None, APPROVED)
    assert plan.parts[0].body.startswith("Hi! Welcome")
    assert plan.parts[0].kind == "list"
    ids = _ids(plan.parts)
    assert "action:more" in ids
    assert any(row_id.startswith("faq:") for row_id in ids)
    assert MORE_QUESTIONS in _titles(plan.parts[0])
    featured = {faq.slug for faq in READY if faq.category == "top_questions"}
    listed = {row_id[4:] for row_id in ids if row_id.startswith("faq:")}
    assert listed
    assert listed <= featured


def test_more_questions_lists_categories_from_faq_management():
    plan = plan_turn("", "action:more", APPROVED)
    ids = _ids(plan.parts)
    assert "menu:rhinoplasty" in ids
    assert "menu:ent" in ids
    assert "menu:ear" in ids or "menu:categories:" in "".join(ids)
    assert "action:menu" in ids
    assert not any(row_id.startswith("faq:") for row_id in ids)


def test_category_questions_are_loaded_from_saved_category():
    by_slug = {faq.slug: faq for faq in READY}
    plan = plan_turn("", "menu:ent", APPROVED)
    ids = _ids(plan.parts)
    for row_id in ids:
        if row_id.startswith("faq:"):
            assert by_slug[row_id[4:]].category == "ent"
    assert "faq:sinusitis" in ids
    assert "faq:what_is_rhinoplasty" not in ids
    assert "action:more" in ids
    assert "action:menu" in ids


def test_tapping_a_question_sends_the_saved_answer():
    plan = plan_turn("", "faq:what_is_rhinoplasty", APPROVED)
    assert plan.answer_intended is True
    assert plan.parts[0].body.startswith("Rhinoplasty is surgery to change the shape")
    assert "action:menu" in _ids(plan.parts)


def test_back_and_main_menu_navigation():
    categories = plan_turn("", "action:more", APPROVED)
    assert "menu:rhinoplasty" in _ids(categories.parts)
    questions = plan_turn("", "menu:rhinoplasty", APPROVED)
    assert "action:more" in _ids(questions.parts)
    back_to_topics = plan_turn("", "action:more", APPROVED)
    assert "menu:rhinoplasty" in _ids(back_to_topics.parts)
    home = plan_turn("", "action:menu", APPROVED)
    assert "action:more" in _ids(home.parts)
    assert any(row_id.startswith("faq:") for row_id in _ids(home.parts))
    assert not home.parts[0].body.startswith("Hi! Welcome")


def test_interactive_webhook_payload_parsing():
    text, selection = extract_incoming(
        {
            "type": "interactive",
            "interactive": {"type": "list_reply", "list_reply": {"id": "faq:what_is_rhinoplasty", "title": "What is rhinoplasty?"}},
        }
    )
    assert text == "What is rhinoplasty?"
    assert selection == "faq:what_is_rhinoplasty"

    button_text, button_id = extract_incoming(
        {
            "type": "interactive",
            "interactive": {"type": "button_reply", "button_reply": {"id": "action:more", "title": "More questions"}},
        }
    )
    assert button_text == "More questions"
    assert button_id == "action:more"

    template_text, template_id = extract_incoming(
        {"type": "button", "button": {"payload": "action:menu", "text": "Main menu"}}
    )
    assert template_text == "Main menu"
    assert template_id == "action:menu"


def test_typed_questions_still_match_saved_faqs():
    match = decide("What is rhinoplasty?", None, APPROVED)
    assert match.kind == "faq"
    assert match.faq_slug == "what_is_rhinoplasty"
    plan = plan_turn("What is rhinoplasty?", None, APPROVED)
    assert plan.answer_intended is True


def test_unapproved_or_missing_answers_are_not_invented():
    plan = plan_turn("what is the consultation fee", None, APPROVED)
    assert plan.answer_intended is False
    assert "₹" not in plan.parts[0].body
    missing = plan_turn("Do you have rooftop parking?", None, APPROVED)
    assert missing.attention_reason == "faq_not_found"
    assert missing.parts[0].body == UNMATCHED_TEXT
    assert missing.set_status is None


def test_unmatched_question_does_not_stop_later_faq_answers(client: TestClient, auth_header, monkeypatch):
    _approve_answered(client, auth_header)
    sent = _record_sends(monkeypatch)
    phone = "14155552001"
    first = _payload(phone, "wamid.nav.1", "Do you have rooftop parking?")
    assert client.post("/api/webhooks/whatsapp", content=first, headers=_signed(first)).status_code == 200
    assert sent[0]["body"] == UNMATCHED_TEXT
    second = _payload(phone, "wamid.nav.2", "What is rhinoplasty?")
    assert client.post("/api/webhooks/whatsapp", content=second, headers=_signed(second)).status_code == 200
    assert any(message["body"].startswith("Rhinoplasty is surgery to change the shape") for message in sent)
    with SessionLocal() as db:
        conversation = db.query(Conversation).one()
        assert conversation.attention_required is True
        assert conversation.attention_reason == "faq_not_found"
        assert conversation.status != "pending_human"
        assert conversation.ai_enabled is True


def test_human_takeover_blocks_chatbot_until_release(client: TestClient, auth_header, monkeypatch):
    _approve_answered(client, auth_header)
    sent = _record_sends(monkeypatch)
    phone = "14155552002"
    raw = _payload(phone, "wamid.take.1", "Hi")
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    conversation_id = client.get("/api/conversations", headers=auth_header).json()["items"][0]["id"]
    assert client.post(f"/api/conversations/{conversation_id}/takeover", headers=auth_header).status_code == 200
    before = len(sent)
    follow = _payload(phone, "wamid.take.2", "What is rhinoplasty?")
    assert client.post("/api/webhooks/whatsapp", content=follow, headers=_signed(follow)).status_code == 200
    assert len(sent) == before
    released = client.post(f"/api/conversations/{conversation_id}/release", headers=auth_header)
    assert released.status_code == 200
    again = _payload(phone, "wamid.take.3", "What is rhinoplasty?")
    assert client.post("/api/webhooks/whatsapp", content=again, headers=_signed(again)).status_code == 200
    assert sent[-2]["body"].startswith("Rhinoplasty is surgery to change the shape")


def test_faq_changes_appear_on_the_menu_without_code_changes(client: TestClient, auth_header, monkeypatch):
    _approve_answered(client, auth_header)
    sent = _record_sends(monkeypatch)
    created = client.post(
        "/api/faqs",
        headers=auth_header,
        json={
            "category": "top_questions",
            "question": "What is ENT?",
            "short_label": "What is ENT?",
            "answer": "ENT is ear, nose and throat care.",
            "keywords": ["what is ent", "ent"],
            "approved": True,
            "active": True,
        },
    )
    assert created.status_code == 201, created.text
    raw = _payload("14155552003", "wamid.dyn.1", "Hi")
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert "faq:what_is_ent" in [
        row["id"] for message in sent for section in message.get("sections") or [] for row in section["rows"]
    ]
    typed = _payload("14155552003", "wamid.dyn.2", "What is ENT?")
    assert client.post("/api/webhooks/whatsapp", content=typed, headers=_signed(typed)).status_code == 200
    assert sent[-2]["body"] == "ENT is ear, nose and throat care."

    client.patch(f"/api/faqs/{created.json()['id']}", headers=auth_header, json={"active": False})
    before = len(sent)
    later = _payload("14155552004", "wamid.dyn.3", "Hi")
    assert client.post("/api/webhooks/whatsapp", content=later, headers=_signed(later)).status_code == 200
    assert "faq:what_is_ent" not in [
        row["id"]
        for message in sent[before:]
        for section in message.get("sections") or []
        for row in section["rows"]
    ]


def test_duplicate_webhook_does_not_repeat_the_interactive_reply(client: TestClient, monkeypatch):
    sent = _record_sends(monkeypatch)
    raw = _payload(
        "14155552005",
        "wamid.dup.menu.1",
        "",
        {"type": "list_reply", "list_reply": {"id": "action:more", "title": "More questions"}},
    )
    headers = _signed(raw)
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=headers).status_code == 200
    again = client.post("/api/webhooks/whatsapp", content=raw, headers=headers)
    assert again.status_code == 200
    assert again.json()["duplicate"] is True
    assert len(sent) == 1


def test_hi_falls_back_to_text_when_interactive_list_is_rejected(client: TestClient, monkeypatch):
    sent: list[dict] = []

    def fail_interactive(self, **kwargs):
        raise MetaAPIError("Invalid parameter", status_code=400, error_code=100, retryable=False)

    def record_text(self, **kwargs):
        sent.append(kwargs)
        return SentMessage(whatsapp_message_id=f"wamid.out.{len(sent)}")

    monkeypatch.setattr(
        "app.services.conversations.conversation_service.MetaWhatsAppService.send_interactive",
        fail_interactive,
    )
    monkeypatch.setattr(
        "app.services.conversations.conversation_service.MetaWhatsAppService.send_text",
        record_text,
    )
    raw = _payload("14155552016", "wamid.hi.fallback.1", "Hi")
    response = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert response.status_code == 200
    assert sent
    assert sent[0]["body"].startswith("Hi! Welcome")
    with SessionLocal() as db:
        outbound = db.query(Message).filter(Message.direction == "outbound").one()
        assert outbound.status == DeliveryStatus.sent.value
        assert outbound.whatsapp_message_id


def test_whatsapp_delivery_failure_is_recorded_and_not_invented(client: TestClient, monkeypatch):
    calls = {"n": 0}

    def fail(self, **kwargs):
        calls["n"] += 1
        raise MetaAPIError("interactive message rejected", retryable=False)

    monkeypatch.setattr("app.services.conversations.conversation_service.MetaWhatsAppService.send_text", fail)
    monkeypatch.setattr("app.services.conversations.conversation_service.MetaWhatsAppService.send_interactive", fail)
    raw = _payload("14155552006", "wamid.fail.menu.1", "Hi")
    response = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert response.status_code == 200
    assert calls["n"] == 2
    with SessionLocal() as db:
        outbound = db.query(Message).filter(Message.direction == "outbound").one()
        assert outbound.status == DeliveryStatus.failed.value


def test_test_recipient_allowlist_skips_faq_replies(client: TestClient, monkeypatch):
    monkeypatch.setattr(get_settings(), "whatsapp_test_recipients", "+14155552999")
    sent = _record_sends(monkeypatch)
    raw = _payload("14155552007", "wamid.allow.1", "Hi")
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert sent == []
    with SessionLocal() as db:
        outbound = db.query(Message).filter(Message.direction == "outbound").one()
        assert outbound.status == DeliveryStatus.skipped.value
        assert outbound.error_code == "test_recipient"


def test_needs_attention_stays_open_after_a_later_faq_answer(client: TestClient, auth_header, monkeypatch):
    _approve_answered(client, auth_header)
    sent = _record_sends(monkeypatch)
    phone = "14155552008"
    raw = _payload(phone, "wamid.att.1", "what is the wifi password")
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    follow = _payload(phone, "wamid.att.2", "What is rhinoplasty?")
    assert client.post("/api/webhooks/whatsapp", content=follow, headers=_signed(follow)).status_code == 200
    assert any("Rhinoplasty is surgery" in message["body"] for message in sent)
    overview = client.get("/api/conversations/overview", headers=auth_header).json()
    assert overview["needs_attention"] == 1
    assert overview["attention_items"][0]["reason"] == "faq_not_found"


def test_new_category_appears_when_the_clinic_adds_one():
    extra = replace(
        next(faq for faq in APPROVED if faq.slug == "what_is_rhinoplasty"),
        slug="custom_sleep",
        category="sleep",
        question="Do you treat sleep apnoea?",
        short_label="Sleep apnoea",
        keywords=("sleep apnoea",),
        display_order=1,
    )
    faqs = [*APPROVED, extra]
    found = False
    selection = "action:more"
    while selection:
        page = plan_turn("", selection, faqs)
        ids = _ids(page.parts)
        if "menu:sleep" in ids:
            found = True
            break
        selection = next((row_id for row_id in ids if row_id.startswith("menu:categories:")), "")
    assert found is True
    questions = plan_turn("", "menu:sleep", faqs)
    assert "faq:custom_sleep" in _ids(questions.parts)
