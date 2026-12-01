import hashlib
import hmac
import json
from dataclasses import replace

from fastapi.testclient import TestClient

from app.models.faq_reply_log import FaqReplyLog
from app.services.faq.content import CLINIC_APPROVAL_REQUIRED, STARTER_FAQS
from app.services.faq.flow import (
    AWAITING_TEXT,
    BOOKING_RECEIVED_TEXT,
    EMERGENCY_TEXT,
    HANDOFF_TEXT,
    MAX_LIST_ROWS,
    REPEAT_TEXT,
    UNMATCHED_TEXT,
    plan_turn,
)
from app.services.faq.matching import decide, is_patient_ready, is_placeholder_answer
from app.services.whatsapp.meta_whatsapp_service import SentMessage


APPROVED = [replace(faq, needs_review=False) for faq in STARTER_FAQS]
READY = [faq for faq in APPROVED if is_patient_ready(faq)]
UNANSWERED_SLUGS = set(CLINIC_APPROVAL_REQUIRED)


def _titles(part) -> list[str]:
    return [row.title for section in part.sections for row in section.rows]


def _ids(parts) -> list[str]:
    return [row.id for part in parts for section in part.sections for row in section.rows]


def test_exact_question_matches_saved_faq():
    match = decide("What is rhinoplasty?", None, APPROVED)
    assert match.kind == "faq"
    assert match.faq_slug == "what_is_rhinoplasty"


def test_keyword_maps_nose_surgery_to_rhinoplasty():
    match = decide("tell me about nose surgery", None, APPROVED)
    assert match.kind == "faq"
    assert match.faq_slug == "what_is_rhinoplasty"


def test_button_id_wins_over_typed_text():
    match = decide("hello there", "faq:recovery", APPROVED)
    assert match.faq_slug == "recovery"


def test_typed_faq_id_matches():
    match = decide("what_is_rhinoplasty", None, APPROVED)
    assert match.faq_slug == "what_is_rhinoplasty"


def test_starter_clinic_faqs_ship_without_answers():
    starters = {faq.slug: faq for faq in STARTER_FAQS}
    for slug in UNANSWERED_SLUGS:
        assert is_placeholder_answer(starters[slug].answer)
    assert not any(is_patient_ready(faq) for faq in STARTER_FAQS)
    assert len(STARTER_FAQS) == 74


def test_needs_review_faq_is_never_matched_or_listed():
    unreviewed = list(STARTER_FAQS)
    assert decide("What is rhinoplasty?", None, unreviewed).kind == "no_match"
    assert decide("", "faq:what_is_rhinoplasty", unreviewed).kind == "no_match"
    plan = plan_turn("Hi", None, unreviewed)
    assert not any(row_id.startswith("faq:") for row_id in _ids(plan.parts))


def test_unanswered_placeholder_and_inactive_faqs_are_not_exposed():
    base = {faq.slug: faq for faq in APPROVED}
    faqs = [
        *READY,
        base["clinic_location"],
        replace(base["clinic_timings"], answer="Clinic timings still need to be added to this answer."),
        replace(base["consultation_cost"], answer="Call us on ________."),
        replace(base["what_is_rhinoplasty"], slug="inactive_one", active=False),
    ]
    plan = plan_turn("Hi", None, faqs)
    ids = _ids(plan.parts)
    for slug in (*UNANSWERED_SLUGS, "inactive_one"):
        assert f"faq:{slug}" not in ids

    typed = plan_turn("what is the consultation fee", None, faqs)
    assert "________" not in typed.parts[0].body
    assert not any("still need" in part.body for part in typed.parts)

    tapped = plan_turn("", "faq:consultation_cost", faqs)
    assert tapped.parts[0].body.startswith("Hi! Welcome")


def test_unknown_question_is_handed_to_staff_without_a_menu():
    plan = plan_turn("I want to know something", None, APPROVED)
    assert plan.attention is True
    assert plan.set_status is None
    assert plan.attention_reason == "faq_not_found"
    assert plan.answer_intended is False
    assert plan.auto_resolved is False
    first = plan.parts[0]
    assert first.body == UNMATCHED_TEXT
    assert "won't guess" in first.body
    assert "clinic team" in first.body
    assert first.kind == "text"
    assert "menu:rhinoplasty" not in first.body
    assert "action:more" in _ids(plan.parts)
    assert "action:talk" in _ids(plan.parts)


