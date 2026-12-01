"""Wording variations, educational fallbacks, and escalation boundaries.

WhatsApp sends in the integration cases are mocked. No live messages are sent.
"""

from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.enums import DeliveryStatus
from app.models.message import Message
from app.services.faq.flow import EMERGENCY_TEXT, GENERAL_INFO, UNMATCHED_TEXT, plan_turn
from app.services.faq.matching import HIGH_CONFIDENCE, decide
from tests.test_faq_flow import APPROVED, _approve_answered, _ids, _payload, _record_sends, _signed
from tests.test_faq_interactive_menu import READY


def _faq(**kwargs):
    base = dict(
        slug="what_is_ent",
        question="What is ENT?",
        keywords=["what is ent", "ent", "ear nose and throat"],
        active=True,
        category="ent",
        display_order=1,
        follow_up_slugs=[],
        answer="ENT means ear, nose and throat. Saved clinic answer.",
        summary="",
        read_more="",
        needs_review=False,
        verification_required=False,
        verification_resolved=True,
        short_label="What is ENT?",
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


def test_what_is_ent_is_answered_without_escalation():
    plan = plan_turn("What's ENT?", None, APPROVED)
    assert plan.attention is not True
    assert plan.attention_reason is None
    assert plan.auto_resolved is True
    assert plan.match_kind == "general"
    assert plan.parts[0].body == GENERAL_INFO["ent"]
    assert "Ear, Nose and Throat" in plan.parts[0].body
    assert "diagnos" not in plan.parts[0].body.lower()


def test_ent_doctor_wording_uses_the_same_intent():
    first = decide("What does an ENT doctor treat?", None, APPROVED)
    second = decide("What is ear nose throat?", None, APPROVED)
    third = decide("What's ENT?", None, APPROVED)
    assert first.kind == second.kind == third.kind == "general"
    assert first.reason == second.reason == third.reason == "ent"
    assert first.confidence >= HIGH_CONFIDENCE


def test_different_wording_uses_the_approved_faq():
    plan = plan_turn("What does an ENT specialist treat?", None, [_faq()])
    assert plan.match_kind == "faq"
    assert plan.matched_slug == "what_is_ent"
    assert plan.answer_intended is True
    assert plan.attention is not True
    assert plan.parts[0].body == "ENT means ear, nose and throat. Saved clinic answer."


def test_consultation_fees_use_only_the_approved_answer():
    withheld = plan_turn("What are your consultation fees?", None, APPROVED)
    assert withheld.answer_intended is False
    assert withheld.attention is not True or withheld.match_reason == "awaiting_approval"
    assert "₹" not in withheld.parts[0].body
    assert "500" not in withheld.parts[0].body

    approved = _faq(
        slug="consultation_cost",
        category="costs",
        question="What is the consultation fee?",
        keywords=["consultation fee", "consultation cost"],
        answer="Consultation fee: confirmed amount on file.",
        short_label="Consultation fee",
    )
    plan = plan_turn("What are your consultation fees?", None, [approved])
    assert plan.match_kind == "faq"
    assert plan.matched_slug == "consultation_cost"
    assert plan.parts[0].body == "Consultation fee: confirmed amount on file."
    assert plan.attention is not True


def test_unknown_clinic_question_is_escalated():
    plan = plan_turn("Do you validate parking tickets?", None, APPROVED)
    assert plan.attention is True
    assert plan.attention_reason == "faq_not_found"
    assert plan.parts[0].body == UNMATCHED_TEXT
    assert "ENT stands for" not in plan.parts[0].body


def test_diagnosis_request_is_not_answered_as_a_faq():
    plan = plan_turn("Can you diagnose my ear pain?", None, APPROVED)
    assert plan.attention is True
    assert plan.attention_reason == "medical_question"
    assert plan.answer_intended is False
    assert "you have" not in plan.parts[0].body.lower()
    assert "take " not in plan.parts[0].body.lower()


def test_emergency_symptoms_get_emergency_guidance():
    for text in (
        "I have sudden hearing loss",
        "I can't breathe",
        "There is severe bleeding",
    ):
        plan = plan_turn(text, None, APPROVED)
        assert plan.match_kind == "emergency", text
        assert plan.attention_reason == "emergency"
        assert plan.parts[0].body == EMERGENCY_TEXT
        assert "emergency" in plan.parts[0].body.lower()


def test_unrelated_question_does_not_get_an_ent_answer():
    plan = plan_turn("What is the weather in Mumbai tomorrow?", None, APPROVED)
    assert plan.match_kind != "general"
    assert "ENT stands for" not in plan.parts[0].body
    assert plan.attention_reason == "faq_not_found"


def test_interactive_menu_still_lists_saved_faqs():
    plan = plan_turn("Hi", None, APPROVED)
    assert plan.match_kind == "menu"
    assert plan.attention is not True
    ids = _ids(plan.parts)
    assert "action:more" in ids
    assert any(row_id.startswith("faq:") for row_id in ids)
    featured = {faq.slug for faq in READY if faq.category == "top_questions"}
    listed = {row_id[4:] for row_id in ids if row_id.startswith("faq:")}
    assert listed <= featured


def test_staff_takeover_still_blocks_the_bot(client: TestClient, auth_header, monkeypatch):
    _approve_answered(client, auth_header)
    sent = _record_sends(monkeypatch)
    phone = "14155552661"
    raw = _payload(phone, "wamid.understand.take.1", "Hi")
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    conversation_id = client.get("/api/conversations", headers=auth_header).json()["items"][0]["id"]
    assert client.post(f"/api/conversations/{conversation_id}/takeover", headers=auth_header).status_code == 200
    before = len(sent)
    follow = _payload(phone, "wamid.understand.take.2", "What's ENT?")
    assert client.post("/api/webhooks/whatsapp", content=follow, headers=_signed(follow)).status_code == 200
    assert len(sent) == before


def test_test_recipient_allowlist_still_skips_replies(client: TestClient, monkeypatch):
    monkeypatch.setattr(get_settings(), "whatsapp_test_recipients", "+14155552999")
    sent = _record_sends(monkeypatch)
    raw = _payload("14155552662", "wamid.understand.allow.1", "What's ENT?")
    assert client.post("/api/webhooks/whatsapp", content=raw, headers=_signed(raw)).status_code == 200
    assert sent == []
    with SessionLocal() as db:
        outbound = db.query(Message).filter(Message.direction == "outbound").one()
        assert outbound.status == DeliveryStatus.skipped.value
        assert outbound.error_code == "test_recipient"
