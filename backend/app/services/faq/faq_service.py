"""Create, edit, and seed the clinic's saved FAQ answers."""

from __future__ import annotations

import re

from sqlalchemy.orm import Session

from app.models.faq import Faq
from app.services.faq.content import RETIRED_STARTER_SLUGS, STARTER_FAQS
from app.services.faq.matching import formatted_answer, is_placeholder_answer, verification_pending


class FaqError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def list_faqs(db: Session) -> list[Faq]:
    return db.query(Faq).order_by(Faq.category.asc(), Faq.display_order.asc(), Faq.question.asc()).all()


def get_faq(db: Session, faq_id: str) -> Faq | None:
    return db.get(Faq, faq_id)


def create_faq(db: Session, data: dict) -> Faq:
    slug = _unique_slug(db, data["question"])
    follow_ups = _clean_follow_ups(db, data.get("follow_up_slugs") or [], slug)
    summary, read_more, answer = _sections(data, "")
    approved = data.get("approved")
    if approved is None:
        approved = not is_placeholder_answer(answer)
    if approved and data.get("verification_required"):
        raise FaqError("Clinic verification is still required before this answer can be approved.")
    _check_approvable(answer, approved)
    faq = Faq(
        slug=slug,
        category=data["category"],
        question=data["question"].strip(),
        short_label=_short_label(data.get("short_label") or "", data["question"]),
        summary=summary,
        read_more=read_more,
        answer=answer,
        verification_required=bool(data.get("verification_required", False)),
        verification_resolved=False,
        keywords=_keywords(data.get("keywords") or []),
        display_order=int(data.get("display_order") or 0),
        active=bool(data.get("active", True)),
        follow_up_slugs=follow_ups,
        needs_review=not approved,
    )
    db.add(faq)
    db.commit()
    db.refresh(faq)
    return faq


def update_faq(db: Session, faq: Faq, data: dict) -> Faq:
    if "category" in data and data["category"] is not None:
        faq.category = data["category"]
    if "question" in data and data["question"] is not None:
        faq.question = data["question"].strip()
    if "short_label" in data and data["short_label"] is not None:
        faq.short_label = _short_label(data["short_label"], faq.question)
    if any(key in data and data[key] is not None for key in ("summary", "read_more", "answer")):
        summary, read_more, answer = _sections(data, faq)
        faq.summary = summary
        faq.read_more = read_more
        faq.answer = answer
    if "keywords" in data and data["keywords"] is not None:
        faq.keywords = _keywords(data["keywords"])
    if "display_order" in data and data["display_order"] is not None:
        faq.display_order = int(data["display_order"])
    if "active" in data and data["active"] is not None:
        faq.active = bool(data["active"])
    if "follow_up_slugs" in data and data["follow_up_slugs"] is not None:
        faq.follow_up_slugs = _clean_follow_ups(db, data["follow_up_slugs"], faq.slug)
    pending_before = verification_pending(faq)
    if data.get("verification_resolved") is not None:
        faq.verification_resolved = bool(data["verification_resolved"])
        if faq.verification_resolved:
            faq.needs_review = True
    if data.get("approved") is True and pending_before:
        raise FaqError("Clinic verification is still required before this answer can be approved.")
    if data.get("approved") is not None:
        _check_approvable(formatted_answer(faq), bool(data["approved"]))
        faq.needs_review = not data["approved"]
    if is_placeholder_answer(formatted_answer(faq)) or verification_pending(faq):
        faq.needs_review = True
    db.commit()
    db.refresh(faq)
    return faq


def delete_faq(db: Session, faq: Faq) -> None:
    slug = faq.slug
    others = db.query(Faq).filter(Faq.id != faq.id).all()
    for other in others:
        current = list(other.follow_up_slugs or [])
        if slug in current:
            other.follow_up_slugs = [item for item in current if item != slug]
    db.delete(faq)
    db.commit()


def reorder_faqs(db: Session, ids: list[str]) -> list[Faq]:
    rows = db.query(Faq).filter(Faq.id.in_(ids)).all()
    by_id = {row.id: row for row in rows}
    missing = [faq_id for faq_id in ids if faq_id not in by_id]
    if missing:
        raise FaqError("One of those questions could not be found.", 404)
    for index, faq_id in enumerate(ids):
        by_id[faq_id].display_order = (index + 1) * 10
    db.commit()
    return list_faqs(db)