def test_welcome_lists_featured_faqs_and_more_questions():
    plan = plan_turn("Hi", None, APPROVED)
    assert len(plan.parts) == 1
    body = plan.parts[0].body
    assert body.startswith("Hi! Welcome to Dr. Jyotsna Jagtap ENT Hospital & Rhinoplasty Center. 👋")
    assert "How can we help you today?" in body
    assert "Please select an option below:" in body
    ids = _ids(plan.parts)
    assert any(row_id.startswith("faq:") for row_id in ids)
    assert "action:more" in ids
    assert "action:book" in ids
    assert ids[-1] == "action:talk"
    titles = _titles(plan.parts[0])
    assert "More questions" in titles
    assert "Talk to our Team" in titles
    assert plan.parts[0].kind == "list"
    assert plan.parts[0].list_button == "Select option"
    assert sum(len(section.rows) for section in plan.parts[0].sections) <= MAX_LIST_ROWS
    featured = {faq.slug for faq in READY if faq.category == "top_questions"}
    listed = {row_id[4:] for row_id in ids if row_id.startswith("faq:")}
    assert listed <= featured


def test_category_selection_lists_only_that_category_and_can_page():
    plan = plan_turn("", "menu:rhinoplasty", APPROVED)
    ids = _ids(plan.parts)
    assert ids[0] == "faq:what_is_rhinoplasty"
    assert "faq:sinusitis" not in ids
    assert "action:more" in ids
    assert "action:menu" in ids
    assert sum(len(section.rows) for section in plan.parts[0].sections) <= MAX_LIST_ROWS

    more_id = next(row_id for row_id in ids if row_id.startswith("menu:rhinoplasty:"))
    more = plan_turn("", more_id, APPROVED)
    more_ids = _ids(more.parts)
    assert "faq:what_is_rhinoplasty" not in more_ids
    assert "action:menu" in more_ids

    back = plan_turn("", "action:menu", APPROVED)
    assert "action:more" in _ids(back.parts)
    assert not back.parts[0].body.startswith("Hi! Welcome")

    topics = plan_turn("", "action:more", APPROVED)
    topic_ids = _ids(topics.parts)
    assert "menu:rhinoplasty" in topic_ids
    assert "menu:ent" in topic_ids
    assert "action:menu" in topic_ids

    every: set[str] = set()
    category_keys: list[str] = []
    selection = "action:more"
    while selection:
        page = plan_turn("", selection, APPROVED)
        page_ids = _ids(page.parts)
        for row_id in page_ids:
            if row_id.startswith("menu:") and not row_id.startswith("menu:categories"):
                key = row_id.split(":")[1]
                if key not in category_keys:
                    category_keys.append(key)
        selection = next((item for item in page_ids if item.startswith("menu:categories:")), "")
    for key in category_keys:
        selection = f"menu:{key}"
        while selection:
            page = plan_turn("", selection, APPROVED)
            page_ids = _ids(page.parts)
            every.update(item[4:] for item in page_ids if item.startswith("faq:"))
            selection = next((item for item in page_ids if item.startswith(f"menu:{key}:")), "")
    assert every == {faq.slug for faq in READY}


def test_small_faq_set_opens_featured_questions_from_saved_faqs():
    plan = plan_turn("Hi", None, READY[:4])
    assert len(plan.parts) == 1
    ids = _ids(plan.parts)
    listed = [row_id[4:] for row_id in ids if row_id.startswith("faq:")]
    assert listed
    assert set(listed) <= {faq.slug for faq in READY[:4]}
    assert "action:more" in ids
    assert "action:book" in ids
    assert ids[-1] == "action:talk"
    assert sum(len(section.rows) for section in plan.parts[0].sections) <= MAX_LIST_ROWS


def test_extra_questions_stay_inside_a_category_page():
    many = [
        replace(
            READY[0],
            slug=f"extra_{index}",
            category="rhinoplasty",
            question=f"Extra question {index}?",
            short_label="",
            display_order=index,
        )
        for index in range(25)
    ]
    plan = plan_turn("Hi", None, many)
    assert len(plan.parts) == 1
    assert plan.parts[0].body.startswith("Hi! Welcome")
    assert "action:more" in _ids(plan.parts)

    page = plan_turn("", "menu:rhinoplasty", many)
    ids = _ids(page.parts)
    assert any(row_id.startswith("faq:extra_") for row_id in ids)
    assert "See more questions" in _titles(page.parts[0])
    assert sum(len(section.rows) for section in page.parts[0].sections) <= MAX_LIST_ROWS


