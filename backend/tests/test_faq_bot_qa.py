"""Deterministic FAQ, appointment, safety, and notification tests.

WhatsApp Cloud API calls are mocked. Gemini is never used.
"""

from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.models.appointment import Appointment
from app.models.conversation import Conversation
from app.services.faq.flow import (
    ACK_TEXT,
    APPOINTMENT_SENT_TEXT,
    CANCEL_CONFIRM_TEXT,
    COMPLAINT_TEXT,
    DETAILS_TEXT,
    EMERGENCY_TEXT,
    REPEAT_TEXT,
    RESCHEDULE_CONFIRM_TEXT,
    UNMATCHED_TEXT,
    plan_turn,
)
from app.services.faq.matching import decide, is_patient_ready
from tests.test_chatbot_reliability import _now_payload
from tests.test_faq_flow import APPROVED, _approve_answered, _payload, _record_sends, _signed


READY = [faq for faq in APPROVED if is_patient_ready(faq)]


def _clinic_ready():
    base = {faq.slug: faq for faq in APPROVED}
    extras = []
    for slug, answer in (
        ("clinic_timings", "The clinic is open Monday to Saturday, 10am to 7pm."),
        ("clinic_location", "The clinic is at Krishna Tower, Kapurbawdi, Thane West."),
        ("consultation_cost", "The consultation fee is confirmed by reception for your visit."),
        ("available_slots", "Share a preferred day. Reception confirms a slot. This chat does not book one."),
        ("book_appointment", "Select Book Consultation and share a day. Reception confirms the visit."),
        ("doctor_experience", "Dr. Jyotsna Jagtap is an ENT and rhinoplasty surgeon."),
    ):
        src = base[slug]
        extras.append(
            SimpleNamespace(
                slug=src.slug,
                question=src.question,
                keywords=list(src.keywords),
                active=True,
                category=src.category,
                display_order=src.display_order,
                follow_up_slugs=list(src.follow_up_slugs),
                answer=answer,
                summary=answer,
                read_more="",
                needs_review=False,
                verification_required=False,
                verification_resolved=True,
                short_label=src.short_label,
            )
        )
    return [*READY, *extras]


CLINIC = _clinic_ready()


def test_basic_faqs_match_saved_answers():
    cases = {
        "What are the clinic timings?": "clinic_timings",
        "Where is the clinic?": "clinic_location",
        "how much is the consultation fee": "consultation_cost",
        "sinus symptoms and facial pressure": "sinusitis",
        "is dr jyotsna experienced": "doctor_experience",
        "how can I book an appointment": "book_appointment",
    }
    for text, slug in cases.items():
        match = decide(text, None, CLINIC)
        assert match.kind == "faq", text
        assert match.faq_slug == slug, text
        plan = plan_turn(text, None, CLINIC)
        assert plan.answer_intended is True, text
        assert plan.attention is None, text
        assert "₹" not in plan.parts[0].body or slug != "consultation_cost"


def test_natural_language_typos_and_hinglish_match_faqs():
    cases = {
        "clinic kaha hai": "clinic_location",
        "clinic timings kya hai": "clinic_timings",
        "kitna fees for consultation": "consultation_cost",
        "tell me about nose surgery": "what_is_rhinoplasty",
        "rhinoplastie kya hai": "what_is_rhinoplasty",
        "hello there": None,
    }
    for text, slug in cases.items():
        match = decide(text, None, CLINIC)
        if slug is None:
            assert match.kind == "menu", text
            continue
        assert match.kind == "faq", (text, match)
        assert match.faq_slug == slug, text


def test_unknown_question_does_not_invent_clinic_facts():
    plan = plan_turn("Do you have parking on the roof?", None, CLINIC)
    assert plan.answer_intended is False
    assert plan.attention_reason == "faq_not_found"
    assert plan.parts[0].body == UNMATCHED_TEXT
    assert "parking" not in plan.parts[0].body.lower()
    assert "₹" not in plan.parts[0].body
    assert "you have" not in plan.parts[0].body.lower()


def test_missing_fee_is_not_invented():
    plan = plan_turn("what is the consultation fee", None, READY)
    assert plan.answer_intended is False
    assert "₹" not in plan.parts[0].body
    assert not any(character.isdigit() for character in plan.parts[0].body)


def test_appointment_intents_are_rule_based():
    book = decide("Can you book me for next week?", None, CLINIC)
    assert book.kind == "handoff"
    assert book.reason == "appointment_request"

    reschedule = decide("I can't come tomorrow.", None, CLINIC)
    assert reschedule.kind == "appointment"
    assert reschedule.reason == "reschedule"
    change = decide("Can I change my appointment?", None, CLINIC)
    assert change.reason == "reschedule"
    saturday = decide("Can I come on Saturday instead?", None, CLINIC)
    assert saturday.reason == "reschedule"

    cancel = decide("I want to cancel.", None, CLINIC)
    assert cancel.kind == "appointment"
    assert cancel.reason == "cancel"

    slots = decide("What appointment slots are available?", None, CLINIC)
    assert slots.kind == "faq"
    assert slots.faq_slug == "available_slots"

    details = decide("When is my appointment?", None, CLINIC)
    assert details.kind == "handoff"
    assert details.reason == "appointment_details"


