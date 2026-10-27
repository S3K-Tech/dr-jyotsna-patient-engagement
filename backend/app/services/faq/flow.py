"""Turn a matched FAQ into WhatsApp messages. The text is copied from the FAQ record."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.services.faq.content import CATEGORY_LABELS, CATEGORY_ORDER
from app.services.faq.matching import FaqEntry, Match, decide, formatted_answer, is_patient_ready

WELCOME_TEXT = (
    "Hi! Welcome to Dr. Jyotsna Jagtap ENT Hospital & Rhinoplasty Center. 👋\n\n"
    "How can we help you today?"
)
LIST_INTRO = "Here are some questions we can help with."
MENU_TEXT = "Here are the questions we can help with. You can also type your question."
CONTINUED_TEXT = "More questions we can help with:"
ACTIONS_TEXT = "Can't find your question?"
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
LIST_BUTTON = "View questions"
UNMATCHED_TEXT = (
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
SECTION_LIMIT = 24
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


def _turn(match: Match, parts: list[OutPart], **kwargs) -> TurnPlan:
    return TurnPlan(
        parts=parts,
        match_kind=match.kind,
        matched_slug=match.faq_slug,
        match_reason=match.reason,
        answer_intended=match.kind == "faq" and bool(match.faq_slug),
        **kwargs,
    )


def plan_turn(text: str, selection_id: str | None, faqs: list[FaqEntry]) -> TurnPlan:
    match = decide(text, selection_id, faqs)
    ready = patient_ready(faqs)
    by_slug = {faq.slug: faq for faq in ready}
    if match.kind == "faq" and match.faq_slug:
        faq = by_slug.get(match.faq_slug)
        if faq is None:
            return _turn(Match(kind="menu"), welcome_parts(ready))
        return _turn(
            match,
            [
                OutPart(body=formatted_answer(faq)),
                _follow_up(faq, by_slug),
            ],
            auto_resolved=True,
        )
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
        return _turn(
            match,
            [OutPart(body=HANDOFF_TEXT)],
            set_status="pending_human",
            attention=True,
            attention_reason=match.reason or "human_requested",
            auto_resolved=False,
        )
    if match.kind == "no_match" and match.reason == "awaiting_approval":
        return _turn(match, _awaiting_parts(match.topic, ready))
    if match.kind == "no_match" and not (selection_id or "").strip():
        return _turn(match, welcome_parts(ready, greet=False, intro=UNMATCHED_TEXT))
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


def welcome_parts(ready: list[FaqEntry], *, greet: bool = True, intro: str | None = None) -> list[OutPart]:
    """Every patient-ready FAQ in one list, split only where WhatsApp's 10-row limit forces it."""
    if intro is None:
        intro = f"{WELCOME_TEXT}\n\n{LIST_INTRO}" if greet else MENU_TEXT
    actions = [
        Row(id="action:ask", title=ASK_ANOTHER),
        Row(id="action:talk", title=TALK_TO_CLINIC),
    ]
    rows_by_category = _rows_by_category(ready)
    total = sum(len(rows) for _label, rows in rows_by_category)
    if total == 0:
        if intro is None:
            body = f"{WELCOME_TEXT}\n\n{NO_FAQS_TEXT}" if greet else NO_FAQS_TEXT
        else:
            body = f"{intro}\n\n{NO_FAQS_TEXT}"
        return [OutPart(body=body, kind="buttons", sections=[Section(title="Options", rows=actions)])]

    if total + len(actions) <= MAX_LIST_ROWS:
        sections = [Section(title=label, rows=rows) for label, rows in rows_by_category]
        sections.append(Section(title="Next step", rows=actions))
        return [OutPart(body=intro, kind="list", sections=sections, list_button=LIST_BUTTON)]

    parts: list[OutPart] = []
    current: list[Section] = []
    room = MAX_LIST_ROWS
    for label, rows in rows_by_category:
        pending = list(rows)
        while pending:
            if room == 0:
                parts.append(_list_part(intro if not parts else CONTINUED_TEXT, current))
                current, room = [], MAX_LIST_ROWS
            take = pending[:room]
            pending = pending[room:]
            current.append(Section(title=label, rows=take))
            room -= len(take)
    if current and room >= len(actions):
        current.append(Section(title="Next step", rows=actions))
        parts.append(_list_part(intro if not parts else CONTINUED_TEXT, current))
        return parts
    if current:
        parts.append(_list_part(intro if not parts else CONTINUED_TEXT, current))
    parts.append(OutPart(body=ACTIONS_TEXT, kind="buttons", sections=[Section(title="Options", rows=actions)]))
    return parts


def _list_part(body: str, sections: list[Section]) -> OutPart:
    return OutPart(body=body, kind="list", sections=sections, list_button=LIST_BUTTON)


def _clarify_parts(slugs: tuple[str, ...], by_slug: dict[str, FaqEntry], ready: list[FaqEntry]) -> list[OutPart]:
    rows = [_faq_row(by_slug[slug]) for slug in slugs if slug in by_slug]
    if not rows:
        return welcome_parts(ready, greet=False, intro=UNMATCHED_TEXT)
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


def _rows_by_category(ready: list[FaqEntry]) -> list[tuple[str, list[Row]]]:
    order = {category: index for index, category in enumerate(CATEGORY_ORDER)}
    ordered = sorted(
        ready,
        key=lambda faq: (order.get(faq.category, len(order)), faq.category, faq.display_order, faq.question),
    )
    grouped: list[tuple[str, list[Row]]] = []
    for faq in ordered:
        label = clip(CATEGORY_LABELS.get(faq.category, faq.category.title()), SECTION_LIMIT)
        if not grouped or grouped[-1][0] != label:
            grouped.append((label, []))
        grouped[-1][1].append(_faq_row(faq))
    return grouped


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
    rows = rows[: MAX_LIST_ROWS - 2]
    rows.append(Row(id="action:menu", title=ASK_ANOTHER))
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