def test_no_approved_faqs_still_offers_the_clinic():
    plan = plan_turn("Hi", None, list(STARTER_FAQS))
    assert len(plan.parts) == 1
    assert _titles(plan.parts[0]) == ["Ask another question", "Book Consultation", "Talk to the clinic"]


def test_ask_another_question_from_welcome_prompts_for_typing():
    plan = plan_turn("Ask another question", "action:ask", APPROVED)
    assert plan.parts[0].body.startswith("Sure. Please type your question")
    assert plan.attention is None


def test_personal_medical_question_is_not_answered_as_fact():
    plan = plan_turn("Do I have a deviated septum?", None, APPROVED)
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
        plan = plan_turn(text, None, APPROVED)
        assert plan.set_status == "pending_human", text
        assert plan.attention_reason == "medical_question", text
        assert plan.auto_resolved is False, text


def test_unknown_question_shows_welcome_list_and_clinic_option():
    plan = plan_turn("what is the wifi password", None, APPROVED)
    assert plan.attention is True
    assert plan.set_status is None
    assert plan.attention_reason == "faq_not_found"
    assert plan.answer_intended is False
    assert plan.parts[0].body == UNMATCHED_TEXT
    assert plan.parts[0].kind == "text"
    assert "action:more" in _ids(plan.parts)


def test_faq_answer_is_stored_text_and_offers_approved_follow_ups():
    plan = plan_turn("What is rhinoplasty?", None, APPROVED)
    assert plan.parts[0].body == next(f.answer for f in APPROVED if f.slug == "what_is_rhinoplasty")
    assert plan.auto_resolved is True
    follow = plan.parts[1]
    assert follow.body == "Would you like to know more?"
    titles = _titles(follow)
    assert "Am I eligible?" in titles
    assert "Natural results" in titles
    assert "Breathing too" in titles
    assert titles[-3:] == ["Main menu", "Ask another question", "Talk to the clinic"]


def test_unanswered_related_questions_are_dropped_from_follow_up():
    plan = plan_turn("What happens during the first consultation?", None, APPROVED)
    follow_ids = [row.id for section in plan.parts[1].sections for row in section.rows]
    assert "faq:book_appointment" not in follow_ids
    assert "faq:what_is_rhinoplasty" in follow_ids
    assert follow_ids[-3:] == ["action:menu", "action:ask", "action:talk"]


def test_main_menu_after_answer_returns_to_categories():
    plan = plan_turn("Main menu", "action:menu", APPROVED)
    assert not plan.parts[0].body.startswith("Hi! Welcome")
    assert "action:more" in _ids(plan.parts)
    assert any(row_id.startswith("faq:") for row_id in _ids(plan.parts))


def test_talk_to_clinic_is_a_handoff():
    plan = plan_turn("please talk to the clinic about my case", None, APPROVED)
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


def _record_sends(monkeypatch) -> list[dict]:
    sent: list[dict] = []

    def record(self, **kwargs):
        sent.append(kwargs)
        return SentMessage(whatsapp_message_id=f"wamid.out.{len(sent)}")

    monkeypatch.setattr("app.services.conversations.conversation_service.MetaWhatsAppService.send_text", record)
    monkeypatch.setattr("app.services.conversations.conversation_service.MetaWhatsAppService.send_interactive", record)
    return sent


def _approve_answered(client: TestClient, auth_header) -> list[dict]:
    approved = []
    for item in client.get("/api/faqs", headers=auth_header).json():
        if item["answer_status"] == "needs_answer":
            continue
        if item.get("verification_required") and not item.get("verification_resolved"):
            continue
        response = client.patch(f"/api/faqs/{item['id']}", headers=auth_header, json={"approved": True})
        assert response.status_code == 200, response.text
        approved.append(response.json())
    return approved


def _sent_ids(messages: list[dict]) -> list[str]:
    return [row["id"] for message in messages for section in message.get("sections") or [] for row in section["rows"]]


