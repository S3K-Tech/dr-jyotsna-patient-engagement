"""Starter FAQ copy.

Every starter is seeded as needing review, so none reaches patients until an
admin approves it. Answers that depend on clinic-only facts — fees, address,
hours, phone, email, and the doctor's credentials — are left blank on purpose.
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
    needs_review: bool = True


# Blank until the clinic writes and approves the exact text patients should receive.
CLINIC_APPROVAL_REQUIRED: tuple[str, ...] = (
    "clinic_location",
    "clinic_timings",
    "clinic_contact",
    "consultation_cost",
    "procedure_cost",
    "doctor_credentials",
)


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
        keywords=(
            "rhinoplasty",
            "nose surgery",
            "nose job",
            "what is rhinoplasty",
            "tell me about rhinoplasty",
            "explain rhinoplasty",
            "nose reshaping",
        ),
        display_order=10,
        follow_up_slugs=("cosmetic_vs_functional", "good_candidate", "expectations"),
    ),
    StarterFaq(
        slug="good_candidate",
        category="candidacy",
        question="Who is a good candidate?",
        short_label="Who is a good candidate?",
        answer=(
            "Suitability for rhinoplasty depends on a person's health, nasal structure, and goals. "
            "Those can only be judged during a consultation and an examination. "
            "This is general information, not a decision about any one person."
        ),
        keywords=(
            "good candidate",
            "who is a good candidate",
            "candidate for rhinoplasty",
            "who can get rhinoplasty",
            "suitable for rhinoplasty",
            "eligibility for rhinoplasty",
        ),
        display_order=10,
        follow_up_slugs=("expectations", "consultation", "what_is_rhinoplasty"),
    ),
    StarterFaq(
        slug="why_rhinoplasty",
        category="candidacy",
        question="Why do people consider rhinoplasty?",
        short_label="Why people consider it",
        answer=(
            "People consider rhinoplasty for reasons such as the shape of the nose, breathing concerns, "
            "or a change after an injury. Whether it is appropriate is decided in consultation. "
            "This is general information only."
        ),
        keywords=(
            "why rhinoplasty",
            "reasons for rhinoplasty",
            "consider rhinoplasty",
            "why do people get rhinoplasty",
            "reasons for nose surgery",
        ),
        display_order=20,
        follow_up_slugs=("good_candidate", "cosmetic_vs_functional", "consultation"),
    ),
    StarterFaq(
        slug="expectations",
        category="candidacy",
        question="What results can I reasonably expect?",
        short_label="What to expect",
        answer=(
            "Healing and the final appearance vary from person to person. Rhinoplasty does not guarantee a "
            "particular look, and swelling can take time to settle. What is realistic for one nose is discussed "
            "during consultation, after an examination. This chat cannot predict an individual result."
        ),
        keywords=(
            "what to expect",
            "realistic expectations",
            "what results",
            "expected results",
            "will it look natural",
            "final result",
            "how will it look",
        ),
        display_order=30,
        follow_up_slugs=("good_candidate", "recovery", "consultation"),
    ),
    StarterFaq(
        slug="cosmetic_vs_functional",
        category="cosmetic_functional",
        question="What is the difference between cosmetic and functional rhinoplasty?",
        short_label="Cosmetic or functional",
        answer=(
            "Cosmetic rhinoplasty focuses on the shape of the nose. Functional rhinoplasty focuses on breathing "
            "or the internal structure. Some operations address both. Which approach is suitable is decided only "
            "after an examination. This is general information, not a recommendation."
        ),
        keywords=(
            "cosmetic versus functional",
            "cosmetic or functional",
            "cosmetic vs functional",
            "cosmetic and functional",
            "cosmetic and a functional",
            "difference between cosmetic",
            "functional rhinoplasty",
            "cosmetic rhinoplasty",
            "breathing and shape",
        ),
        display_order=10,
        follow_up_slugs=("septorhinoplasty", "preservation_rhinoplasty", "consultation"),
    ),
    StarterFaq(
        slug="septorhinoplasty",
        category="cosmetic_functional",
        question="What is septorhinoplasty?",
        short_label="Septorhinoplasty",
        answer=(
            "Septorhinoplasty is surgery that may address the septum, the wall between the nostrils, together "
            "with the shape of the nose. Whether it is appropriate is decided only after an examination. "
            "This chat cannot say that someone needs it."
        ),
        keywords=(
            "septorhinoplasty",
            "what is septorhinoplasty",
            "septo rhinoplasty",
            "septum and rhinoplasty",
        ),
        display_order=20,
        follow_up_slugs=("deviated_septum", "cosmetic_vs_functional", "consultation"),
    ),
    StarterFaq(
        slug="preservation_rhinoplasty",
        category="preservation_revision",
        question="What is preservation rhinoplasty?",
        short_label="Preservation rhinoplasty",
        answer=(
            "Preservation rhinoplasty describes techniques that aim to keep selected parts of the nose while "
            "changing shape or function. It is not one operation, and it is not suitable for every nose. "
            "A surgeon can say whether it is an option only after an examination. This is general information."
        ),
        keywords=(
            "preservation rhinoplasty",
            "what is preservation",
            "preservation technique",
            "preserve the nose",
            "explain preservation rhinoplasty",
        ),
        display_order=10,
        follow_up_slugs=("revision_rhinoplasty", "cosmetic_vs_functional", "consultation"),
    ),
    StarterFaq(
        slug="revision_rhinoplasty",
        category="preservation_revision",
        question="What is revision rhinoplasty?",
        short_label="Revision rhinoplasty",
        answer=(
            "Revision rhinoplasty means surgery on a nose that has already had an operation. It is often more "
            "complex than a first operation. Timing and suitability depend on an examination of the nose and of "
            "the earlier surgery. This chat cannot say whether revision surgery is appropriate."
        ),
        keywords=(
            "revision rhinoplasty",
            "what is revision",
            "revision surgery",
            "second nose surgery",
            "redo rhinoplasty",
            "previous nose surgery",
            "nose surgery before",
            "had rhinoplasty before",
        ),
        display_order=20,
        follow_up_slugs=("consultation", "risks", "preservation_rhinoplasty"),
    ),
    StarterFaq(
        slug="preparation",
        category="preparation_recovery",
        question="How should I prepare for rhinoplasty?",
        short_label="How to prepare",
        answer=(
            "Preparation is explained during consultation. It can include a health review and the clinic's own "
            "instructions for the days before surgery. Follow only the instructions the clinic gives you. "
            "This chat cannot give a personal preparation plan or tell you which medicines to take or stop."
        ),
        keywords=(
            "prepare for rhinoplasty",
            "how should i prepare",
            "preparation for surgery",
            "before the surgery",
            "before rhinoplasty",
            "what to do before",
        ),
        display_order=10,
        follow_up_slugs=("recovery", "consultation", "aftercare"),
    ),
    StarterFaq(
        slug="recovery",
        category="preparation_recovery",
        question="What is recovery like?",
        short_label="What is recovery like?",
        answer=(
            "Recovery after rhinoplasty varies from person to person. Swelling and congestion are commonly discussed "
            "in general terms, and the surgeon explains what to expect after examining you. "
            "This chat cannot predict an individual recovery."
        ),
        keywords=(
            "recovery like",
            "rhinoplasty recovery",
            "healing after",
            "what is recovery",
            "recovery time",
            "healing time",
            "how long is recovery",
            "how long does recovery",
            "swelling after rhinoplasty",
            "swelling last",
            "how long will swelling",
            "downtime after",
        ),
        display_order=20,
        follow_up_slugs=("aftercare", "painful", "expectations"),
    ),
    StarterFaq(
        slug="painful",
        category="preparation_recovery",
        question="Is rhinoplasty painful?",
        short_label="Is rhinoplasty painful?",
        answer=(
            "Discomfort after rhinoplasty is something the surgeon discusses during consultation, including how it is "
            "usually managed. It is different for each person. This chat cannot say how a procedure would feel for you."
        ),
        keywords=(
            "is rhinoplasty painful",
            "rhinoplasty hurt",
            "does rhinoplasty hurt",
            "pain after rhinoplasty",
            "pain after surgery",
            "does it hurt",
            "is nose surgery painful",
        ),
        display_order=30,
        follow_up_slugs=("recovery", "risks"),
    ),
    StarterFaq(
        slug="aftercare",
        category="preparation_recovery",
        question="What does aftercare involve?",
        short_label="Aftercare",
        answer=(
            "Aftercare instructions come from the surgical team. They can cover how to look after the nose, "
            "limits on activity, and when to come back for review. Follow the written instructions you were given. "
            "This chat cannot replace those instructions or judge how healing is going."
        ),
        keywords=(
            "aftercare",
            "after care",
            "post operative care",
            "post op care",
            "instructions after surgery",
            "care after rhinoplasty",
        ),
        display_order=40,
        follow_up_slugs=("recovery", "risks", "consultation"),
    ),
    StarterFaq(
        slug="risks",
        category="preparation_recovery",
        question="What are the risks?",
        short_label="What are the risks?",
        answer=(
            "Every surgery has risks. For rhinoplasty, the surgeon reviews possible risks and complications during "
            "consultation, after an examination. This chat cannot list personal risks or say that a procedure is safe for you."
        ),
        keywords=(
            "risks of rhinoplasty",
            "rhinoplasty risks",
            "what are the risks",
            "complications of rhinoplasty",
            "side effects of rhinoplasty",
            "is rhinoplasty safe",
        ),
        display_order=50,
        follow_up_slugs=("consultation", "recovery", "revision_rhinoplasty"),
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
        keywords=(
            "during consultation",
            "consultation work",
            "how consultation",
            "what happens during consultation",
            "first visit",
            "what happens at consultation",
        ),
        display_order=10,
        follow_up_slugs=("book_appointment", "consultation_cost", "what_is_rhinoplasty"),
    ),
    StarterFaq(
        slug="consultation_cost",
        category="costs",
        question="What does a consultation cost?",
        short_label="Consultation cost",
        answer="",
        keywords=(
            "consultation cost",
            "consultation fee",
            "cost of consultation",
            "how much is a consultation",
            "consultation price",
        ),
        display_order=10,
        follow_up_slugs=("procedure_cost", "consultation", "book_appointment"),
    ),
    StarterFaq(
        slug="procedure_cost",
        category="costs",
        question="What does rhinoplasty cost?",
        short_label="Procedure cost",
        answer="",
        keywords=(
            "rhinoplasty cost",
            "procedure cost",
            "cost of rhinoplasty",
            "price of rhinoplasty",
            "how much does rhinoplasty cost",
            "nose job cost",
            "surgery fees",
        ),
        display_order=20,
        follow_up_slugs=("consultation_cost", "consultation", "book_appointment"),
    ),
    StarterFaq(
        slug="ent_conditions",
        category="ent",
        question="What ENT conditions do you treat?",
        short_label="ENT treatments",
        answer=(
            "The clinic provides ear, nose, and throat care, including concerns such as nasal blockage, sinus symptoms, "
            "ear and hearing problems, throat symptoms, allergy symptoms, and balance symptoms such as vertigo. "
            "A message cannot tell you which condition you have or which treatment you need. "
            "A consultation is the right next step for a personal concern."
        ),
        keywords=(
            "ent treatments",
            "ent treatment",
            "ear nose throat",
            "ent conditions",
            "what do you treat",
            "sinus symptoms",
            "hearing problem",
            "vertigo",
            "allergy symptoms",
            "throat symptoms",
            "pediatric ent",
        ),
        display_order=10,
        follow_up_slugs=("deviated_septum", "nasal_blockage", "book_appointment"),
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
        keywords=("deviated septum", "what is a deviated septum", "septum deviation"),
        display_order=20,
        follow_up_slugs=("nasal_blockage", "septorhinoplasty", "ent_conditions"),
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
        keywords=(
            "nasal blockage",
            "blocked nose",
            "nasal congestion",
            "stuffy nose",
            "what causes nasal blockage",
            "why is the nose blocked",
        ),
        display_order=30,
        follow_up_slugs=("deviated_septum", "ent_conditions", "book_appointment"),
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
        keywords=(
            "book an appointment",
            "how do i book",
            "make an appointment",
            "booking an appointment",
            "how to book",
            "request an appointment",
            "schedule a visit",
        ),
        display_order=10,
        follow_up_slugs=("clinic_timings", "clinic_contact", "consultation"),
    ),
    StarterFaq(
        slug="clinic_location",
        category="clinic",
        question="Where is the clinic?",
        short_label="Where is the clinic?",
        answer="",
        keywords=("where is the clinic", "clinic address", "clinic location", "directions to the clinic", "where are you located"),
        display_order=10,
        follow_up_slugs=("clinic_timings", "clinic_contact"),
    ),
    StarterFaq(
        slug="clinic_timings",
        category="clinic",
        question="What are the clinic timings?",
        short_label="Clinic timings",
        answer="",
        keywords=("clinic timings", "clinic hours", "opening hours", "what are your hours", "what are the clinic hours"),
        display_order=20,
        follow_up_slugs=("book_appointment", "clinic_contact"),
    ),
    StarterFaq(
        slug="clinic_contact",
        category="clinic",
        question="How can I contact the clinic?",
        short_label="Contact the clinic",
        answer="",
        keywords=("contact the clinic", "phone number", "how can i contact", "call the clinic", "email address"),
        display_order=30,
        follow_up_slugs=("book_appointment", "clinic_location"),
    ),
    StarterFaq(
        slug="doctor_credentials",
        category="clinic",
        question="What are the doctor's qualifications?",
        short_label="Doctor qualifications",
        answer="",
        keywords=(
            "doctor qualifications",
            "doctor's qualifications",
            "credentials",
            "medical registration",
            "how qualified is the doctor",
        ),
        display_order=40,
        follow_up_slugs=("consultation", "clinic_contact"),
    ),
)


CATEGORY_LABELS = {
    "rhinoplasty": "Rhinoplasty",
    "candidacy": "Candidacy",
    "cosmetic_functional": "Shape and breathing",
    "preservation_revision": "Preservation & revision",
    "preparation_recovery": "Recovery and aftercare",
    "costs": "Costs",
    "consultation": "Consultation",
    "ent": "ENT",
    "clinic": "Clinic",
    "appointments": "Appointments",
}

CATEGORY_ORDER = (
    "rhinoplasty",
    "candidacy",
    "cosmetic_functional",
    "preservation_revision",
    "preparation_recovery",
    "costs",
    "consultation",
    "ent",
    "clinic",
    "appointments",
)
