"""Audit checks for the 50-FAQ catalog. These tests use the local test database only."""

from dataclasses import replace

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.conversation import Conversation
from app.models.faq import Faq
from app.models.faq_reply_log import FaqReplyLog
from app.models.patient import Patient
from app.services.faq.content import (
    CATEGORY_LABELS,
    CATEGORY_ORDER,
    CLINIC_APPROVAL_REQUIRED,
    CLINIC_VERIFICATION_REQUIRED,
    RETIRED_STARTER_SLUGS,
    STARTER_FAQS,
)
from app.services.faq.faq_service import backfill_faq_sections, seed_faqs
from app.services.faq.flow import plan_turn
from app.services.faq.matching import formatted_answer, is_patient_ready, is_placeholder_answer

EXPECTED_COUNTS = {
    "top_questions": 10,
    "rhinoplasty": 15,
    "ent": 10,
    "pricing": 5,
    "consultation": 6,
    "special": 4,
    "ear": 8,
    "sinus": 8,
    "allergy": 8,
}

# Summary sentence and a sentence that appears only in the Read More paragraph.
MAPPED = {
    "nose_shape": (
        "top_questions",
        "Can I change the shape of my nose?",
        "Nose shape",
        "Rhinoplasty may improve the shape or proportions of your nose.",
        "The doctor will examine your nose and discuss achievable options",
    ),
    "what_is_rhinoplasty": (
        "rhinoplasty",
        "What exactly is rhinoplasty?",
        "What is rhinoplasty?",
        "Rhinoplasty is surgery to change the shape of the nose",
        "The operation is tailored to your anatomy and goals",
    ),
    "blocked_nose": (
        "ent",
        "My nose is blocked often. Should I see an ENT doctor?",
        "Blocked nose",
        "Frequent blockage can happen for several reasons",
        "Sudden severe breathing trouble needs urgent assessment.",
    ),
    "consultation_cost": (
        "pricing",
        "What is the consultation fee?",
        "Consultation fee",
        "[CLINIC TO CONFIRM CURRENT FEE]",
        "[CLINIC TO CONFIRM CURRENT FEE AND POLICY]",
    ),
    "rhinoplasty_price": (
        "pricing",
        "Can you share a rhinoplasty price range?",
        "Price range",
        "[CLINIC TO APPROVE PRICE RANGE OR QUOTE POLICY]",
        "[CLINIC TO APPROVE PRICE RANGE OR QUOTE POLICY]",
    ),
    "consultation": (
        "consultation",
        "What happens during the first consultation?",
        "First consultation",
        "The doctor usually asks about your concern",
        "A first visit does not mean you must choose surgery.",
    ),
    "urgent_symptoms": (
        "special",
        "What if I have severe bleeding or trouble breathing?",
        "Urgent symptoms",
        "do not wait for a chatbot reply.",
        "The bot cannot diagnose or manage an emergency.",
    ),
}


def _db() -> Session:
    return SessionLocal()


def _rows() -> list[Faq]:
    db = _db()
    try:
        return db.query(Faq).order_by(Faq.display_order.asc(), Faq.question.asc()).all()
    finally:
        db.close()


def test_catalog_has_fifty_faqs_in_six_categories():
    assert len(STARTER_FAQS) == 74
    counts: dict[str, int] = {}
    for faq in STARTER_FAQS:
        assert faq.category in EXPECTED_COUNTS
        assert len(faq.short_label) <= 24
        counts[faq.category] = counts.get(faq.category, 0) + 1
        summary, detail = faq.answer.split("\n\n", 1)
        assert summary.strip()
        assert detail.strip()
    assert counts == EXPECTED_COUNTS
    assert CATEGORY_ORDER[: len(EXPECTED_COUNTS)] == tuple(EXPECTED_COUNTS)
    for category in EXPECTED_COUNTS:
        assert CATEGORY_LABELS[category]