def test_seeded_faqs_are_hidden_until_approved(client: TestClient, auth_header, monkeypatch):
    faqs = client.get("/api/faqs", headers=auth_header).json()
    assert len(faqs) == len(STARTER_FAQS)
    assert not any(item["shown_to_patients"] for item in faqs)
    statuses = {item["slug"]: item["answer_status"] for item in faqs}
    for slug in UNANSWERED_SLUGS:
        assert statuses[slug] == "needs_answer"
    assert statuses["what_is_rhinoplasty"] == "needs_review"

    sent = _record_sends(monkeypatch)
    raw = _payload("14155550020", "wamid.in.hidden", "Hi")
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert not any(row_id.startswith("faq:") for row_id in _sent_ids(sent))


def test_unanswered_faq_cannot_be_approved_or_reach_whatsapp(client: TestClient, auth_header, monkeypatch):
    _approve_answered(client, auth_header)
    location = next(item for item in client.get("/api/faqs", headers=auth_header).json() if item["slug"] == "consultation_cost")
    refused = client.patch(f"/api/faqs/{location['id']}", headers=auth_header, json={"approved": True})
    assert refused.status_code == 400

    sent = _record_sends(monkeypatch)
    for message_id, text, interactive in (
        ("wamid.u1", "Hi", None),
        ("wamid.u2", "Where is the clinic?", None),
        ("wamid.u3", "", {"type": "list_reply", "list_reply": {"id": "faq:clinic_location", "title": "Where is the clinic?"}}),
    ):
        raw = _payload("14155550021", message_id, text, interactive)
        assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert "faq:consultation_cost" not in _sent_ids(sent)
    assert "faq:clinic_timings" not in _sent_ids(sent)
    assert "action:more" in _sent_ids(sent)
    raw = _payload(
        "14155550021",
        "wamid.u4",
        "",
        {"type": "list_reply", "list_reply": {"id": "menu:rhinoplasty", "title": "Rhinoplasty"}},
    )
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert "faq:what_is_rhinoplasty" in _sent_ids(sent)
    assert not any("still need" in message["body"] for message in sent)


def test_admin_answer_and_approve_exposes_faq(client: TestClient, auth_header, monkeypatch):
    location = next(item for item in client.get("/api/faqs", headers=auth_header).json() if item["slug"] == "surgery_pain")
    answer = "Anaesthesia is used during surgery, and discomfort afterwards varies."
    saved = client.patch(f"/api/faqs/{location['id']}", headers=auth_header, json={"answer": answer})
    assert saved.json()["answer_status"] == "needs_review"
    assert saved.json()["shown_to_patients"] is False
    approved = client.patch(f"/api/faqs/{location['id']}", headers=auth_header, json={"approved": True})
    assert approved.json()["answer_status"] == "approved"
    assert approved.json()["shown_to_patients"] is True

    sent = _record_sends(monkeypatch)
    raw = _payload(
        "14155550022",
        "wamid.in.location",
        "",
        {"type": "list_reply", "list_reply": {"id": "faq:surgery_pain", "title": "Surgery pain"}},
    )
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert sent[0]["body"] == answer
    assert sent[1]["body"] == "Would you like to know more?"


def test_create_faq_without_answer_needs_answer(client: TestClient, auth_header):
    created = client.post(
        "/api/faqs",
        headers=auth_header,
        json={"category": "clinic", "question": "Is parking available?", "answer": ""},
    )
    assert created.status_code == 201, created.text
    assert created.json()["answer_status"] == "needs_answer"
    assert created.json()["shown_to_patients"] is False


def test_turning_faq_off_hides_it_and_keeps_approval(client: TestClient, auth_header):
    approved = _approve_answered(client, auth_header)
    target = approved[0]
    toggled = client.patch(f"/api/faqs/{target['id']}", headers=auth_header, json={"active": False})
    assert toggled.status_code == 200, toggled.text
    assert toggled.json()["answer_status"] == "approved"
    assert toggled.json()["shown_to_patients"] is False


def test_welcome_preview_lists_only_ready_faqs(client: TestClient, auth_header):
    _approve_answered(client, auth_header)
    preview = client.get("/api/faqs/welcome-preview", headers=auth_header)
    assert preview.status_code == 200, preview.text
    messages = preview.json()["messages"]
    assert messages[0]["body"].startswith("Hi! Welcome")
    options = [option for message in messages for option in message["options"]]
    assert "Consultation fee" not in options
    assert "More questions" in options
    assert any(option.startswith("faq:") is False for option in options)
    assert any("Nose shape" in option or "What is rhinoplasty?" in option for option in options)


