"""Starter FAQ copy.

These answers are placeholders for the clinic to review. They are general
information only and must not be treated as a diagnosis or a personal plan.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StarterFaq:
    slug: str
    category: str
    question: str
    short_label: str
    answer: str
    keywords: tuple[str, ...]
    display_order: int
    follow_up_slugs: tuple[str, ...]
    active: bool = True


STARTER_FAQS: tuple[StarterFaq, ...] = (
    StarterFaq(
        slug="what_is_rhinoplasty",
        category="rhinoplasty",
        question="What is rhinoplasty?",
        short_label="What is rhinoplasty?",
        answer=(
            "Rhinoplasty is a surgical procedure that can be used to change the shape or structure of the nose. "
            "It may be performed for aesthetic concerns, functional concerns such as breathing difficulties, "
            "or a combination of both."
        ),
        keywords=("rhinoplasty", "nose surgery", "nose job", "what is rhinoplasty"),
        display_order=10,
        follow_up_slugs=("good_candidate", "recovery"),
    ),
    StarterFaq(
        slug="good_candidate",
        category="rhinoplasty",
        question="Who is a good candidate?",
        short_label="Who is a good candidate?",
        answer=(
            "Suitability for rhinoplasty depends on a person's health, nasal structure, and goals. "
            "Those can only be judged during a consultation and an examination. "
            "This is general information, not a decision about any one person."
        ),
        keywords=("good candidate", "who is a good candidate", "candidate for rhinoplasty"),
        display_order=20,
        follow_up_slugs=("consultation", "what_is_rhinoplasty"),
    ),
    StarterFaq(
        slug="why_rhinoplasty",
        category="rhinoplasty",
        question="Why do people consider rhinoplasty?",
        short_label="Why people consider it",
        answer=(
            "People consider rhinoplasty for reasons such as the shape of the nose, breathing concerns, "
            "or a change after an injury. Whether it is appropriate is decided in consultation. "
            "This is general information only."
        ),
        keywords=("why rhinoplasty", "reasons for rhinoplasty", "consider rhinoplasty"),
        display_order=30,
        follow_up_slugs=("good_candidate", "consultation"),
    ),
    StarterFaq(
        slug="consultation",
        category="consultation",
        question="What happens during consultation?",
        short_label="How consultation works",
        answer=(
            "A consultation is a visit to discuss concerns, examine the nose or ENT area, and talk through options. "
            "The surgeon decides what is suitable only after that assessment. "
            "This chat cannot say whether a procedure is right for someone."
        ),
        keywords=("during consultation", "consultation work", "how consultation", "what happens during consultation"),
        display_order=10,
        follow_up_slugs=("book_appointment", "what_is_rhinoplasty"),
    ),
    StarterFaq(
        slug="recovery",
        category="rhinoplasty",
        question="What is recovery like?",
        short_label="What is recovery like?",
        answer=(
            "Recovery after rhinoplasty varies from person to person. Swelling and congestion are commonly discussed "
            "in general terms, and the surgeon explains what to expect after examining you. "
            "This chat cannot predict an individual recovery."
        ),
        keywords=("recovery like", "rhinoplasty recovery", "healing after", "what is recovery"),
        display_order=40,
        follow_up_slugs=("painful", "risks"),
    ),
    StarterFaq(
        slug="painful",
        category="rhinoplasty",
        question="Is rhinoplasty painful?",
        short_label="Is rhinoplasty painful?",
        answer=(
            "Discomfort after rhinoplasty is something the surgeon discusses during consultation, including how it is "
            "usually managed. It is different for each person. This chat cannot say how a procedure would feel for you."
        ),
        keywords=("is rhinoplasty painful", "rhinoplasty hurt", "does rhinoplasty hurt", "pain after rhinoplasty"),
        display_order=50,
        follow_up_slugs=("recovery", "risks"),
    ),
    StarterFaq(
        slug="risks",
        category="rhinoplasty",
        question="What are the risks?",
        short_label="What are the risks?",
        answer=(
            "Every surgery has risks. For rhinoplasty, the surgeon reviews possible risks and complications during "
            "consultation, after an examination. This chat cannot list personal risks or say that a procedure is safe for you."
        ),
        keywords=("risks of rhinoplasty", "rhinoplasty risks", "what are the risks", "complications of rhinoplasty"),
        display_order=60,
        follow_up_slugs=("consultation", "recovery"),
    ),
    StarterFaq(
        slug="ent_conditions",
        category="ent",
        question="What ENT conditions do you treat?",
        short_label="ENT treatments",
        answer=(
            "The clinic provides ear, nose, and throat care, including concerns such as nasal blockage, sinus symptoms, "
            "ear problems, and throat symptoms. A message cannot tell you which condition you have. "
            "A consultation is the right next step for a personal concern."
        ),
        keywords=("ent treatments", "ent treatment", "ear nose throat", "ent conditions", "what do you treat"),
        display_order=10,
        follow_up_slugs=("deviated_septum", "nasal_blockage"),
    ),
    StarterFaq(
        slug="deviated_septum",
        category="ent",
        question="What is a deviated septum?",
        short_label="Deviated septum",
        answer=(
            "A deviated septum means the wall between the nostrils sits more to one side. Some people notice blockage, "
            "and others have no symptoms. Only an examination can tell whether the septum is deviated."
        ),
        keywords=("deviated septum", "what is a deviated septum"),
        display_order=20,
        follow_up_slugs=("nasal_blockage", "ent_conditions"),
    ),
    StarterFaq(
        slug="nasal_blockage",
        category="ent",
        question="What causes nasal blockage?",
        short_label="Nasal blockage",
        answer=(
            "Nasal blockage can have many causes, such as a cold, allergy, swelling, or the shape of the inside of the nose. "
            "This chat cannot tell you the cause. A clinician can examine you and advise."
        ),
        keywords=("nasal blockage", "blocked nose", "nasal congestion", "stuffy nose"),
        display_order=30,
        follow_up_slugs=("deviated_septum", "book_appointment"),
    ),
    StarterFaq(
        slug="book_appointment",
        category="appointments",
        question="How do I book an appointment?",
        short_label="Book an appointment",
        answer=(
            "To request an appointment, reply here with a preferred day and time, or call the clinic. "
            "The team confirms every appointment. This chat cannot reserve a slot on its own."
        ),
        keywords=("book an appointment", "how do i book", "make an appointment", "booking an appointment"),
        display_order=10,
        follow_up_slugs=("clinic_timings", "clinic_contact"),
    ),
    StarterFaq(
        slug="clinic_location",
        category="clinic",
        question="Where is the clinic?",
        short_label="Where is the clinic?",
        answer=(
            "The clinic address still needs to be added to this answer. "
            "Please ask the clinic team and they will share the current address and directions."
        ),
        keywords=("where is the clinic", "clinic address", "clinic location", "directions to the clinic"),
        display_order=10,
        follow_up_slugs=("clinic_timings", "clinic_contact"),
    ),
    StarterFaq(
        slug="clinic_timings",
        category="clinic",
        question="What are the clinic timings?",
        short_label="Clinic timings",
        answer=(
            "Clinic timings still need to be added to this answer. "
            "Please contact the clinic and the team will confirm the current hours."
        ),
        keywords=("clinic timings", "clinic hours", "opening hours", "what are your hours"),
        display_order=20,
        follow_up_slugs=("book_appointment", "clinic_contact"),
    ),
    StarterFaq(
        slug="clinic_contact",
        category="clinic",
        question="How can I contact the clinic?",
        short_label="Contact the clinic",
        answer=(
            "The clinic phone number still needs to be added to this answer. "
            "You can keep chatting here, or ask to speak with the clinic team."
        ),
        keywords=("contact the clinic", "phone number", "how can i contact", "call the clinic"),
        display_order=30,
        follow_up_slugs=("book_appointment", "clinic_location"),
    ),
)


WELCOME_MENU: tuple[tuple[str, str], ...] = (
    ("what_is_rhinoplasty", "What is rhinoplasty?"),
    ("good_candidate", "Who is a good candidate?"),
    ("recovery", "What is recovery like?"),
    ("consultation", "How consultation works"),
    ("ent_conditions", "ENT treatments"),
)


CATEGORY_LABELS = {
    "rhinoplasty": "Rhinoplasty",
    "ent": "ENT",
    "consultation": "Consultation",
    "clinic": "Clinic",
    "appointments": "Appointments",
}

CATEGORY_ORDER = ("rhinoplasty", "ent", "consultation", "clinic", "appointments")