def test_both_placeholder_markers_stay_on_exactly_six_drafts():
    marked = [faq for faq in STARTER_FAQS if is_placeholder_answer(faq.answer)]
    assert {faq.slug for faq in marked} == set(CLINIC_APPROVAL_REQUIRED)
    assert len(marked) == 6
    text = " ".join(faq.answer for faq in marked)
    assert "[CLINIC TO CONFIRM" in text
    assert "[CLINIC TO APPROVE" in text
    assert all(faq.needs_review for faq in STARTER_FAQS)


def test_unapproved_faqs_are_not_usable_answers(client: TestClient, auth_header):
    rows = _rows()
    starters = {faq.slug: faq for faq in rows if faq.slug in {item.slug for item in STARTER_FAQS}}
    assert len(starters) == 74
    assert not any(is_patient_ready(faq) for faq in starters.values())

    listed = client.get("/api/faqs", headers=auth_header).json()
    by_slug = {item["slug"]: item for item in listed}
    for slug, row in starters.items():
        assert by_slug[slug]["shown_to_patients"] is False
        assert by_slug[slug]["needs_review"] is True
        plan = plan_turn("", f"faq:{slug}", list(starters.values()))
        assert plan.answer_intended is False
        assert row.answer not in " ".join(part.body for part in plan.parts)
        assert "[CLINIC TO" not in " ".join(part.body for part in plan.parts)


def test_new_treatment_faqs_stay_in_the_review_list_until_each_one_is_approved(client: TestClient, auth_header):
    """Ear, sinus, and allergy drafts are returned for review and approved one at a time."""
    listed = client.get("/api/faqs", headers=auth_header)
    assert listed.status_code == 200
    rows = listed.json()
    review = [item for item in rows if item["category"] in {"ear", "sinus", "allergy"}]
    assert len(review) == 24
    assert {item["category"] for item in review} == {"ear", "sinus", "allergy"}
    for item in review:
        assert item["answer_status"] == "needs_review"
        assert item["needs_review"] is True
        assert item["shown_to_patients"] is False
        assert item["active"] is True
        assert item["question"].strip()
        assert item["summary"].strip()
        assert item["read_more"].strip()
        assert item["answer"].strip()

    target = next(item for item in review if item["slug"] == "ear_pain_cause")
    approved = client.patch(f"/api/faqs/{target['id']}", headers=auth_header, json={"approved": True})
    assert approved.status_code == 200, approved.text
    assert approved.json()["answer_status"] == "approved"
    assert approved.json()["needs_review"] is False
    assert approved.json()["shown_to_patients"] is True
    assert approved.json()["active"] is True

    again = {item["slug"]: item for item in client.get("/api/faqs", headers=auth_header).json()}
    assert again["ear_pain_cause"]["answer_status"] == "approved"
    still_review = [item for item in review if item["slug"] != "ear_pain_cause"]
    assert len(still_review) == 23
    for item in still_review:
        saved = again[item["slug"]]
        assert saved["answer_status"] == "needs_review"
        assert saved["needs_review"] is True
        assert saved["shown_to_patients"] is False
        assert saved["active"] is True
        assert saved["category"] == item["category"]


def test_placeholder_stays_blocked_when_approval_flag_is_forced(client: TestClient, auth_header):
    db = _db()
    try:
        for slug in ("consultation_cost", "rhinoplasty_price"):
            row = db.query(Faq).filter(Faq.slug == slug).one()
            assert is_placeholder_answer(row.answer)
            row.needs_review = False
        db.commit()
        forced = db.query(Faq).filter(Faq.slug.in_(["consultation_cost", "rhinoplasty_price"])).all()
        assert all(row.needs_review is False for row in forced)
        assert not any(is_patient_ready(row) for row in forced)
        plan = plan_turn("what is the consultation fee", None, db.query(Faq).all())
        body = " ".join(part.body for part in plan.parts)
        assert plan.answer_intended is False
        assert "[CLINIC TO" not in body
        assert "The consultation fee should be confirmed" not in body
    finally:
        db.close()

    listed = {item["slug"]: item for item in client.get("/api/faqs", headers=auth_header).json()}
    for slug in ("consultation_cost", "rhinoplasty_price"):
        refused = client.patch(f"/api/faqs/{listed[slug]['id']}", headers=auth_header, json={"approved": True})
        assert refused.status_code == 400
    again = {item["slug"]: item for item in client.get("/api/faqs", headers=auth_header).json()}
    for slug in ("consultation_cost", "rhinoplasty_price"):
        assert again[slug]["shown_to_patients"] is False
        assert again[slug]["answer_status"] == "needs_answer"
        assert "[CLINIC TO" in again[slug]["answer"]


