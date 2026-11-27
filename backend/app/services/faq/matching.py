"""Deterministic FAQ matching. No semantic model and no external API.

Answers are chosen only from saved FAQ rows. Wording variations are folded with
a fixed synonym list and overlap against approved keywords. Nothing is generated.
"""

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


MatchKind = Literal["faq", "menu", "ask", "no_match", "clarify", "handoff", "personal", "emergency"]

_PLACEHOLDER = re.compile(
    r"(_{3,}|still needs? to be added|\bplaceholder\b|\bTBD\b|\bTODO\b|\[add\b|\[CLINIC TO\b)",
    re.IGNORECASE,
)

# Longer phrases first so "nose job" is folded before shorter words.
_CANON: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bnose jobs?\b"), "rhinoplasty"),
    (re.compile(r"\bnose surger(?:y|ies)\b"), "rhinoplasty"),
    (re.compile(r"\bnose operations?\b"), "rhinoplasty"),
    (re.compile(r"\brhinoplasties\b"), "rhinoplasty"),
    (re.compile(r"\bdown time\b"), "recovery"),
    (re.compile(r"\bblocked nose\b"), "nasal blockage"),
    (re.compile(r"\bstuffy nose\b"), "nasal blockage"),
    (re.compile(r"\bnose congestion\b"), "nasal blockage"),
    (re.compile(r"\b(prices|pricing|priced)\b"), "cost"),
    (re.compile(r"\b(fees|fee)\b"), "cost"),
    (re.compile(r"\b(charges|charge)\b"), "cost"),
    (re.compile(r"\bquotations?\b"), "cost"),
    (re.compile(r"\bquote\b"), "cost"),
    (re.compile(r"\bexpensive\b"), "cost"),
    (re.compile(r"\bafford\b"), "cost"),
    (re.compile(r"\b(healing|healed|heals|heal)\b"), "recovery"),
    (re.compile(r"\bdowntime\b"), "recovery"),
    (re.compile(r"\b(hurts|hurt|hurting|painful)\b"), "pain"),
    (re.compile(r"\b(swollen|swellings)\b"), "swelling"),
    (re.compile(r"\bredo\b"), "revision"),
    (re.compile(r"\baesthetic\b"), "cosmetic"),
    (re.compile(r"\bappearance\b"), "cosmetic"),
    (re.compile(r"\bopening hours\b"), "clinic hours"),
    (re.compile(r"\btimings\b"), "clinic hours"),
)

_STOP = {
    "what", "whats", "who", "how", "when", "where", "why", "which", "does", "do", "did",
    "is", "are", "was", "were", "can", "could", "would", "should", "will", "about",
    "tell", "please", "the", "and", "for", "with", "your", "you", "our", "this", "that",
    "from", "into", "after", "before", "during", "have", "has", "had", "get", "got",
    "want", "know", "something", "more", "any", "some", "just", "like", "than", "then",
    "them", "they", "their", "there", "here", "also", "very", "much", "many", "dont",
    "doesnt", "cant", "wont", "its", "long", "take", "takes", "taking", "need", "needs",
    "explain", "difference", "between", "people", "someone", "anyone", "clinic", "doctor",
}


def formatted_answer(faq: FaqEntry) -> str:
    """WhatsApp text. Separate summary and read-more win; otherwise the stored answer is used."""
    summary = (getattr(faq, "summary", None) or "").strip()
    read_more = (getattr(faq, "read_more", None) or "").strip()
    if summary and read_more:
        return f"{summary}\n\n{read_more}"
    if summary or read_more:
        return summary or read_more
    return (getattr(faq, "answer", None) or "").strip()


def is_placeholder_answer(answer: str | None) -> bool:
    text = (answer or "").strip()
    return not text or _PLACEHOLDER.search(text) is not None


def verification_pending(faq: FaqEntry) -> bool:
    return bool(getattr(faq, "verification_required", False)) and not bool(getattr(faq, "verification_resolved", False))


def is_patient_ready(faq: FaqEntry) -> bool:
    """Only active, approved, verified FAQs with a real saved answer may be shown to patients."""
    return (
        bool(faq.active)
        and not faq.needs_review
        and not verification_pending(faq)
        and not is_placeholder_answer(formatted_answer(faq))
    )


