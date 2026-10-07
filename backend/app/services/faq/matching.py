"""Deterministic FAQ matching. No semantic model and no external API."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal, Protocol


class FaqEntry(Protocol):
    slug: str
    question: str
    keywords: list[str]
    active: bool
    category: str
    display_order: int
    follow_up_slugs: list[str]
    answer: str
    short_label: str
    needs_review: bool


MatchKind = Literal["faq", "menu", "ask", "no_match", "handoff", "personal", "emergency"]

_PLACEHOLDER = re.compile(
    r"(_{3,}|still needs? to be added|\bplaceholder\b|\bTBD\b|\bTODO\b|\[add\b)",
    re.IGNORECASE,
)


def is_placeholder_answer(answer: str | None) -> bool:
    text = (answer or "").strip()
    return not text or _PLACEHOLDER.search(text) is not None


def is_patient_ready(faq: FaqEntry) -> bool:
    """Only active, approved FAQs with a real saved answer may be shown to patients."""
    return bool(faq.active) and not faq.needs_review and not is_placeholder_answer(faq.answer)


def answer_status(faq: FaqEntry) -> str:
    if is_placeholder_answer(faq.answer):
        return "needs_answer"
    if faq.needs_review:
        return "needs_review"
    return "approved"


@dataclass(frozen=True)
class Match:
    kind: MatchKind
    faq_slug: str | None = None
    reason: str | None = None
    topic: str | None = None


_PERSONAL = re.compile(
    r"("
    r"\bdiagnos(e|is|ing)\b|"
    r"\bprescri(be|ption|bing)\b|"
    r"\b(medication|medicine|dosage|dose|antibiotic|tablet)s?\b|"
    r"\bshould i (take|get|have|do)\b|"
    r"\bcan i take\b|"
    r"\bdo i have\b|"
    r"\bdo i need\b|"
    r"\bam i (?:a )?(?:good |suitable |right )?candidate\b|"
    r"\bis it safe for me\b|"
    r"\bfor my (case|nose|septum|condition)\b|"
    r"\bmy (scan|report|symptoms|condition|surgery|nose|septum)\b|"
    r"\bwhat(?:'s| is) wrong with me\b|"
    r"\btreatment plan\b|"
    r"\bwhich (surgery|medicine|treatment) should i\b|"
    r"\bemergency\b"
    r")",
    re.IGNORECASE,
)

_EMERGENCY = re.compile(
    r"("
    r"\bcan(?:not|'t) breathe\b|"
    r"\bcan(?:not|'t) breath\b|"
    r"\bchest pain\b|"
    r"\bunconscious\b|"
    r"\bsevere bleeding\b|"
    r"\bheavy bleeding\b|"
    r"\bsuicidal\b"
    r")",
    re.IGNORECASE,
)

_HUMAN = re.compile(
    r"("
    r"\btalk to\b|"
    r"\bspeak (to|with)\b|"
    r"\breal person\b|"
    r"\bhuman\b|"
    r"\bcall me\b|"
    r"\bmy case\b|"
    r"\bclinic team\b|"
    r"\bsomeone from the team\b"
    r")",
    re.IGNORECASE,
)

_APPOINTMENT = re.compile(
    r"("
    r"\bbook me\b|"
    r"\bschedule me\b|"
    r"\bappointment\b.{0,40}\b(tomorrow|today|tonight|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b|"
    r"\b(tomorrow|today|tonight)\b.{0,40}\b(appointment|come in|visit|see the doctor)\b|"
    r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b"
    r")",
    re.IGNORECASE,
)

_GREETING = re.compile(
    r"^(hi|hii|hello|hey|heya|good morning|good afternoon|good evening|namaste|namaskar|help|menu)[\s!.]*$",
    re.IGNORECASE,
)


def normalize(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    return " ".join(cleaned.split())


def decide(text: str, selection_id: str | None, faqs: list[FaqEntry]) -> Match:
    active = [faq for faq in faqs if is_patient_ready(faq)]
    by_slug = {faq.slug: faq for faq in active}
    selection = (selection_id or "").strip()

    if selection == "action:talk":
        return Match(kind="handoff", reason="human_requested")
    if selection in ("action:menu", "action:other"):
        return Match(kind="menu")
    if selection == "action:ask":
        return Match(kind="ask")
    if selection.startswith("faq:"):
        slug = selection[4:]
        if slug in by_slug:
            return Match(kind="faq", faq_slug=slug)
        return Match(kind="no_match", reason="faq_not_found")

    normalized = normalize(text)
    if not normalized and not selection:
        return Match(kind="menu")

    exact = _exact_faq(text, normalized, active)
    if exact is not None:
        return Match(kind="faq", faq_slug=exact.slug)

    if _EMERGENCY.search(text or ""):
        return Match(kind="emergency", reason="other", topic=_topic(normalized, active))
    if _PERSONAL.search(text or ""):
        return Match(kind="personal", reason="other", topic=_topic(normalized, active))
    if _HUMAN.search(text or ""):
        return Match(kind="handoff", reason="human_requested")
    if _APPOINTMENT.search(text or ""):
        return Match(kind="handoff", reason="appointment_request")

    keyword = _keyword_faq(normalized, active)
    if keyword is not None:
        return Match(kind="faq", faq_slug=keyword.slug)
    if _GREETING.match(normalized):
        return Match(kind="menu")
    return Match(kind="no_match", reason="faq_not_found")


def _exact_faq(raw: str, normalized: str, faqs: list[FaqEntry]) -> FaqEntry | None:
    typed = (raw or "").strip().lower()
    if typed.startswith("faq:"):
        typed = typed[4:].strip()
    slug_form = typed.replace(" ", "_")
    for faq in faqs:
        if typed == faq.slug or slug_form == faq.slug:
            return faq
        if normalized and normalized == normalize(faq.question):
            return faq
    return None


def _keyword_faq(normalized: str, faqs: list[FaqEntry]) -> FaqEntry | None:
    if not normalized:
        return None
    scored: list[tuple[int, int, int, FaqEntry]] = []
    for faq in faqs:
        best = 0
        hits = 0
        for keyword in faq.keywords or []:
            phrase = normalize(str(keyword))
            if len(phrase) < 4:
                continue
            if phrase in normalized:
                hits += 1
                best = max(best, len(phrase))
        question = normalize(faq.question)
        if question and question in normalized:
            hits += 1
            best = max(best, len(question))
        if best >= 4:
            scored.append((best, hits, -faq.display_order, faq))
    if not scored:
        return None
    scored.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    top = scored[0]
    tied = [
        item
        for item in scored[1:]
        if item[0] == top[0] and item[1] == top[1] and item[3].slug != top[3].slug
    ]
    if tied:
        return None
    return top[3]


def _topic(normalized: str, faqs: list[FaqEntry]) -> str | None:
    best_phrase = ""
    for faq in faqs:
        for keyword in faq.keywords or []:
            phrase = normalize(str(keyword))
            if len(phrase) >= 4 and phrase in normalized and len(phrase) > len(best_phrase):
                best_phrase = phrase
    return best_phrase or None