def test_only_approved_complete_faqs_can_be_used(client: TestClient, auth_header):
    listed = {item["slug"]: item for item in client.get("/api/faqs", headers=auth_header).json()}
    target = listed["what_is_rhinoplasty"]
    saved = client.patch(f"/api/faqs/{target['id']}", headers=auth_header, json={"approved": True})
    assert saved.status_code == 200, saved.text
    assert saved.json()["shown_to_patients"] is True

    db = _db()
    try:
        rows = db.query(Faq).all()
        ready = [row for row in rows if is_patient_ready(row)]
        assert [row.slug for row in ready] == ["what_is_rhinoplasty"]
        plan = plan_turn("What exactly is rhinoplasty?", None, rows)
        assert plan.answer_intended is True
        assert plan.matched_slug == "what_is_rhinoplasty"
        assert plan.parts[0].body == next(row.answer for row in rows if row.slug == "what_is_rhinoplasty")
        blocked = plan_turn("", "faq:procedure_cost", rows)
        assert blocked.answer_intended is False
    finally:
        db.close()


def test_category_question_button_summary_and_read_more_are_mapped(client: TestClient, auth_header):
    listed = {item["slug"]: item for item in client.get("/api/faqs", headers=auth_header).json()}
    for slug, (category, question, button, summary, detail) in MAPPED.items():
        item = listed[slug]
        assert item["category"] == category
        assert item["question"] == question
        assert item["short_label"] == button
        summary_text, read_more = item["answer"].split("\n\n", 1)
        assert summary in summary_text
        assert detail in read_more
        assert summary not in read_more or summary == detail

    approved = client.patch(
        f"/api/faqs/{listed['what_is_rhinoplasty']['id']}",
        headers=auth_header,
        json={"approved": True},
    )
    assert approved.status_code == 200
    preview = client.get(f"/api/faqs/{listed['what_is_rhinoplasty']['id']}/preview", headers=auth_header)
    assert preview.status_code == 200, preview.text
    messages = preview.json()["messages"]
    body = messages[0]["body"]
    summary, detail = MAPPED["what_is_rhinoplasty"][3:]
    assert body.startswith(summary)
    assert detail in body
    welcome = client.get("/api/faqs/welcome-preview", headers=auth_header)
    options = [option for message in welcome.json()["messages"] for option in message["options"]]
    assert any("Rhinoplasty" in option for option in options)
    assert "What is rhinoplasty?" not in options
    assert "Can you share a rhinoplasty price range?" not in options