def seed_faqs(db: Session) -> None:
    for starter in STARTER_FAQS:
        existing = db.query(Faq).filter(Faq.slug == starter.slug).one_or_none()
        if existing is not None:
            _refresh_unedited_starter(existing, starter)
            continue
        db.add(
            Faq(
                slug=starter.slug,
                category=starter.category,
                question=starter.question,
                short_label=starter.short_label,
                summary=starter.summary,
                read_more=starter.read_more,
                answer=starter.answer,
                verification_required=starter.verification_required,
                verification_resolved=False,
                keywords=list(starter.keywords),
                display_order=starter.display_order,
                active=starter.active,
                follow_up_slugs=list(starter.follow_up_slugs),
                needs_review=starter.needs_review or is_placeholder_answer(starter.answer),
            )
        )
    current = {starter.slug for starter in STARTER_FAQS}
    for row in db.query(Faq).all():
        if row.slug in current or row.slug not in RETIRED_STARTER_SLUGS:
            continue
        if row.needs_review:
            row.active = False
    db.commit()


def backfill_faq_sections(connection) -> None:
    """Copy summary and read-more only when the stored answer still equals the starter text.

    Edited answers are left unchanged. Verification-required slugs get the flag
    without changing their approval state or their text.
    """
    from sqlalchemy.orm import Session

    db = Session(bind=connection)
    by_slug = {starter.slug: starter for starter in STARTER_FAQS}
    for row in db.query(Faq).all():
        starter = by_slug.get(row.slug)
        if starter is None:
            continue
        if (row.answer or "").strip() == starter.answer.strip():
            row.summary = starter.summary
            row.read_more = starter.read_more
        if starter.verification_required:
            row.verification_required = True
    db.flush()


def _sections(data: dict, current) -> tuple[str, str, str]:
    """Keep summary and read-more when the request sends them. Never split a legacy answer."""
    if current == "":
        summary = (data.get("summary") or "").strip()
        read_more = (data.get("read_more") or "").strip()
        legacy = (data.get("answer") or "").strip()
    else:
        summary = (data["summary"] if data.get("summary") is not None else current.summary or "").strip()
        read_more = (data["read_more"] if data.get("read_more") is not None else current.read_more or "").strip()
        legacy = (data["answer"] if data.get("answer") is not None else current.answer or "").strip()
        if "summary" not in data and "read_more" not in data and data.get("answer") is not None:
            return "", "", legacy
    if summary or read_more:
        return summary, read_more, formatted_answer(_SectionText(summary, read_more, legacy))
    return summary, read_more, legacy


class _SectionText:
    def __init__(self, summary: str, read_more: str, answer: str) -> None:
        self.summary = summary
        self.read_more = read_more
        self.answer = answer


def _check_approvable(answer: str, approved: bool) -> None:
    if approved and is_placeholder_answer(answer):
        raise FaqError("Write the full answer before approving it for patients.")


def _unique_slug(db: Session, question: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", question.lower()).strip("_")[:56] or "faq"
    slug = base
    number = 2
    while db.query(Faq.id).filter(Faq.slug == slug).first() is not None:
        slug = f"{base}_{number}"
        number += 1
    return slug[:64]


def _short_label(label: str, question: str) -> str:
    typed = " ".join((label or "").split())
    if typed:
        if len(typed) > 24:
            raise FaqError("The short button name must be 24 characters or fewer.")
        return typed
    question_text = " ".join(question.split())
    if len(question_text) <= 24:
        return question_text
    return f"{question_text[:23].rstrip()}…"


def _keywords(values: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for value in values:
        phrase = " ".join(str(value).split())
        key = phrase.lower()
        if len(key) < 3 or key in seen:
            continue
        seen.add(key)
        cleaned.append(phrase)
    return cleaned[:40]


def _refresh_unedited_starter(existing: Faq, starter) -> None:
    """Update starter wording only while the clinic has not edited or approved the row."""
    if not existing.needs_review:
        return
    if existing.question.strip() != starter.question.strip():
        return
    draft = existing.answer.strip()
    if draft and draft != starter.answer.strip():
        return
    existing.category = starter.category
    existing.short_label = starter.short_label
    existing.summary = starter.summary
    existing.read_more = starter.read_more
    existing.answer = starter.answer
    existing.verification_required = starter.verification_required
    existing.keywords = list(starter.keywords)
    existing.display_order = starter.display_order
    existing.follow_up_slugs = list(starter.follow_up_slugs)
    existing.active = starter.active
    existing.needs_review = True


def _clean_follow_ups(db: Session, slugs: list[str], own_slug: str) -> list[str]:
    wanted = []
    seen: set[str] = set()
    for slug in slugs:
        cleaned = str(slug).strip()
        if not cleaned or cleaned == own_slug or cleaned in seen:
            continue
        seen.add(cleaned)
        wanted.append(cleaned)
    if not wanted:
        return []
    found = {row.slug for row in db.query(Faq.slug).filter(Faq.slug.in_(wanted)).all()}
    missing = [slug for slug in wanted if slug not in found]
    if missing:
        raise FaqError("Choose related questions from the saved list.")
    return wanted