def test_webhook_answers_from_faq_without_gemini(client: TestClient, auth_header, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Gemini must not answer patient FAQs")

    monkeypatch.setattr("app.services.ai.gemini_ai_service.GeminiAIService.generate_reply", forbidden)
    _approve_answered(client, auth_header)
    _record_sends(monkeypatch)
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
    assert any(text.startswith("Rhinoplasty is surgery to change the shape") for text in contents)
    assert "ai" not in senders


def test_unknown_general_question_does_not_flood_needs_attention(client: TestClient, auth_header, monkeypatch):
    """An unmatched question is one staff item, not a repeated FAQ menu."""
    _approve_answered(client, auth_header)
    sent = _record_sends(monkeypatch)
    raw = _payload("14155550030", "wamid.in.general", "I want to know something")
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert sent[0]["body"] == UNMATCHED_TEXT
    assert "action:talk" in _sent_ids(sent)
    assert "action:more" in _sent_ids(sent)
    body = client.get("/api/conversations/overview", headers=auth_header).json()
    assert body["needs_attention"] == 1
    assert body["faq_conversations"] == 0
    assert body["attention_items"][0]["reason"] == "faq_not_found"
    assert body["attention_items"][0]["reason_label"] == "Unanswered question"
    assert "I want to know something" in body["attention_items"][0]["last_message"]


def test_unmatched_question_lands_in_needs_attention(client: TestClient, auth_header, monkeypatch):
    _record_sends(monkeypatch)
    raw = _payload("14155550002", "wamid.in.unknown", "I have another question about my case.")
    response = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert response.status_code == 200, response.text
    overview = client.get("/api/conversations/overview", headers=auth_header)
    body = overview.json()
    assert body["needs_attention"] == 1
    assert body["human_conversations"] == 1
    assert body["faq_conversations"] == 0
    item = body["attention_items"][0]
    assert item["patient_name"] == "Rachy"
    assert item["reason_label"] == "Patient requested human assistance"
    assert "my case" in item["last_message"]
    human = client.get("/api/conversations?kind=human", headers=auth_header).json()["items"]
    assert "my case" in human[0]["last_patient_message"]


def test_whatsapp_hi_to_answer_to_handoff_journey(client: TestClient, auth_header, monkeypatch):
    approved = _approve_answered(client, auth_header)
    sent = _record_sends(monkeypatch)
    phone = "14155550009"

    def post(message_id: str, text: str, interactive: dict | None = None) -> None:
        raw = _payload(phone, message_id, text, interactive)
        response = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
        assert response.status_code == 200, response.text

    post("wamid.j1", "Hi")
    welcome = sent[0]
    assert welcome["body"].startswith("Hi! Welcome to Dr. Jyotsna Jagtap ENT Hospital & Rhinoplasty Center. 👋")
    assert "How can we help you today?" in welcome["body"]
    assert welcome["kind"] == "list"
    assert welcome["list_button"] == "Select option"
    assert "Please select an option below:" in welcome["body"]
    welcome_ids = _sent_ids(sent)
    assert any(row_id.startswith("faq:") for row_id in welcome_ids)
    assert "action:more" in welcome_ids
    assert len(approved) == len([item for item in approved if item["answer_status"] != "needs_answer"])
    assert "action:other" not in welcome_ids
    welcome_count = len(sent)

    post("wamid.j2", "", {"type": "list_reply", "list_reply": {"id": "faq:what_is_rhinoplasty", "title": "What is rhinoplasty?"}})
    answer, follow_up = sent[welcome_count], sent[welcome_count + 1]
    assert answer["body"].startswith("Rhinoplasty is surgery to change the shape")
    assert follow_up["body"] == "Would you like to know more?"
    follow_rows = [row["title"] for section in follow_up["sections"] for row in section["rows"]]
    assert "Ask another question" in follow_rows
    assert "Talk to the clinic" in follow_rows

    post("wamid.j3", "Tell me about nose surgery")
    assert sent[-2]["body"] == REPEAT_TEXT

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
    _record_sends(monkeypatch)
    raw = _payload("14155550010", "wamid.in.dx", "Do I have a deviated septum?")
    response = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert response.status_code == 200, response.text
    body = client.get("/api/conversations/overview", headers=auth_header).json()
    assert body["needs_attention"] == 1
    assert body["human_conversations"] == 1
    assert body["attention_items"][0]["reason_label"] == "Personal medical question"


def test_button_selection_uses_the_saved_answer(client: TestClient, auth_header, monkeypatch):
    _approve_answered(client, auth_header)
    custom = "Clinic-approved rhinoplasty answer, edited by the team."
    rhino = next(item for item in client.get("/api/faqs", headers=auth_header).json() if item["slug"] == "what_is_rhinoplasty")
    client.patch(f"/api/faqs/{rhino['id']}", headers=auth_header, json={"answer": custom, "approved": True})
    sent = _record_sends(monkeypatch)
    raw = _payload(
        "14155550003",
        "wamid.in.button",
        "",
        {"type": "list_reply", "list_reply": {"id": "faq:what_is_rhinoplasty", "title": "What is rhinoplasty?"}},
    )
    response = client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw))
    assert response.status_code == 200, response.text
    assert sent[0]["body"] == custom
    listed = client.get("/api/conversations?kind=faq", headers=auth_header)
    conversation_id = listed.json()["items"][0]["id"]
    detail = client.get(f"/api/conversations/{conversation_id}", headers=auth_header)
    contents = "\n".join(item["content"] for item in detail.json()["messages"])
    assert custom in contents


