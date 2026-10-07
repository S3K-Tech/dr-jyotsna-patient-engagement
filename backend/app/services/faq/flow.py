"""Turn a matched FAQ into WhatsApp messages. The text is copied from the FAQ record."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.services.faq.content import CATEGORY_LABELS, CATEGORY_ORDER, WELCOME_MENU
from app.services.faq.matching import FaqEntry, Match, decide

WELCOME_TEXT = (
    "Hi! Welcome to Dr. Jyotsna Jagtap ENT Hospital & Rhinoplasty Center. 👋\n\n"
    "How can we help you today?"
)
FOLLOW_UP_TEXT = "Would you like to know more?"
NO_MATCH_TEXT = (
    "Thanks for your question. I don't have an answer for that in our FAQ yet.\n\n"
    "Would you like to speak with the clinic team?"
)
HANDOFF_TEXT = (
    "Of course. We've passed your request to the clinic team. "
    "Someone from the team will get back to you."
)
EMERGENCY_TEXT = (
    "If this is an emergency, contact local emergency services or go to the nearest hospital now. "
    "We've also passed your message to the clinic team."
)
OTHER_TEXT = "Here are more questions we can answer."
ASK_ANOTHER = "Ask another question"
TALK_TO_CLINIC = "Talk to the clinic"
TALK_SHORT = "Talk to clinic"
VIEW_FAQS = "View FAQs"

LIST_TITLE_LIMIT = 24
BUTTON_TITLE_LIMIT = 20
DESCRIPTION_LIMIT = 72
SECTION_LIMIT = 24
BODY_LIMIT = 1024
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


def plan_turn(text: str, selection_id: str | None, faqs: list[FaqEntry]) -> TurnPlan:
    match = decide(text, selection_id, faqs)
    by_slug = {faq.slug: faq for faq in faqs if faq.active}
    if match.kind == "faq" and match.faq_slug:
        faq = by_slug.get(match.faq_slug)
        if faq is None:
            return _no_match()
        return TurnPlan(
            parts=[
                OutPart(body=faq.answer.strip()),
                _follow_up(faq, by_slug),
            ],
            auto_resolved=True,
        )
    if match.kind == "menu":
        return TurnPlan(parts=[_welcome(by_slug)])
    if match.kind == "other":
        return TurnPlan(parts=[_other_menu(by_slug)])
    if match.kind == "personal":
        return TurnPlan(
            parts=[OutPart(body=_personal_text(match.topic))],
            set_status="pending_human",
            attention=True,
            attention_reason="medical_question",
            auto_resolved=False,
        )
    if match.kind == "emergency":
        return TurnPlan(
            parts=[OutPart(body=EMERGENCY_TEXT)],
            set_status="pending_human",
            attention=True,
            attention_reason="emergency",
            auto_resolved=False,
        )
    if match.kind == "handoff":
        return TurnPlan(
            parts=[OutPart(body=HANDOFF_TEXT)],
            set_status="pending_human",
            attention=True,
            attention_reason=match.reason or "human_requested",
            auto_resolved=False,
        )
    return _no_match()


def preview_faq(faq: FaqEntry, faqs: list[FaqEntry]) -> list[OutPart]:
    by_slug = {item.slug: item for item in faqs if item.active or item.slug == faq.slug}
    return [OutPart(body=faq.answer.strip()), _follow_up(faq, by_slug)]


def _no_match() -> TurnPlan:
    return TurnPlan(
        parts=[_choice_buttons(NO_MATCH_TEXT, include_view=True)],
        attention=True,
        attention_reason="faq_not_found",
        auto_resolved=False,
    )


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


def _welcome(by_slug: dict[str, FaqEntry]) -> OutPart:
    rows: list[Row] = []
    for slug, label in WELCOME_MENU:
        if slug not in by_slug:
            continue
        faq = by_slug[slug]
        rows.append(
            Row(
                id=f"faq:{slug}",
                title=clip(label, LIST_TITLE_LIMIT),
                description=_description(faq, label),
            )
        )
    rows.append(Row(id="action:other", title="Other question", description="See more saved answers"))
    return OutPart(
        body=WELCOME_TEXT,
        kind="list",
        sections=[Section(title="Topics", rows=rows[:MAX_LIST_ROWS])],
        list_button="Choose a topic",
    )


def _other_menu(by_slug: dict[str, FaqEntry]) -> OutPart:
    welcome_slugs = {slug for slug, _label in WELCOME_MENU}
    sections: list[Section] = []
    remaining = MAX_LIST_ROWS - 1
    for category in CATEGORY_ORDER:
        rows: list[Row] = []
        items = [
            faq
            for faq in by_slug.values()
            if faq.category == category and faq.slug not in welcome_slugs
        ]
        items.sort(key=lambda faq: (faq.display_order, faq.question))
        for faq in items:
            if remaining <= 0:
                break
            label = _option_label(faq)
            rows.append(
                Row(
                    id=f"faq:{faq.slug}",
                    title=clip(label, LIST_TITLE_LIMIT),
                    description=_description(faq, label),
                )
            )
            remaining -= 1
        if rows:
            sections.append(Section(title=clip(CATEGORY_LABELS.get(category, category), SECTION_LIMIT), rows=rows))
        if remaining <= 0:
            break
    talk = Row(id="action:talk", title=clip(TALK_TO_CLINIC, LIST_TITLE_LIMIT), description="Ask the clinic team")
    if not sections:
        return OutPart(
            body="Type your question in your own words, or ask the clinic team to help.",
            kind="buttons",
            sections=[Section(title="Options", rows=[Row(id="action:menu", title=VIEW_FAQS), talk])],
        )
    sections.append(Section(title="Next step", rows=[talk]))
    return OutPart(body=OTHER_TEXT, kind="list", sections=_cap_sections(sections), list_button="More questions")


def _follow_up(faq: FaqEntry, by_slug: dict[str, FaqEntry]) -> OutPart:
    rows: list[Row] = []
    for slug in faq.follow_up_slugs or []:
        related = by_slug.get(slug)
        if related is None or related.slug == faq.slug:
            continue
        label = _option_label(related)
        rows.append(
            Row(
                id=f"faq:{related.slug}",
                title=clip(label, LIST_TITLE_LIMIT),
                description=_description(related, label),
            )
        )
    rows.append(Row(id="action:menu", title=ASK_ANOTHER))
    rows.append(Row(id="action:talk", title=TALK_TO_CLINIC))
    rows = rows[:MAX_LIST_ROWS]
    kind = "buttons" if len(rows) <= 3 and all(len(row.title) <= BUTTON_TITLE_LIMIT for row in rows) else "list"
    if kind == "buttons":
        for row in rows:
            row.title = clip(row.title, BUTTON_TITLE_LIMIT)
    return OutPart(
        body=FOLLOW_UP_TEXT,
        kind=kind,
        sections=[Section(title="More questions", rows=rows)],
        list_button="See options",
    )


def _choice_buttons(body: str, *, include_view: bool) -> OutPart:
    rows = [Row(id="action:talk", title=TALK_SHORT)]
    if include_view:
        rows.append(Row(id="action:menu", title=VIEW_FAQS))
    return OutPart(body=body, kind="buttons", sections=[Section(title="Options", rows=rows)])


def _option_label(faq: FaqEntry) -> str:
    label = (faq.short_label or "").strip() or faq.question
    return " ".join(label.split())


def _description(faq: FaqEntry, label: str) -> str:
    question = " ".join(faq.question.split())
    if question.lower() == label.lower():
        return ""
    return clip(question, DESCRIPTION_LIMIT)


def _cap_sections(sections: list[Section]) -> list[Section]:
    kept: list[Section] = []
    remaining = MAX_LIST_ROWS
    for section in sections:
        if remaining <= 0:
            break
        rows = section.rows[:remaining]
        remaining -= len(rows)
        if rows:
            kept.append(Section(title=section.title, rows=rows))
    return kept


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