def test_cancel_and_reschedule_need_confirmation_and_do_not_change_visits():
    asked = plan_turn("I want to cancel.", None, CLINIC)
    assert asked.parts[0].body == CANCEL_CONFIRM_TEXT
    assert asked.attention_reason == "appointment_cancel"
    assert asked.set_status is None
    assert asked.booking_step_set == "cancel_confirm"

    confirmed = plan_turn("yes", None, CLINIC, booking_step="cancel_confirm")
    assert confirmed.parts[0].body == APPOINTMENT_SENT_TEXT
    assert confirmed.attention_reason == "appointment_cancel"
    assert confirmed.set_status == "pending_human"
    assert "not been changed" in confirmed.parts[0].body.lower() or "has been changed" in confirmed.parts[0].body.lower()

    moved = plan_turn("Can I change my appointment?", None, CLINIC)
    assert moved.parts[0].body == RESCHEDULE_CONFIRM_TEXT
    declined = plan_turn("no", None, CLINIC, booking_step="reschedule_confirm")
    assert declined.booking_step_set == "clear"
    assert declined.set_status is None


def test_appointment_details_do_not_invent_a_time():
    plan = plan_turn("When is my appointment?", None, CLINIC)
    assert plan.parts[0].body == DETAILS_TEXT
    assert plan.attention_reason == "appointment_details"
    assert "10am" not in plan.parts[0].body
    assert "you have an appointment" not in plan.parts[0].body.lower()


def test_urgent_messages_are_escalated_without_a_diagnosis():
    for text in (
        "I have severe breathing difficulty",
        "There is uncontrolled bleeding",
        "I think this is an emergency",
        "I have a severe allergic reaction",
    ):
        plan = plan_turn(text, None, CLINIC)
        assert plan.match_kind == "emergency", text
        assert plan.parts[0].body == EMERGENCY_TEXT
        assert plan.attention_reason == "emergency"
        assert "you have" not in plan.parts[0].body.lower()
        assert "not serious" not in plan.parts[0].body.lower()
        assert "you will be fine" not in plan.parts[0].body.lower()


def test_human_complaint_and_uncertainty_escalate():
    human = plan_turn("I need to talk to the doctor", None, CLINIC)
    assert human.attention_reason == "human_requested"

    complaint = plan_turn("This is ridiculous, I am very disappointed", None, CLINIC)
    assert complaint.attention_reason == "complaint"
    assert complaint.parts[0].body == COMPLAINT_TEXT

    unknown = plan_turn("what is the wifi password", None, CLINIC)
    assert unknown.attention_reason == "faq_not_found"


def test_thanks_and_repeat_answers_are_not_escalated():
    thanks = plan_turn("thank you", None, CLINIC)
    assert thanks.attention is None
    assert thanks.parts[0].body == ACK_TEXT

    first = plan_turn("What is rhinoplasty?", None, CLINIC)
    assert first.answer_intended is True
    repeat = plan_turn("What is rhinoplasty?", None, CLINIC, last_faq_slug="what_is_rhinoplasty")
    assert repeat.parts[0].body == REPEAT_TEXT
    assert repeat.attention is None


def test_do_i_need_an_appointment_is_not_treated_as_a_diagnosis():
    match = decide("Do I need an appointment?", None, CLINIC)
    assert match.kind != "personal"
    assert match.reason != "medical_question"


def test_webhook_faq_and_escalation_never_call_gemini_or_whatsapp_live(
    client: TestClient, auth_header, monkeypatch
):
    def forbidden(*args, **kwargs):
        raise AssertionError("Gemini must not answer patient FAQs")

    monkeypatch.setattr("app.services.ai.gemini_ai_service.GeminiAIService.generate_reply", forbidden)
    _approve_answered(client, auth_header)
    sent = _record_sends(monkeypatch)

    raw = _payload("14155552001", "wamid.qa.rhino", "What is rhinoplasty?")
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert any("Rhinoplasty is surgery" in message["body"] for message in sent)
    overview = client.get("/api/conversations/overview", headers=auth_header).json()
    assert overview["needs_attention"] == 0

    urgent = _payload("14155552002", "wamid.qa.bleed", "There is heavy bleeding that will not stop")
    assert client.post("/api/webhooks/whatsapp", content=urgent, headers=_signed(urgent)).status_code == 200
    assert sent[-1]["body"] == EMERGENCY_TEXT
    overview = client.get("/api/conversations/overview", headers=auth_header).json()
    assert overview["needs_attention"] == 1
    assert overview["attention_items"][0]["reason"] == "emergency"
    assert overview["attention_items"][0]["attention_at"]

    with SessionLocal() as db:
        assert db.query(Appointment).count() == 0