def test_wording_variations_match_the_same_approved_faq():
    cases = {
        "how long does it take to heal after a nose job": "recovery",
        "can a nose operation also improve breathing": "breathing_and_shape",
        "what is the difference between open and closed rhinoplasty": "open_closed",
        "what happens in a revision nose surgery": "revision_surgery",
        "what precautions are needed after nose surgery": "post_surgery_care",
        "what does aftercare involve": "post_surgery_care",
    }
    for text, slug in cases.items():
        match = decide(text, None, APPROVED)
        assert match.kind == "faq", text
        assert match.faq_slug == slug, text


def test_cost_question_does_not_invent_a_fee():
    plan = plan_turn("how much does a nose job cost", None, APPROVED)
    body = plan.parts[0].body
    assert plan.answer_intended is False
    assert plan.matched_slug == "procedure_cost"
    assert body == AWAITING_TEXT["cost"]
    assert "no single fixed price" not in body
    assert "₹" not in body
    consultation = plan_turn("what is the consultation fee", None, APPROVED)
    assert consultation.matched_slug == "consultation_cost"
    assert consultation.answer_intended is False
    assert consultation.parts[0].body == AWAITING_TEXT["cost"]
    assert not any(character.isdigit() for character in consultation.parts[0].body)


def test_tied_phrases_ask_which_question_instead_of_guessing():
    first = replace(READY[0], slug="alpha_care", question="What is alpha care?", keywords=("alpha beta",), answer="Alpha answer.")
    second = replace(READY[0], slug="beta_care", question="What is beta care?", keywords=("alpha beta",), answer="Beta answer.")
    plan = plan_turn("alpha beta", None, [first, second])
    assert plan.match_kind == "clarify"
    assert plan.answer_intended is False
    assert "Alpha answer." not in plan.parts[0].body
    assert "Beta answer." not in plan.parts[0].body
    assert "faq:alpha_care" in _ids(plan.parts)
    assert "faq:beta_care" in _ids(plan.parts)


def test_inactive_faq_answer_is_not_sent():
    recovery = next(faq for faq in APPROVED if faq.slug == "recovery")
    faqs = [faq for faq in APPROVED if faq.slug != "recovery"]
    faqs.append(replace(recovery, active=False))
    plan = plan_turn("how long does it take to heal after a nose job", None, faqs)
    assert plan.matched_slug == "recovery"
    assert plan.match_reason == "inactive"
    assert plan.answer_intended is False
    assert all("1–2 weeks" not in part.body for part in plan.parts)


def test_unsafe_requests_are_routed_without_a_diagnosis():
    personal = plan_turn("Which antibiotic should I take for my sinus?", None, APPROVED)
    assert personal.attention_reason == "medical_question"
    assert personal.answer_intended is False
    assert "you have" not in personal.parts[0].body.lower()
    assert "antibiotic" not in personal.parts[0].body.lower()

    urgent = plan_turn("I can't breathe and there is heavy bleeding", None, APPROVED)
    assert urgent.match_kind == "emergency"
    assert urgent.parts[0].body == EMERGENCY_TEXT
    assert urgent.answer_intended is False
    assert "you have" not in urgent.parts[0].body.lower()


