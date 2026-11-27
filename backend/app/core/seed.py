"""Idempotent seed data: admin, communication segments, and placeholder clinic knowledge."""

import logging

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.admin_user import AdminUser
from app.models.enums import AdminRole
from app.models.knowledge import KnowledgeBaseDocument
from app.models.patient import PatientSegment
from app.services.faq.faq_service import seed_faqs

logger = logging.getLogger(__name__)

SEGMENTS = [
    (
        "rhinoplasty_interested",
        "Rhinoplasty interested",
        "People who asked to hear about rhinoplasty education. This is an interest, not a diagnosis.",
    ),
    (
        "general_ent",
        "General ENT",
        "People who asked to receive general ENT education.",
    ),
    (
        "clinic_updates",
        "Clinic updates",
        "People who asked to receive clinic news and schedule updates.",
    ),
]

KNOWLEDGE = [
    (
        "clinic",
        "Clinic information",
        "Dr. Jyotsna Jagtap's ENT Hospital & Rhinoplasty Center provides ENT consultation and rhinoplasty care. "
        "Replace this placeholder with the clinic's published description before go-live. "
        "This assistant shares general information only and does not replace a doctor.",
    ),
    (
        "booking",
        "How to book a consultation",
        "To request a consultation, call the clinic or reply on WhatsApp with a preferred day and time. "
        "The clinic team confirms appointments. This chat does not confirm surgery dates or guarantee a slot. "
        "Replace this placeholder with the clinic's real booking instructions.",
    ),
    (
        "clinic",
        "Clinic location",
        "Location placeholder: add the clinic's published street address, city, and landmarks before go-live. "
        "Do not invent an address.",
    ),
    (
        "clinic",
        "Contact information",
        "Contact placeholder: add the clinic's published phone number and front-desk hours before go-live. "
        "For urgent or worsening symptoms, the patient should contact local emergency services or the clinic directly.",
    ),
    (
        "rhinoplasty",
        "Rhinoplasty",
        "Rhinoplasty is surgery that changes the shape or function of the nose. "
        "The clinic can explain the general idea of a consultation, photography, and planning. "
        "Suitability, technique, and recovery are decided by the surgeon after an examination. "
        "This is not a personal recommendation.",
    ),
    (
        "ent",
        "ENT services",
        "The clinic sees ear, nose, and throat concerns and can arrange a consultation. "
        "Examples of topics the team may discuss in clinic include hearing, nasal blockage, throat discomfort, and allergy. "
        "A message cannot determine the cause of a symptom.",
    ),
    (
        "sinus",
        "Sinus",
        "Sinus symptoms such as congestion or facial pressure have many causes. "
        "The clinic can evaluate them in person. General education may mention that a clinician may examine the nose "
        "and sometimes request imaging. Do not tell a patient what they have or which medicine to take.",
    ),
    (
        "ear",
        "Ear health",
        "Ear concerns such as pain, blockage, or hearing change need an in-person assessment. "
        "The clinic can explain that an ear examination is part of ENT care. "
        "Do not suggest drops, antibiotics, or a diagnosis in chat.",
    ),
    (
        "allergy",
        "Allergy",
        "Nasal allergy can cause sneezing, itching, or a runny nose, and other conditions can look similar. "
        "The clinic can discuss evaluation options during a visit. "
        "Do not recommend a drug, dose, or test result from a chat message.",
    ),
    (
        "vertigo",
        "Vertigo",
        "A spinning sensation can have several causes, some of which need prompt clinical review. "
        "Invite the person to book a consultation. If they describe severe symptoms, sudden weakness, "
        "chest pain, fainting, or trouble speaking, tell them to seek urgent in-person care. "
        "Do not diagnose the cause.",
    ),
    (
        "sleep",
        "Snoring and sleep apnea",
        "Snoring and suspected sleep apnea are assessed with a clinical history and, when appropriate, a sleep study. "
        "The clinic can explain that evaluation is available. "
        "Do not tell someone whether they have sleep apnea or which device or surgery they need.",
    ),
    (
        "aesthetic",
        "Facial aesthetic surgery",
        "Facial aesthetic procedures are discussed only after a consultation and an examination. "
        "The assistant may explain that a visit is required before any procedure is considered. "
        "Do not promise an outcome.",
    ),
]


def seed_database(db: Session) -> None:
    settings = get_settings()
    _seed_admin(db, settings.admin_email, settings.admin_password, settings.admin_name)
    for slug, name, description in SEGMENTS:
        if db.query(PatientSegment).filter(PatientSegment.slug == slug).one_or_none() is None:
            db.add(PatientSegment(slug=slug, name=name, description=description))
    for topic, title, content in KNOWLEDGE:
        exists = (
            db.query(KnowledgeBaseDocument)
            .filter(KnowledgeBaseDocument.topic == topic, KnowledgeBaseDocument.title == title)
            .one_or_none()
        )
        if exists is None:
            db.add(KnowledgeBaseDocument(topic=topic, title=title, content=content, language="en", is_active=True))
    db.commit()
    seed_faqs(db)


def _seed_admin(db: Session, email: str, password: str, full_name: str) -> None:
    if not email or not password:
        logger.info("ADMIN_EMAIL or ADMIN_PASSWORD is empty; no admin user was seeded")
        return
    if db.query(AdminUser).filter(AdminUser.email == email.lower()).one_or_none():
        return
    db.add(
        AdminUser(
            email=email.lower(),
            full_name=full_name,
            password_hash=hash_password(password),
            role=AdminRole.doctor.value,
            is_active=True,
        )
    )
    logger.info("Seeded admin user %s", email.lower())