def test_retired_starters_are_disabled_without_deleting_history_or_approved_copy(client: TestClient):
    db = _db()
    try:
        patient = Patient(name="Audit", phone_number="14155550111")
        db.add(patient)
        db.flush()
        conversation = Conversation(patient_id=patient.id)
        db.add(conversation)
        db.flush()
        pending = Faq(
            slug="good_candidate",
            category="candidacy",
            question="Who is a good candidate?",
            short_label="Who is a good candidate?",
            answer="Older unapproved starter.",
            keywords=["good candidate"],
            display_order=10,
            active=True,
            follow_up_slugs=[],
            needs_review=True,
        )
        approved = Faq(
            slug="doctor_credentials",
            category="clinic",
            question="What are the doctor's qualifications?",
            short_label="Doctor qualifications",
            answer="The clinic approved this older answer.",
            keywords=["credentials"],
            display_order=40,
            active=True,
            follow_up_slugs=[],
            needs_review=False,
        )
        db.add_all([pending, approved])
        db.flush()
        log = FaqReplyLog(
            conversation_id=conversation.id,
            match_kind="faq",
            match_reason=None,
            faq_slug="doctor_credentials",
            answer_sent=True,
        )
        db.add(log)
        db.commit()
        pending_id, approved_id, log_id = pending.id, approved.id, log.id
        approved_answer = approved.answer

        seed_faqs(db)

        pending_row = db.get(Faq, pending_id)
        approved_row = db.get(Faq, approved_id)
        log_row = db.get(FaqReplyLog, log_id)
        assert pending_row is not None
        assert pending_row.active is False
        assert pending_row.answer == "Older unapproved starter."
        assert approved_row is not None
        assert approved_row.active is True
        assert approved_row.needs_review is False
        assert approved_row.answer == approved_answer
        assert log_row is not None
        assert log_row.faq_slug == "doctor_credentials"
        assert log_row.answer_sent is True
        assert db.query(Faq).filter(Faq.slug.in_(RETIRED_STARTER_SLUGS)).count() == 2
    finally:
        db.close()


def test_reseed_keeps_placeholder_drafts_and_does_not_clear_approval(client: TestClient, auth_header):
    listed = {item["slug"]: item for item in client.get("/api/faqs", headers=auth_header).json()}
    approved = client.patch(
        f"/api/faqs/{listed['recovery']['id']}",
        headers=auth_header,
        json={"approved": True},
    )
    assert approved.json()["shown_to_patients"] is True
    db = _db()
    try:
        fee = db.query(Faq).filter(Faq.slug == "consultation_cost").one()
        fee.answer = "Reception will confirm the fee. [CLINIC TO CONFIRM CURRENT FEE]"
        db.commit()
        seed_faqs(db)
        db.expire_all()
        fee = db.query(Faq).filter(Faq.slug == "consultation_cost").one()
        recovery = db.query(Faq).filter(Faq.slug == "recovery").one()
        untouched = db.query(Faq).filter(Faq.slug == "clinic_timings").one()
        assert "[CLINIC TO CONFIRM CURRENT FEE]" in fee.answer
        assert "Reception will confirm the fee." in fee.answer
        assert fee.needs_review is True
        assert recovery.needs_review is False
        assert recovery.answer.startswith("Many patients resume light daily activities")
        assert "[CLINIC TO CONFIRM DAYS, HOURS AND HOLIDAYS]" in untouched.answer
    finally:
        db.close()

    refreshed = {item["slug"]: item for item in client.get("/api/faqs", headers=auth_header).json()}
    assert refreshed["recovery"]["needs_review"] is False
    assert refreshed["recovery"]["shown_to_patients"] is True
    assert refreshed["consultation_cost"]["shown_to_patients"] is False
    plan = plan_turn(
        "How many days will I need to recover?",
        None,
        [replace(faq, needs_review=refreshed[faq.slug]["needs_review"]) for faq in STARTER_FAQS],
    )
    assert plan.matched_slug == "recovery"
    assert plan.answer_intended is True


def test_eight_verification_faqs_are_the_unmarked_source_entries():
    starters = {faq.slug: faq for faq in STARTER_FAQS}
    assert len(CLINIC_VERIFICATION_REQUIRED) == 8
    titles = []
    for slug in CLINIC_VERIFICATION_REQUIRED:
        faq = starters[slug]
        assert faq.verification_required is True
        assert "[CLINIC TO CONFIRM" not in faq.answer
        assert "[CLINIC TO APPROVE" not in faq.answer
        titles.append(faq.question)
    assert titles == [
        "How much does a nose job cost?",
        "How can I book an appointment with Dr. Jyotsna?",
        "Where is your clinic located?",
        "Can I consult the doctor online?",
        "Do you see children for ENT problems?",
        "What appointment slots are available?",
        "Can a family member come with me?",
        "I live outside Thane. Can I plan surgery here?",
    ]