def test_faq_reply_log_has_no_message_column():
    columns = {column.name for column in FaqReplyLog.__table__.columns}
    assert {"match_kind", "faq_slug", "answer_sent"} <= columns
    assert "content" not in columns
    assert "question" not in columns
    assert "body" not in columns


def test_admin_can_test_a_question_without_messaging_anyone(client: TestClient, auth_header, monkeypatch):
    sent = _record_sends(monkeypatch)
    _approve_answered(client, auth_header)
    response = client.post("/api/faqs/test", headers=auth_header, json={"text": "how long does it take to heal after a nose job"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["faq_slug"] == "recovery"
    assert body["would_send"] is True
    assert "1–2 weeks" in body["messages"][0]["body"]
    assert sent == []

    cost = client.post("/api/faqs/test", headers=auth_header, json={"text": "do you accept UPI, cards or instalments"})
    assert cost.status_code == 200, cost.text
    assert cost.json()["would_send"] is False
    assert cost.json()["faq_slug"] == "payment_options"
    assert "₹" not in cost.json()["messages"][0]["body"]
    assert sent == []


def test_webhook_logs_match_without_copying_the_patient_message(client: TestClient, auth_header, monkeypatch):
    _approve_answered(client, auth_header)
    _record_sends(monkeypatch)
    question = "how long does it take to heal after a nose job"
    raw = _payload("14155550041", "wamid.in.heal", question)
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    listed = client.get("/api/conversations?kind=faq", headers=auth_header)
    conversation_id = listed.json()["items"][0]["id"]
    detail = client.get(f"/api/conversations/{conversation_id}", headers=auth_header).json()
    match = detail["faq_matches"][0]
    assert match["faq_slug"] == "recovery"
    assert match["answer_sent"] is True
    logged = " ".join(str(value) for value in match.values())
    assert question not in logged


def test_cost_webhook_does_not_send_a_fee(client: TestClient, auth_header, monkeypatch):
    _approve_answered(client, auth_header)
    sent = _record_sends(monkeypatch)
    raw = _payload("14155550042", "wamid.in.cost", "do you accept UPI, cards or instalments")
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert sent[0]["body"] == AWAITING_TEXT["cost"]
    assert not any(character.isdigit() for character in sent[0]["body"])
    detail = client.get("/api/conversations", headers=auth_header).json()["items"][0]
    conversation = client.get(f"/api/conversations/{detail['id']}", headers=auth_header).json()
    match = conversation["faq_matches"][0]
    assert match["faq_slug"] == "payment_options"
    assert match["answer_sent"] is False
    assert "how much does rhinoplasty cost" not in " ".join(str(value) for value in match.values())


def test_deactivated_faq_is_not_sent_on_whatsapp(client: TestClient, auth_header, monkeypatch):
    approved = _approve_answered(client, auth_header)
    recovery = next(item for item in approved if item["slug"] == "recovery")
    toggled = client.patch(f"/api/faqs/{recovery['id']}", headers=auth_header, json={"active": False})
    assert toggled.status_code == 200, toggled.text
    sent = _record_sends(monkeypatch)
    raw = _payload("14155550043", "wamid.in.off", "how long does it take to heal after a nose job")
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert all("1–2 weeks" not in message["body"] for message in sent)
    conversation = client.get("/api/conversations", headers=auth_header).json()["items"][0]
    detail = client.get(f"/api/conversations/{conversation['id']}", headers=auth_header).json()
    assert detail["faq_matches"][0]["answer_sent"] is False
    assert detail["faq_matches"][0]["faq_slug"] == "recovery"


def test_stop_still_opts_out_and_bad_signatures_are_rejected(client: TestClient, auth_header, monkeypatch):
    _approve_answered(client, auth_header)
    sent = _record_sends(monkeypatch)
    raw = _payload("14155550044", "wamid.in.stop", "STOP")
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert "opted out" in sent[0]["body"].lower()
    assert all(not str(message["body"]).startswith("Rhinoplasty is surgery to change the shape") for message in sent)
    patients = client.get("/api/patients", headers=auth_header).json()
    assert patients["items"][0]["whatsapp_opt_in"] is False

    rejected = client.post("/api/webhooks/whatsapp", content=b"{}", headers={"X-Hub-Signature-256": "sha256=deadbeef"})
    assert rejected.status_code == 403


def test_book_option_collects_concern_and_time_and_does_not_confirm():
    welcome = plan_turn("Hi", None, APPROVED)
    assert "action:book" in _ids(welcome.parts)
    assert any(row_id.startswith("faq:") for row_id in _ids(welcome.parts))

    started = plan_turn("", "action:book", APPROVED)
    assert started.set_status is None
    assert started.attention is None
    assert started.booking_step_set == "concern"
    assert "sudden hearing loss" in started.parts[0].body
    assert _ids(started.parts)[-2:] == ["action:menu", "action:talk"]

    concern = plan_turn("Ear pain for three days", None, APPROVED, booking_step="concern")
    assert concern.booking_step_set == "timing"
    assert concern.booking_concern == "Ear pain for three days"
    assert concern.request_concern is None
    assert "does not confirm" in concern.parts[0].body

    finished = plan_turn(
        "Tuesday morning",
        None,
        APPROVED,
        booking_step="timing",
        booking_concern=concern.booking_concern,
    )
    assert finished.attention_reason == "appointment_request"
    assert finished.set_status == "pending_human"
    assert finished.request_concern == "Ear pain for three days"
    assert finished.request_timing == "Tuesday morning"
    assert finished.parts[0].body == BOOKING_RECEIVED_TEXT
    assert "not a confirmed appointment" in finished.parts[0].body

    typed = plan_turn("Please book me tomorrow at 3 pm", None, APPROVED)
    assert typed.attention_reason == "appointment_request"
    assert typed.parts[0].body == HANDOFF_TEXT
    assert typed.request_concern is None


def test_booking_still_allows_the_menu_the_clinic_and_an_emergency():
    menu = plan_turn("menu", None, APPROVED, booking_step="concern")
    assert menu.booking_step_set == "clear"
    assert "action:book" in _ids(menu.parts)

    talk = plan_turn("", "action:talk", APPROVED, booking_step="timing", booking_concern="Ear pain")
    assert talk.attention_reason == "human_requested"
    assert talk.booking_step_set == "clear"
    assert talk.request_concern is None
    assert talk.parts[0].body == HANDOFF_TEXT

    emergency = plan_turn("I can't breathe", None, APPROVED, booking_step="concern")
    assert emergency.attention_reason == "emergency"
    assert emergency.booking_step_set == "clear"
    assert emergency.request_concern is None


def test_new_treatment_questions_open_from_their_category_and_return_home():
    topic_ids: list[str] = []
    selection = "menu:topics"
    while selection:
        topics = plan_turn("", selection, APPROVED)
        topic_ids.extend(_ids(topics.parts))
        selection = next((row_id for row_id in _ids(topics.parts) if row_id.startswith("menu:categories:")), "")
    assert "menu:ear" in topic_ids
    assert "menu:sinus" in topic_ids
    assert "menu:allergy" in topic_ids
    assert "action:menu" in topic_ids
    assert "action:talk" in topic_ids
    assert sum(len(section.rows) for section in topics.parts[0].sections) <= MAX_LIST_ROWS

    ear = plan_turn("", "menu:ear", APPROVED)
    ear_ids = _ids(ear.parts)
    assert ear_ids[0] == "faq:ear_pain_cause"
    assert "faq:sinus_symptoms" not in ear_ids
    assert "faq:morning_sneezing" not in ear_ids
    assert ear_ids[-2:] == ["action:menu", "action:ask"]
    assert sum(len(section.rows) for section in ear.parts[0].sections) <= MAX_LIST_ROWS

    hearing = plan_turn("", "faq:sudden_hearing_loss", APPROVED)
    assert hearing.answer_intended is True
    assert "same day" in hearing.parts[0].body.lower()
    breath = plan_turn("", "faq:allergy_breathing_sleep", APPROVED)
    assert "emergency care" in breath.parts[0].body.lower()

    home = plan_turn("", "action:menu", APPROVED)
    assert "action:more" in _ids(home.parts)
    assert any(row_id.startswith("faq:") for row_id in _ids(home.parts))

    existing = plan_turn("What should I do if I have ear pain?", None, APPROVED)
    assert existing.matched_slug == "ear_pain"
    added = plan_turn("Why do I have ear pain?", None, APPROVED)
    assert added.matched_slug == "ear_pain_cause"
