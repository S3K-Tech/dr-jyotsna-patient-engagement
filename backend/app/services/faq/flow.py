"""Turn a matched FAQ into WhatsApp messages. The text is copied from the FAQ record."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.services.faq.matching import (
    FaqEntry,
    Match,
    decide,
    formatted_answer,
    is_no,
    is_patient_ready,
    is_yes,
)

WELCOME_TEXT = (
    "Hi! Welcome to Dr. Jyotsna Jagtap ENT Hospital & Rhinoplasty Center. 👋\n\n"
    "How can we help you today?\n\n"
    "Please select an option below:"
)
MENU_TEXT = "Please select an option below:"
SEE_MORE = "See more questions"
MAIN_MENU = "Main menu"
NO_FAQS_TEXT = "Type your question in your own words, or ask the clinic team to help."
ASK_TEXT = "Sure. Please type your question and we'll check our saved answers."
FOLLOW_UP_TEXT = "Would you like to know more?"
HANDOFF_TEXT = (
    "Of course. We've passed your request to the clinic team. "
    "Someone from the team will get back to you."
)
EMERGENCY_TEXT = (
    "If this is an emergency, contact local emergency services or go to the nearest hospital now. "
    "We've also passed your message to the clinic team."
)
ASK_ANOTHER = "Ask another question"
TALK_TO_CLINIC = "Talk to the clinic"
BOOK_TITLE = "Book Consultation"
BOOK_DESCRIPTION = "Book a Consultation / Appointment"
MORE_TOPICS = "More topics"
ASK_CONCERN_TEXT = (
    "Please describe your concern in one message. "
    "If you have sudden hearing loss, trouble breathing, heavy bleeding, or severe pain, "
    "seek medical care now instead of waiting for an appointment."
)
ASK_TIMING_TEXT = (
    "What day and time would you prefer? "
    "The clinic checks the schedule and confirms a time. "
    "This message does not confirm the appointment."
)
BOOKING_RECEIVED_TEXT = (
    "Thank you. We've passed your consultation request to the clinic. "
    "This is not a confirmed appointment until the clinic approves a time. "
    "Someone from the team will get back to you."
)
LIST_BUTTON = "Select option"
UNMATCHED_TEXT = (
    "I don't have a saved answer that matches that question, so I won't guess. "
    "We've passed your question to the clinic team, and someone will get back to you."
)
REPEAT_TEXT = (
    "That's the same saved answer I just shared. "
    "If you need something else, type another question or talk to the clinic."
)
ACK_TEXT = "You're welcome. Type another question if you need anything else, or talk to the clinic."
CANCEL_CONFIRM_TEXT = (
    "You want to cancel an appointment. Reply YES to send this to the clinic team. "
    "The appointment will not change until the clinic confirms. Reply NO to keep it as it is."
)
RESCHEDULE_CONFIRM_TEXT = (
    "You want to change an appointment. Reply YES to send this to the clinic team. "
    "The appointment will not change until the clinic confirms a new time. Reply NO to leave it as it is."
)
APPOINTMENT_SENT_TEXT = (
    "We've passed this to the clinic team. "
    "No appointment has been changed yet. Someone from the team will confirm with you."
)
COMPLAINT_TEXT = (
    "I'm sorry this has been frustrating. We've passed your message to the clinic team, "
    "and someone will get back to you."
)
DETAILS_TEXT = (
    "I can't look up a personal appointment from this chat. "
    "We've asked the clinic team to check your booking and get back to you."
)
MENU_FALLBACK_TEXT = (
    "I don't have a saved answer that matches that question, so I won't guess. "
    "You can choose a question below, rephrase it, or ask the clinic team."
)
CLARIFY_TEXT = "I want to send the right saved answer. Which of these is closest to your question?"
AWAITING_TEXT = {
    "cost": (
        "This chat cannot quote consultation or procedure fees. "
        "The clinic confirms current costs directly. "
        "Ask the clinic team, or share a preferred day and time and they will confirm an appointment."
    ),
    "credentials": (
        "I can't share the doctor's qualifications or registration details until the clinic approves that reply. "
        "Please ask the clinic team for the confirmed information."
    ),
    "clinic": (
        "The clinic has not approved the address, hours, or phone number for this chat, so I can't send them. "
        "Please ask the clinic team for the confirmed details."
    ),
    "unapproved": (
        "I have a saved reply for that, but the clinic has not approved it for patients yet, so I can't send it. "
        "Please ask the clinic team, or choose another question."
    ),
}

LIST_TITLE_LIMIT = 24
BUTTON_TITLE_LIMIT = 20
DESCRIPTION_LIMIT = 72
MAX_LIST_ROWS = 10


@dataclass
class Row:
    id: str
    title: str
    description: str = ""


@dataclass
class Section:
    title: str
    rows: list[Row] = field(default_factory=list)


@dataclass
class OutPart:
    body: str
    kind: str = "text"  # text | buttons | list
    sections: list[Section] = field(default_factory=list)
    list_button: str = "Choose"

    @property
    def transcript(self) -> str:
        labels = [row.title for section in self.sections for row in section.rows]
        if not labels:
            return self.body
        return f"{self.body}\n\nOptions: {' · '.join(labels)}"


@dataclass
class TurnPlan:
    parts: list[OutPart]
    set_status: str | None = None
    attention: bool | None = None
    attention_reason: str | None = None
    auto_resolved: bool | None = None
    match_kind: str = "menu"
    matched_slug: str | None = None
    match_reason: str | None = None
    answer_intended: bool = False
    # clear | concern | timing. None leaves a booking the patient already started.
    booking_step_set: str | None = None
    booking_concern: str | None = None
    request_concern: str | None = None
    request_timing: str | None = None


def _turn(match: Match, parts: list[OutPart], **kwargs) -> TurnPlan:
    return TurnPlan(
        parts=parts,
        match_kind=match.kind,
        matched_slug=match.faq_slug,
        match_reason=match.reason,
        answer_intended=match.kind == "faq" and bool(match.faq_slug),
        **kwargs,
    )


def plan_turn(
    text: str,
    selection_id: str | None,
    faqs: list[FaqEntry],
    *,
    booking_step: str | None = None,
    booking_concern: str | None = None,
    last_faq_slug: str | None = None,
) -> TurnPlan:
    """Reply for one inbound message.

    `booking_step` is the consultation request the patient is in the middle of.
    Free text there is their concern or preferred time. Emergency wording and an
    explicit menu or handoff selection still leave that request unfinished.
    """
    selection = (selection_id or "").strip()
    if selection == "action:book":
        return _ask_concern()
    if booking_step in {"cancel_confirm", "reschedule_confirm"}:
        return _confirm_appointment_change(booking_step, text or "", selection_id, faqs, last_faq_slug)
    if booking_step in {"concern", "timing"}:
        match = decide(text, selection_id, faqs, last_faq_slug=last_faq_slug)
        if _booking_captures(match, text or "", selection):
            return _capture_booking(booking_step, booking_concern, text or "")
        plan = _plan_matched(text, selection_id, faqs, last_faq_slug)
        plan.booking_step_set = "clear"
        return plan
    return _plan_matched(text, selection_id, faqs, last_faq_slug)


def _plan_matched(
    text: str,
    selection_id: str | None,
    faqs: list[FaqEntry],
    last_faq_slug: str | None = None,
) -> TurnPlan:
    match = decide(text, selection_id, faqs, last_faq_slug=last_faq_slug)
    ready = patient_ready(faqs)
    by_slug = {faq.slug: faq for faq in ready}
    if match.kind == "faq" and match.faq_slug:
        faq = by_slug.get(match.faq_slug)
        if faq is None:
            return _turn(Match(kind="menu"), welcome_parts(ready))
        if last_faq_slug and last_faq_slug == faq.slug:
            return _turn(
                match,
                [OutPart(body=REPEAT_TEXT), _follow_up(faq, by_slug)],
                auto_resolved=True,
            )
        return _turn(
            match,
            [
                OutPart(body=formatted_answer(faq)),
                _follow_up(faq, by_slug),
            ],
            auto_resolved=True,
        )
    if match.kind == "ack":
        return _turn(match, [OutPart(body=ACK_TEXT)], auto_resolved=True)
    if match.kind == "appointment" and match.reason == "cancel":
        return _ask_appointment_change("cancel_confirm")
    if match.kind == "appointment" and match.reason == "reschedule":
        return _ask_appointment_change("reschedule_confirm")
    if match.kind == "category":
        if (match.reason or "").startswith("menu:topics"):
            return _turn(match, topics_parts(ready))
        return _turn(match, category_parts(ready, match.reason or ""))
    if match.kind == "menu":
        greet = (selection_id or "").strip() not in ("action:menu", "action:other")
        return _turn(match, welcome_parts(ready, greet=greet))
    if match.kind == "ask":
        return _turn(match, [OutPart(body=ASK_TEXT)])
    if match.kind == "clarify":
        return _turn(match, _clarify_parts(match.candidates, by_slug, ready))
    if match.kind == "personal":
        return _turn(
            match,
            [OutPart(body=_personal_text(match.topic))],
            set_status="pending_human",
            attention=True,
            attention_reason="medical_question",
            auto_resolved=False,
        )
    if match.kind == "emergency":
        return _turn(
            match,
            [OutPart(body=EMERGENCY_TEXT)],
            set_status="pending_human",
            attention=True,
            attention_reason="emergency",
            auto_resolved=False,
        )
    if match.kind == "handoff":
        body = HANDOFF_TEXT
        if match.reason == "complaint":
            body = COMPLAINT_TEXT
        elif match.reason == "appointment_details":
            body = DETAILS_TEXT
        return _turn(
            match,
            [OutPart(body=body)],
            set_status="pending_human",
            attention=True,
            attention_reason=match.reason or "human_requested",
            auto_resolved=False,
        )
    if match.kind == "no_match" and match.reason == "awaiting_approval":
        return _turn(match, _awaiting_parts(match.topic, ready))
    # A typed question with no confident saved answer is handed to staff.
    # A stale button selection still returns to the menu, because there is no new question to keep.
    if match.kind == "no_match" and not (selection_id or "").strip():
        return _turn(
            match,
            [OutPart(body=UNMATCHED_TEXT)],
            set_status="pending_human",
            attention=True,
            attention_reason="faq_not_found",
            auto_resolved=False,
        )
    return _turn(match, welcome_parts(ready))


def patient_ready(faqs: list[FaqEntry]) -> list[FaqEntry]:
    return [faq for faq in faqs if is_patient_ready(faq)]


def preview_faq(faq: FaqEntry, faqs: list[FaqEntry]) -> list[OutPart]:
    by_slug = {item.slug: item for item in patient_ready(faqs)}
    return [OutPart(body=formatted_answer(faq) or "(No answer saved yet)"), _follow_up(faq, by_slug)]


PERSONAL_HANDOFF = (
    "We've passed your question to the clinic team, and someone will get back to you. "
    "If your symptoms are severe or getting worse, please contact the clinic or local emergency services directly."
)


def _personal_text(topic: str | None) -> str:
    if topic:
        return (
            f"I can share general information about {topic}, but only a clinical assessment "
            f"can answer a personal medical question like this.\n\n{PERSONAL_HANDOFF}"
        )
    return (
        "I can share general information, but only a clinical assessment can answer a personal medical question.\n\n"
        f"{PERSONAL_HANDOFF}"
    )


# Navigation groups. Stored FAQ categories and answers stay as they are.
# Slugs missing from this map are appended from their stored category.
_MENU_CATEGORIES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "rhinoplasty",
        "Rhinoplasty & Nose Surgery",
        (
            "what_is_rhinoplasty",
            "eligible",
            "surgery_age",
            "nose_shape",
            "breathing_and_shape",
            "crooked_nose",
            "nose_hump",
            "wide_nose",
            "nose_tip",
            "open_closed",
            "closed_scars",
            "revision_surgery",
            "natural_results",
            "before_after",
            "reel_result",
        ),
    ),
    (
        "ent",
        "ENT Treatments",
        (
            "sinusitis",
            "blocked_nose",
            "ear_pain",
            "hearing_loss",
            "ear_discharge",
            "tonsil_surgery",
            "throat_infection",
            "snoring",
            "child_ent",
            "sinus_surgery",
        ),
    ),
    (
        "consultations",
        "Consultations & Appointments",
        (
            "book_appointment",
            "available_slots",
            "online_consultation",
            "consultation",
            "what_to_bring",
            "doctor_experience",
        ),
    ),
    (
        "recovery",
        "Surgery & Recovery",
        (
            "surgery_pain",
            "recovery",
            "surgery_risks",
            "hospital_stay",
            "post_surgery_care",
            "final_result",
            "previous_surgeries",
            "urgent_symptoms",
        ),
    ),
    (
        "fees",
        "Fees & Insurance",
        (
            "rhinoplasty_price",
            "procedure_cost",
            "surgery_estimate",
            "consultation_cost",
            "payment_options",
            "insurance_cover",
        ),
    ),
    (
        "clinic",
        "Clinic Location & Timings",
        (
            "clinic_location",
            "clinic_timings",
            "travel_directions",
            "outstation",
            "family_member",
        ),
    ),
    (
        "ear",
        "Ear Treatments",
        (
            "ear_pain_cause",
            "ear_fullness",
            "ear_ringing",
            "sudden_hearing_loss",
            "ear_itch_discharge",
            "frequent_ear_infection",
            "ear_vertigo",
            "ear_wax_removal",
        ),
    ),
    (
        "sinus",
        "Sinus Treatments",
        (
            "sinus_symptoms",
            "frequent_nasal_block",
            "sinus_facial_pain",
            "repeated_sinus_infection",
            "sinus_headache",
            "cold_or_sinusitis",
            "sinus_when_to_consult",
            "chronic_sinusitis",
        ),
    ),
    (
        "allergy",
        "Allergy Treatments",
        (
            "morning_sneezing",
            "sneeze_runny_nose",
            "dust_pollen_allergy",
            "allergic_rhinitis",
            "allergy_blocked_nose",
            "allergy_breathing_sleep",
            "allergy_treatment",
            "allergy_when_to_consult",
        ),
    ),
)

# Ear, sinus, and allergy open from "More topics" so the first list stays within WhatsApp's 10-row limit.
_EXTRA_MENU_KEYS = ("ear", "sinus", "allergy")

_STORED_CATEGORY_MENU = {
    "top_questions": "rhinoplasty",
    "rhinoplasty": "rhinoplasty",
    "candidacy": "rhinoplasty",
    "cosmetic_functional": "rhinoplasty",
    "preservation_revision": "rhinoplasty",
    "ent": "ent",
    "consultation": "consultations",
    "appointments": "consultations",
    "preparation_recovery": "recovery",
    "special": "recovery",
    "pricing": "fees",
    "costs": "fees",
    "clinic": "clinic",
    "ear": "ear",
    "sinus": "sinus",
    "allergy": "allergy",
}

_NAV_ROWS = (
    Row(id="action:menu", title=MAIN_MENU),
    Row(id="action:ask", title=ASK_ANOTHER),
)


def _booking_nav() -> list[Row]:
    return [
        Row(id="action:menu", title=MAIN_MENU),
        Row(id="action:talk", title=TALK_TO_CLINIC),
    ]


def _ask_concern() -> TurnPlan:
    return TurnPlan(
        parts=[
            OutPart(
                body=ASK_CONCERN_TEXT,
                kind="buttons",
                sections=[Section(title="Next step", rows=_booking_nav())],
            )
        ],
        booking_step_set="concern",
        match_kind="menu",
    )


def _booking_captures(match: Match, text: str, selection: str) -> bool:
    """Free text answers the booking question. Safety and explicit navigation do not."""
    if selection:
        return False
    if match.kind in {"emergency", "personal", "appointment"}:
        return False
    if match.kind == "handoff" and match.reason != "appointment_request":
        return False
    # "hi" or "menu" leaves the booking and shows the welcome list again.
    if match.kind == "menu" and text.strip():
        return False
    return True


def _ask_appointment_change(step: str) -> TurnPlan:
    body = CANCEL_CONFIRM_TEXT if step == "cancel_confirm" else RESCHEDULE_CONFIRM_TEXT
    reason = "appointment_cancel" if step == "cancel_confirm" else "appointment_reschedule"
    return TurnPlan(
        parts=[
            OutPart(
                body=body,
                kind="buttons",
                sections=[Section(title="Next step", rows=_booking_nav())],
            )
        ],
        booking_step_set=step,
        attention=True,
        attention_reason=reason,
        auto_resolved=False,
        match_kind="appointment",
        match_reason="cancel" if step == "cancel_confirm" else "reschedule",
    )


def _confirm_appointment_change(
    step: str,
    text: str,
    selection_id: str | None,
    faqs: list[FaqEntry],
    last_faq_slug: str | None,
) -> TurnPlan:
    selection = (selection_id or "").strip()
    reason = "appointment_cancel" if step == "cancel_confirm" else "appointment_reschedule"
    if selection == "action:talk":
        plan = _plan_matched("", "action:talk", faqs, last_faq_slug)
        plan.booking_step_set = "clear"
        return plan
    if selection == "action:menu" or is_no(text):
        plan = _plan_matched("", "action:menu", faqs, last_faq_slug)
        plan.booking_step_set = "clear"
        return plan
    if is_yes(text) or (selection and selection.startswith("action:")):
        return TurnPlan(
            parts=[OutPart(body=APPOINTMENT_SENT_TEXT)],
            set_status="pending_human",
            attention=True,
            attention_reason=reason,
            auto_resolved=False,
            booking_step_set="clear",
            match_kind="handoff",
            match_reason=reason,
        )
    match = decide(text, selection_id, faqs, last_faq_slug=last_faq_slug)
    if match.kind in {"emergency", "personal"} or (match.kind == "handoff" and match.reason == "human_requested"):
        plan = _plan_matched(text, selection_id, faqs, last_faq_slug)
        plan.booking_step_set = "clear"
        return plan
    return _ask_appointment_change(step)


def _capture_booking(step: str, saved_concern: str | None, text: str) -> TurnPlan:
    cleaned = " ".join(text.split())
    if step == "concern":
        if not cleaned:
            return _ask_concern()
        return TurnPlan(
            parts=[
                OutPart(
                    body=ASK_TIMING_TEXT,
                    kind="buttons",
                    sections=[Section(title="Next step", rows=_booking_nav())],
                )
            ],
            booking_step_set="timing",
            booking_concern=cleaned[:4000],
            match_kind="menu",
        )
    concern = " ".join((saved_concern or "").split())
    if not concern:
        return _ask_concern()
    if not cleaned:
        return TurnPlan(
            parts=[
                OutPart(
                    body=ASK_TIMING_TEXT,
                    kind="buttons",
                    sections=[Section(title="Next step", rows=_booking_nav())],
                )
            ],
            booking_step_set="timing",
            booking_concern=concern[:4000],
            match_kind="menu",
        )
    return TurnPlan(
        parts=[OutPart(body=BOOKING_RECEIVED_TEXT)],
        set_status="pending_human",
        attention=True,
        attention_reason="appointment_request",
        auto_resolved=False,
        booking_step_set="clear",
        request_concern=concern[:4000],
        request_timing=cleaned[:255],
        match_kind="handoff",
        match_reason="appointment_request",
    )


def welcome_parts(ready: list[FaqEntry], *, greet: bool = True, intro: str | None = None) -> list[OutPart]:
    """Category menu only. Individual FAQs appear after a category is chosen."""
    if intro is not None:
        body = intro
    elif greet:
        body = WELCOME_TEXT
    else:
        body = MENU_TEXT
    actions = [
        Row(id="action:book", title=BOOK_TITLE),
        Row(id="action:ask", title=ASK_ANOTHER),
        Row(id="action:talk", title=TALK_TO_CLINIC),
    ]
    if not ready:
        text = body if NO_FAQS_TEXT in body else f"{body}\n\n{NO_FAQS_TEXT}"
        return [OutPart(body=text, kind="buttons", sections=[Section(title="Options", rows=actions)])]
    rows = _welcome_rows(ready)
    if not rows:
        text = body if NO_FAQS_TEXT in body else f"{body}\n\n{NO_FAQS_TEXT}"
        return [OutPart(body=text, kind="buttons", sections=[Section(title="Options", rows=actions)])]
    return [
        OutPart(
            body=body,
            kind="list",
            sections=[Section(title="How we can help", rows=rows)],
            list_button=LIST_BUTTON,
        )
    ]


def topics_parts(ready: list[FaqEntry]) -> list[OutPart]:
    """Ear, sinus, and allergy, plus any category that did not fit on the first page."""
    _shown, overflow, extras = _split_welcome_groups(ready)
    rows = [_category_row(key, label) for key, label, _faqs in (*overflow, *extras)]
    rows.append(Row(id="action:menu", title=MAIN_MENU))
    rows.append(Row(id="action:talk", title=TALK_TO_CLINIC))
    rows = rows[:MAX_LIST_ROWS]
    return [
        OutPart(
            body="Ear, sinus and allergy treatments\n\nChoose a topic, or return to the main menu.",
            kind="list",
            sections=[Section(title="More topics", rows=rows)],
            list_button=LIST_BUTTON,
        )
    ]


def category_parts(ready: list[FaqEntry], selection: str) -> list[OutPart]:
    key, page = _parse_menu(selection)
    grouped = {group_key: (label, faqs) for group_key, label, faqs in _grouped_faqs(ready)}
    found = grouped.get(key)
    if found is None:
        return welcome_parts(ready, greet=False)
    label, faqs = found
    if not faqs:
        return [
            OutPart(
                body=(
                    f"{label}\n\nThe clinic has not approved a saved answer for this topic yet. "
                    "Type your question, or talk to the team."
                ),
                kind="buttons",
                sections=[
                    Section(
                        title="Next step",
                        rows=[*_NAV_ROWS, Row(id="action:talk", title=TALK_TO_CLINIC)],
                    )
                ],
            )
        ]
    offset = page
    if offset >= len(faqs) and offset > 0:
        return category_parts(ready, f"menu:{key}")
    room = MAX_LIST_ROWS - len(_NAV_ROWS)
    chunk = faqs[offset : offset + room]
    more = offset + room < len(faqs)
    if more:
        chunk = chunk[:-1]
    rows = [_faq_row(faq) for faq in chunk]
    if more:
        rows.append(Row(id=f"menu:{key}:{offset + len(chunk)}", title=SEE_MORE))
    rows.extend(_NAV_ROWS)
    return [
        OutPart(
            body=f"{label}\n\nChoose a question, or type your own.",
            kind="list",
            sections=[Section(title="Questions", rows=rows)],
            list_button=LIST_BUTTON,
        )
    ]


def _list_part(body: str, sections: list[Section]) -> OutPart:
    return OutPart(body=body, kind="list", sections=sections, list_button=LIST_BUTTON)


def _clarify_parts(slugs: tuple[str, ...], by_slug: dict[str, FaqEntry], ready: list[FaqEntry]) -> list[OutPart]:
    rows = [_faq_row(by_slug[slug]) for slug in slugs if slug in by_slug]
    if not rows:
        return welcome_parts(ready, greet=False, intro=MENU_FALLBACK_TEXT)
    rows = rows[: MAX_LIST_ROWS - 1]
    rows.append(Row(id="action:talk", title=TALK_TO_CLINIC))
    kind = "buttons" if len(rows) <= 3 and all(len(row.title) <= BUTTON_TITLE_LIMIT for row in rows) else "list"
    return [
        OutPart(
            body=CLARIFY_TEXT,
            kind=kind,
            sections=[Section(title="Closest questions", rows=rows)],
            list_button="Choose",
        )
    ]


def _awaiting_parts(topic: str | None, ready: list[FaqEntry]) -> list[OutPart]:
    body = AWAITING_TEXT.get(topic or "", AWAITING_TEXT["unapproved"])
    rows: list[Row] = []
    book = next((faq for faq in ready if faq.slug == "book_appointment"), None)
    if book is not None:
        rows.append(_faq_row(book))
    rows.append(Row(id="action:ask", title=ASK_ANOTHER))
    rows.append(Row(id="action:talk", title=TALK_TO_CLINIC))
    kind = "buttons" if len(rows) <= 3 and all(len(row.title) <= BUTTON_TITLE_LIMIT for row in rows) else "list"
    return [OutPart(body=body, kind=kind, sections=[Section(title="Next step", rows=rows)], list_button="Next step")]


def _category_row(key: str, label: str) -> Row:
    title = clip(label, LIST_TITLE_LIMIT)
    description = "" if title == label else clip(label, DESCRIPTION_LIMIT)
    return Row(id=f"menu:{key}", title=title, description=description)


def _split_welcome_groups(
    ready: list[FaqEntry],
) -> tuple[list[tuple[str, str, list[FaqEntry]]], list[tuple[str, str, list[FaqEntry]]], list[tuple[str, str, list[FaqEntry]]]]:
    """Primary categories for page one, overflow, and the ear/sinus/allergy page."""
    primary: list[tuple[str, str, list[FaqEntry]]] = []
    extras: list[tuple[str, str, list[FaqEntry]]] = []
    for key, label, faqs in _grouped_faqs(ready):
        if key == "other" and not faqs:
            continue
        if key in _EXTRA_MENU_KEYS:
            if faqs:
                extras.append((key, label, faqs))
            continue
        primary.append((key, label, faqs))
    head = 1  # Book a consultation
    talk = 1
    more = 1 if extras or len(primary) + head + talk > MAX_LIST_ROWS else 0
    budget = MAX_LIST_ROWS - head - talk - more
    return primary[:budget], primary[budget:], extras


def _welcome_rows(ready: list[FaqEntry]) -> list[Row]:
    shown, overflow, extras = _split_welcome_groups(ready)
    rows = [Row(id="action:book", title=BOOK_TITLE, description=BOOK_DESCRIPTION)]
    rows.extend(_category_row(key, label) for key, label, _faqs in shown)
    if overflow or extras:
        rows.append(Row(id="menu:topics", title=MORE_TOPICS, description="Ear, sinus and allergy"))
    rows.append(Row(id="action:talk", title="Talk to our Team"))
    return rows[:MAX_LIST_ROWS]


def _grouped_faqs(ready: list[FaqEntry]) -> list[tuple[str, str, list[FaqEntry]]]:
    by_slug = {faq.slug: faq for faq in ready}
    placed: set[str] = set()
    groups: list[tuple[str, str, list[FaqEntry]]] = []
    for key, label, slugs in _MENU_CATEGORIES:
        faqs = []
        for slug in slugs:
            faq = by_slug.get(slug)
            if faq is None or faq.slug in placed:
                continue
            faqs.append(faq)
            placed.add(faq.slug)
        groups.append((key, label, faqs))
    extras: dict[str, list[FaqEntry]] = {key: [] for key, _label, _slugs in _MENU_CATEGORIES}
    other: list[FaqEntry] = []
    for faq in sorted(ready, key=lambda item: (item.display_order, item.question)):
        if faq.slug in placed:
            continue
        target = _STORED_CATEGORY_MENU.get(faq.category)
        if target in extras:
            extras[target].append(faq)
        else:
            other.append(faq)
    merged: list[tuple[str, str, list[FaqEntry]]] = []
    for key, label, faqs in groups:
        merged.append((key, label, faqs + extras[key]))
    if other:
        merged.append(("other", "Other questions", other))
    return merged


def _parse_menu(selection: str) -> tuple[str, int]:
    parts = (selection or "").split(":")
    key = parts[1] if len(parts) > 1 else ""
    page = 0
    if len(parts) > 2 and parts[2].isdigit():
        page = int(parts[2])
    return key, page


def _faq_row(faq: FaqEntry) -> Row:
    label = _option_label(faq)
    return Row(id=f"faq:{faq.slug}", title=clip(label, LIST_TITLE_LIMIT), description=_description(faq, label))


def _follow_up(faq: FaqEntry, by_slug: dict[str, FaqEntry]) -> OutPart:
    rows: list[Row] = []
    for slug in faq.follow_up_slugs or []:
        related = by_slug.get(slug)
        if related is None or related.slug == faq.slug:
            continue
        rows.append(_faq_row(related))
    rows = rows[: MAX_LIST_ROWS - 3]
    rows.append(Row(id="action:menu", title=MAIN_MENU))
    rows.append(Row(id="action:ask", title=ASK_ANOTHER))
    rows.append(Row(id="action:talk", title=TALK_TO_CLINIC))
    kind = "buttons" if len(rows) <= 3 and all(len(row.title) <= BUTTON_TITLE_LIMIT for row in rows) else "list"
    return OutPart(
        body=FOLLOW_UP_TEXT,
        kind=kind,
        sections=[Section(title="Know more", rows=rows)],
        list_button="See options",
    )


def _option_label(faq: FaqEntry) -> str:
    label = (faq.short_label or "").strip() or faq.question
    return " ".join(label.split())


def _description(faq: FaqEntry, label: str) -> str:
    question = " ".join(faq.question.split())
    if question.lower() == label.lower():
        return ""
    return clip(question, DESCRIPTION_LIMIT)


def sections_payload(part: OutPart) -> list[dict]:
    return [
        {
            "title": section.title,
            "rows": [
                {"id": row.id, "title": row.title, "description": row.description}
                for row in section.rows
            ],
        }
        for section in part.sections
    ]


def clip(text: str, limit: int) -> str:
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    trimmed = cleaned[: limit - 1].rstrip()
    return f"{trimmed}…"