def answer_status(faq: FaqEntry) -> str:
    if is_placeholder_answer(formatted_answer(faq)):
        return "needs_answer"
    if faq.needs_review or verification_pending(faq):
        return "needs_review"
    return "approved"


@dataclass(frozen=True)
class Match:
    kind: MatchKind
    faq_slug: str | None = None
    reason: str | None = None
    topic: str | None = None
    candidates: tuple[str, ...] = ()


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
    r"\bis this normal\b|"
    r"\bguarantee\b|"
    r"\bfor my (case|nose|septum|condition)\b|"
    r"\bmy (scan|report|symptoms|condition|surgery|nose|septum|ear|throat|sinus|photo|photos)\b|"
    r"\bwill my (?:nose|face|swelling|recovery|result|breathing)\b|"
    r"\blook at (?:my|this)\b|"
    r"\bwhat(?:'s| is) wrong with me\b|"
    r"\bwhat(?:'s| is) wrong with my\b|"
    r"\btreatment plan\b|"
    r"\bwhich (surgery|medicine|treatment) should i\b|"
    r"\bcan(?:not|'t) hear\b|"
    r"\bemergency\b"
    r")",
    re.IGNORECASE,
)

_EMERGENCY = re.compile(
    r"("
    r"\bcan(?:not|'t) breathe\b|"
    r"\bcan(?:not|'t) breath\b|"
    r"\bstruggling to breathe\b|"
    r"\bgasping\b|"
    r"\bchest pain\b|"
    r"\bunconscious\b|"
    r"\bpassed out\b|"
    r"\bfainted\b|"
    r"\bsevere bleeding\b|"
    r"\bheavy bleeding\b|"
    r"\bbleeding (?:won'?t|will not|does not|doesn'?t) stop\b|"
    r"\bwon'?t stop bleeding\b|"
    r"\bsevere pain\b|"
    r"\bhigh fever\b|"
    r"\bloss of vision\b|"
    r"\bcan(?:not|'t) see\b|"
    r"\bpus\b|"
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
    r"\breceptionist\b|"
    r"\bstaff member\b|"
    r"\bfront desk\b|"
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

_COST = re.compile(
    r"("
    r"\b(cost|costs|price|prices|pricing|fee|fees|charge|charges|expensive|afford|quotation|quote)\b|"
    r"\bhow much (?:is|does|do|are|for|will)\b"
    r")",
    re.IGNORECASE,
)

_CREDENTIALS = re.compile(
    r"("
    r"\bqualifications?\b|"
    r"\bcredentials?\b|"
    r"\bmmc\b|"
    r"\bmedical council\b|"
    r"\bhow (?:experienced|qualified) is\b|"
    r"\bdoctor(?:'s|s)? (?:degree|training|qualification)"
    r")",
    re.IGNORECASE,
)

_CLINIC_DETAIL = re.compile(
    r"("
    r"\bwhere (?:is|are) (?:the |your )?clinic\b|"
    r"\bwhere are you(?: located)?\b|"
    r"\bclinic address\b|"
    r"\bclinic location\b|"
    r"\bdirections to\b|"
    r"\bopening hours\b|"
    r"\bclinic hours\b|"
    r"\bclinic timings\b|"
    r"\bwhat are (?:the |your )?(?:clinic )?(?:hours|timings)\b|"
    r"\bphone number\b|"
    r"\bcontact number\b|"
    r"\bcall the clinic\b|"
    r"\bemail address\b|"
    r"\bhow (?:can|do) i contact\b"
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


def canonical(text: str) -> str:
    value = normalize(text)
    for pattern, replacement in _CANON:
        value = pattern.sub(replacement, value)
    return " ".join(value.split())


def decide(text: str, selection_id: str | None, faqs: list[FaqEntry]) -> Match:
    ready = [faq for faq in faqs if is_patient_ready(faq)]
    by_slug = {faq.slug: faq for faq in ready}
    selection = (selection_id or "").strip()

    if selection == "action:talk":
        return Match(kind="handoff", reason="human_requested")
    if selection in ("action:menu", "action:other"):
        return Match(kind="menu")
    if selection == "action:ask":
        return Match(kind="ask")
    if selection.startswith("menu:"):
        return Match(kind="category", reason=selection)
    if selection.startswith("faq:"):
        slug = selection[4:]
        if slug in by_slug:
            return Match(kind="faq", faq_slug=slug)
        return Match(kind="no_match", reason="faq_not_found")

    raw = text or ""
    normalized = canonical(raw)
    if not normalized and not selection:
        return Match(kind="menu")

    exact = _exact_faq(raw, normalized, ready)
    if exact is not None:
        return Match(kind="faq", faq_slug=exact.slug)

    if _EMERGENCY.search(raw):
        return Match(kind="emergency", reason="emergency", topic=_topic(normalized, ready))
    if _PERSONAL.search(raw):
        return Match(kind="personal", reason="medical_question", topic=_topic(normalized, ready))
    if _HUMAN.search(raw):
        return Match(kind="handoff", reason="human_requested")
    if _APPOINTMENT.search(raw):
        return Match(kind="handoff", reason="appointment_request")

    if _COST.search(raw):
        return _cost_match(raw, normalized, faqs, ready)

    withheld = _withheld_if_stronger(normalized, faqs, ready)
    if withheld is not None:
        return withheld

    ranked = _confident_faq(normalized, ready)
    if ranked is not None:
        return ranked

    if _CREDENTIALS.search(raw):
        return Match(kind="no_match", reason="awaiting_approval", topic="credentials", faq_slug=_slug_if_present(faqs, "doctor_credentials"))
    if _CLINIC_DETAIL.search(raw):
        return Match(
            kind="no_match",
            reason="awaiting_approval",
            topic="clinic",
            faq_slug=_clinic_slug(raw, faqs),
        )

    if _GREETING.match(normalized):
        return Match(kind="menu")

    pending = [faq for faq in faqs if faq.active and not is_patient_ready(faq)]
    pending_hit = _confident_faq(normalized, pending)
    if pending_hit is not None and pending_hit.kind == "faq":
        return Match(kind="no_match", reason="awaiting_approval", topic="unapproved", faq_slug=pending_hit.faq_slug)

    return Match(kind="no_match", reason="faq_not_found")


def _withheld_if_stronger(normalized: str, faqs: list[FaqEntry], ready: list[FaqEntry]) -> Match | None:
    """Don't send a weaker approved FAQ when a closer one is inactive or not yet approved."""
    ranked = _rank(normalized, faqs)
    if not ranked:
        return None
    top_score, _longest, _order, winner = ranked[0]
    if is_patient_ready(winner):
        return None
    ready_ranked = _rank(normalized, ready)
    best_ready = ready_ranked[0][0] if ready_ranked else 0
    if top_score <= best_ready:
        return None
    if not winner.active:
        return Match(kind="no_match", reason="inactive", faq_slug=winner.slug)
    return Match(
        kind="no_match",
        reason="awaiting_approval",
        topic=_withheld_topic(winner),
        faq_slug=winner.slug,
    )


_COST_CATEGORIES = {"costs", "pricing"}
_COST_SLUGS = {
    "consultation_cost",
    "procedure_cost",
    "rhinoplasty_price",
    "surgery_estimate",
    "payment_options",
}


def _is_cost_faq(faq: FaqEntry) -> bool:
    return faq.category in _COST_CATEGORIES or faq.slug in _COST_SLUGS


def _withheld_topic(faq: FaqEntry) -> str:
    if _is_cost_faq(faq):
        return "cost"
    if faq.slug == "doctor_credentials":
        return "credentials"
    if faq.category == "clinic":
        return "clinic"
    return "unapproved"


def _cost_match(raw: str, normalized: str, faqs: list[FaqEntry], ready: list[FaqEntry]) -> Match:
    cost_ready = [faq for faq in ready if _is_cost_faq(faq)]
    hit = _confident_faq(normalized, cost_ready)
    if hit is not None and hit.kind == "faq":
        return hit
    if hit is not None and hit.kind == "clarify":
        return hit
    return Match(
        kind="no_match",
        reason="awaiting_approval",
        topic="cost",
        faq_slug=_cost_slug(raw, faqs),
    )


def _cost_slug(raw: str, faqs: list[FaqEntry]) -> str | None:
    slugs = {faq.slug for faq in faqs}
    text = (raw or "").lower()
    if "consult" in text and "consultation_cost" in slugs:
        return "consultation_cost"
    if re.search(r"price range|rhinoplasty price", text) and "rhinoplasty_price" in slugs:
        return "rhinoplasty_price"
    if "procedure_cost" in slugs and re.search(r"procedure|surgery|operation|rhinoplasty|nose", text):
        return "procedure_cost"
    return None


def _clinic_slug(raw: str, faqs: list[FaqEntry]) -> str | None:
    slugs = {faq.slug for faq in faqs}
    text = (raw or "").lower()
    if re.search(r"hour|timing", text) and "clinic_timings" in slugs:
        return "clinic_timings"
    if re.search(r"phone|contact|email|call", text) and "clinic_contact" in slugs:
        return "clinic_contact"
    if "clinic_location" in slugs:
        return "clinic_location"
    return None


def _slug_if_present(faqs: list[FaqEntry], slug: str) -> str | None:
    return slug if any(faq.slug == slug for faq in faqs) else None


def _exact_faq(raw: str, normalized: str, faqs: list[FaqEntry]) -> FaqEntry | None:
    typed = (raw or "").strip().lower()
    if typed.startswith("faq:"):
        typed = typed[4:].strip()
    slug_form = typed.replace(" ", "_")
    for faq in faqs:
        if typed == faq.slug or slug_form == faq.slug:
            return faq
        if normalized and normalized == canonical(faq.question):
            return faq
    return None


def _confident_faq(normalized: str, faqs: list[FaqEntry]) -> Match | None:
    ranked = _rank(normalized, faqs)
    if not ranked:
        return None
    top_score, top_longest, _order, top = ranked[0]
    if top_longest < 4 and top_score < 24:
        return None
    close: list[str] = []
    for score, _longest, _item_order, faq in ranked[1:]:
        if faq.slug == top.slug:
            continue
        if score >= 24 and score >= top_score * 0.85:
            close.append(faq.slug)
    if close:
        slugs: list[str] = [top.slug]
        for slug in close:
            if slug not in slugs:
                slugs.append(slug)
        return Match(kind="clarify", candidates=tuple(slugs[:3]), reason="ambiguous")
    return Match(kind="faq", faq_slug=top.slug)


def _rank(normalized: str, faqs: list[FaqEntry]) -> list[tuple[int, int, int, FaqEntry]]:
    if not normalized:
        return []
    query_tokens = _content_tokens(normalized)
    prepared: list[tuple[FaqEntry, set[str]]] = []
    document_frequency: dict[str, int] = {}
    for faq in faqs:
        bag: set[str] = set()
        for source in [*(faq.keywords or []), faq.question]:
            bag |= _content_tokens(canonical(str(source)))
        prepared.append((faq, bag))
        for token in bag:
            document_frequency[token] = document_frequency.get(token, 0) + 1

    scored: list[tuple[int, int, int, FaqEntry]] = []
    for faq, bag in prepared:
        phrases: list[str] = []
        for source in [*(faq.keywords or []), faq.question]:
            phrase = canonical(str(source))
            if len(phrase) >= 4 and phrase in normalized:
                phrases.append(phrase)
        overlap = query_tokens & bag
        longest = max((len(phrase) for phrase in phrases), default=0)
        token_score = 0
        distinctive = False
        for token in overlap:
            rare = document_frequency.get(token, 1) == 1
            token_score += len(token) * (3 if rare else 1)
            distinctive = distinctive or rare
        if longest < 4 and token_score < 24 and not distinctive:
            continue
        if longest < 4 and not overlap:
            continue
        phrase_score = sum(len(phrase) for phrase in phrases)
        total = longest * 10 + phrase_score + token_score
        if total <= 0:
            continue
        scored.append((total, longest, -faq.display_order, faq))
    scored.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    return scored


def _content_tokens(text: str) -> set[str]:
    return {token for token in text.split() if len(token) >= 4 and token not in _STOP}


def _topic(normalized: str, faqs: list[FaqEntry]) -> str | None:
    best_phrase = ""
    for faq in faqs:
        for keyword in faq.keywords or []:
            phrase = canonical(str(keyword))
            if len(phrase) >= 4 and phrase in normalized and len(phrase) > len(best_phrase):
                best_phrase = phrase
    return best_phrase or None