def test_verification_required_rejects_approval_and_database_flag_changes(client: TestClient, auth_header):
    listed = {item["slug"]: item for item in client.get("/api/faqs", headers=auth_header).json()}
    for slug in CLINIC_VERIFICATION_REQUIRED:
        refused = client.patch(f"/api/faqs/{listed[slug]['id']}", headers=auth_header, json={"approved": True})
        assert refused.status_code == 400, slug

    db = _db()
    try:
        row = db.query(Faq).filter(Faq.slug == "clinic_location").one()
        row.needs_review = False
        db.commit()
        rows = db.query(Faq).all()
        assert is_patient_ready(next(item for item in rows if item.slug == "clinic_location")) is False
        plan = plan_turn("", "faq:clinic_location", rows)
        assert plan.answer_intended is False
        assert "Krishna Tower" not in " ".join(part.body for part in plan.parts)
        still = client.patch(
            f"/api/faqs/{row.id}",
            headers=auth_header,
            json={"approved": True, "verification_resolved": True},
        )
        assert still.status_code == 400
        resolved = client.patch(
            f"/api/faqs/{row.id}",
            headers=auth_header,
            json={"verification_resolved": True},
        )
        assert resolved.status_code == 200, resolved.text
        assert resolved.json()["shown_to_patients"] is False
        approved = client.patch(f"/api/faqs/{row.id}", headers=auth_header, json={"approved": True})
        assert approved.status_code == 200, approved.text
        assert approved.json()["shown_to_patients"] is True
    finally:
        db.close()


def test_summary_and_read_more_persist_and_render_without_splitting_legacy_text(client: TestClient, auth_header):
    for faq in STARTER_FAQS:
        parts = faq.answer.split("\n\n")
        assert len(parts) == 2
        assert faq.summary == parts[0].strip()
        assert faq.read_more == parts[1].strip()
        assert formatted_answer(faq) == faq.answer

    listed = {item["slug"]: item for item in client.get("/api/faqs", headers=auth_header).json()}
    nose = listed["nose_shape"]
    assert nose["summary"].startswith("Rhinoplasty may improve the shape")
    assert "discuss achievable options" in nose["read_more"]
    assert nose["answer"] == f"{nose['summary']}\n\n{nose['read_more']}"

    created = client.post(
        "/api/faqs",
        headers=auth_header,
        json={
            "category": "ent",
            "question": "Is parking available at the clinic?",
            "summary": "Ask reception about parking before you travel.",
            "read_more": "The clinic can confirm the entrance and any nearby options.",
            "answer": "this legacy text should not replace the two sections",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["summary"] == "Ask reception about parking before you travel."
    assert body["read_more"] == "The clinic can confirm the entrance and any nearby options."
    assert body["answer"] == f"{body['summary']}\n\n{body['read_more']}"

    db = _db()
    try:
        legacy = Faq(
            slug="legacy_only",
            category="ent",
            question="What is the parking note?",
            short_label="Parking note",
            answer="One block that must stay together\n\nEven if it contains a blank line.",
            summary="",
            read_more="",
            keywords=[],
            display_order=1,
            active=True,
            follow_up_slugs=[],
            needs_review=True,
        )
        db.add(legacy)
        db.commit()
        backfill_faq_sections(db.connection())
        db.expire_all()
        kept = db.query(Faq).filter(Faq.slug == "legacy_only").one()
        assert kept.summary == ""
        assert kept.read_more == ""
        assert kept.answer == "One block that must stay together\n\nEven if it contains a blank line."
        exact = db.query(Faq).filter(Faq.slug == "nose_shape").one()
        assert exact.summary
        assert exact.read_more
        assert f"{exact.summary}\n\n{exact.read_more}" == exact.answer
    finally:
        db.close()

    preview = client.get(f"/api/faqs/{nose['id']}/preview", headers=auth_header)
    rendered = preview.json()["messages"][0]["body"]
    assert rendered.startswith(nose["summary"])
    assert nose["read_more"] in rendered
