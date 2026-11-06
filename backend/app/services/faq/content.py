"""Starter FAQ copy, version 2.

Every starter is seeded as needing review, so none reaches patients until an
admin approves it. Answers that still contain a clinic confirmation marker
cannot be approved until that marker is removed.
"""

from __future__ import annotations

from dataclasses import dataclass


# Source document IDs whose "Clinic verification required" flag is YES and whose
# saved answer does not contain a [CLINIC TO CONFIRM] or [CLINIC TO APPROVE] marker.
CLINIC_VERIFICATION_REQUIRED: tuple[str, ...] = (
    "procedure_cost",  # FAQ-02 How much does a nose job cost?
    "book_appointment",  # FAQ-03 How can I book an appointment with Dr. Jyotsna?
    "clinic_location",  # FAQ-04 Where is your clinic located?
    "online_consultation",  # FAQ-10 Can I consult the doctor online?
    "child_ent",  # FAQ-35 Do you see children for ENT problems?
    "available_slots",  # FAQ-41 What appointment slots are available?
    "family_member",  # FAQ-46 Can a family member come with me?
    "outstation",  # FAQ-48 I live outside Thane. Can I plan surgery here?
)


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
    summary: str = ""
    read_more: str = ""
    verification_required: bool = False

    def __post_init__(self) -> None:
        if not self.summary and not self.read_more:
            parts = self.answer.split("\n\n")
            if len(parts) == 2 and parts[0].strip() and parts[1].strip():
                object.__setattr__(self, "summary", parts[0].strip())
                object.__setattr__(self, "read_more", parts[1].strip())
        if self.slug in CLINIC_VERIFICATION_REQUIRED:
            object.__setattr__(self, "verification_required", True)


# Drafts that must stay hidden until the clinic replaces the confirmation marker.
CLINIC_APPROVAL_REQUIRED: tuple[str, ...] = (
    "consultation_cost",
    "rhinoplasty_price",
    "surgery_estimate",
    "payment_options",
    "clinic_timings",
    "travel_directions",
)

# Previous starter slugs. Unapproved copies are turned off when the new set is seeded.
RETIRED_STARTER_SLUGS: tuple[str, ...] = (
    "good_candidate",
    "expectations",
    "cosmetic_vs_functional",
    "septorhinoplasty",
    "preservation_rhinoplasty",
    "revision_rhinoplasty",
    "preparation",
    "pain",
    "aftercare",
    "risks",
    "ent_conditions",
    "deviated_septum",
    "nasal_blockage",
    "clinic_contact",
    "doctor_credentials",
)


def _answer(summary: str, detail: str) -> str:
    return f"{summary.strip()}\n\n{detail.strip()}"


STARTER_FAQS: tuple[StarterFaq, ...] = (
    StarterFaq(
        slug="nose_shape",
        category="top_questions",
        question="Can I change the shape of my nose?",
        short_label="Nose shape",
        answer=_answer(
            "Rhinoplasty may improve the shape or proportions of your nose. Dr. Jyotsna can explain what is realistic after examining your nose.",
            "Nose surgery can address concerns such as a bump, crooked shape, width or nasal tip, depending on your anatomy. During consultation, you can explain what you would like to change and what you would prefer to keep. The doctor will examine your nose and discuss achievable options, possible limitations and recovery before any decision.",
        ),
        keywords=("change the shape of my nose", "reshape my nose", "nose shape"),
        display_order=10,
        follow_up_slugs=("what_is_rhinoplasty", "natural_results", "book_appointment"),
    ),
    StarterFaq(
        slug="procedure_cost",
        category="top_questions",
        question="How much does a nose job cost?",
        short_label="Nose job cost",
        answer=_answer(
            "The cost depends on the changes needed and the type of surgery. Our team can explain the next steps and arrange a consultation for a personalised estimate.",
            "There is no single fixed price for every nose job because the work required is different for each patient. Surgery to change appearance, improve breathing or correct an earlier operation can involve different steps and costs. After an examination, the clinic can explain the proposed treatment and provide the applicable estimate. Please ask reception about the current consultation fee before booking.",
        ),
        keywords=("how much does a nose job cost", "nose job cost", "cost of a nose job"),
        display_order=20,
        follow_up_slugs=("consultation_cost", "rhinoplasty_price", "book_appointment"),
    ),
    StarterFaq(
        slug="book_appointment",
        category="top_questions",
        question="How can I book an appointment with Dr. Jyotsna?",
        short_label="Book appointment",
        answer=_answer(
            "Select Book Consultation below and share your details. The reception team can confirm an available appointment slot.",
            "Use the Book Consultation option to share your name, contact number, concern and preferred day. The reception team will check the doctor's schedule and contact you to confirm a suitable slot. A request sent through the bot is not a confirmed appointment until the clinic replies. If your concern is urgent, seek timely medical care rather than waiting for a booking message.",
        ),
        keywords=("book an appointment", "how do i book", "appointment with dr jyotsna", "book consultation"),
        display_order=30,
        follow_up_slugs=("clinic_timings", "consultation_cost", "consultation"),
    ),
    StarterFaq(
        slug="clinic_location",
        category="top_questions",
        question="Where is your clinic located?",
        short_label="Clinic location",
        answer=_answer(
            "Our clinic is listed at 1st Floor, Krishna Tower, above Sanman Hotel, Kapurbawdi, Thane West. Please confirm the location with reception before travelling.",
            "The published location is in Kapurbawdi, Thane West, at Krishna Tower above Sanman Hotel. Please ask reception to verify the current address, entrance and any landmark before you travel. You can also request a map link and the latest clinic timings when confirming your appointment.",
        ),
        keywords=("where is your clinic", "clinic location", "clinic address", "kapurbawdi", "thane west"),
        display_order=40,
        follow_up_slugs=("travel_directions", "clinic_timings", "book_appointment"),
    ),
    StarterFaq(
        slug="breathing_and_shape",
        category="top_questions",
        question="Can a nose operation also improve breathing?",
        short_label="Breathing too",
        answer=_answer(
            "Some nose surgeries can address breathing problems along with appearance. The doctor will examine the cause and advise if surgery may help.",
            "Breathing difficulty may come from several causes, including a bent nasal septum, swollen tissue or allergies. Some people may need medicines or other treatment, while selected cases benefit from surgery. If both appearance and breathing concern you, mention both during consultation so the doctor can assess them together.",
        ),
        keywords=("improve breathing", "nose operation breathing", "breathing and appearance"),
        display_order=50,
        follow_up_slugs=("blocked_nose", "what_is_rhinoplasty", "book_appointment"),
    ),
    StarterFaq(
        slug="surgery_pain",
        category="top_questions",
        question="Is rhinoplasty painful?",
        short_label="Surgery pain",
        answer=_answer(
            "Rhinoplasty is usually done with anaesthesia, so you should not feel pain during the operation. Swelling and discomfort afterward vary, and medicines may help.",
            "Anaesthesia is used during surgery to prevent pain, and the team will explain the plan beforehand. Afterward, you may experience pressure, stuffiness, swelling or some discomfort as the nose heals. Prescribed medicines and careful aftercare can help, but pain levels vary. Contact the surgical team if pain is unexpectedly severe or worsening.",
        ),
        keywords=("is rhinoplasty painful", "pain during rhinoplasty", "does nose surgery hurt"),
        display_order=60,
        follow_up_slugs=("recovery", "post_surgery_care", "surgery_risks"),
    ),
    StarterFaq(
        slug="recovery",
        category="top_questions",
        question="How many days will I need to recover?",
        short_label="Recovery time",
        answer=_answer(
            "Many patients resume light daily activities within about 1–2 weeks, but swelling may last much longer. Your recovery plan depends on the procedure.",
            "Most patients need extra rest during the first week, when swelling, bruising and a blocked-nose feeling may be noticeable. Light routines are often possible after about 1–2 weeks, but strenuous exercise and any risk of bumping the nose may need to be avoided longer. Subtle swelling can take several months to settle, sometimes a year or more for the final appearance. Your surgeon will give you an individual recovery and follow-up plan.",
        ),
        keywords=(
            "how many days will i need to recover",
            "how long does it take to heal after a nose job",
            "recovery time",
            "downtime after rhinoplasty",
        ),
        display_order=70,
        follow_up_slugs=("final_result", "post_surgery_care", "hospital_stay"),
    ),
    StarterFaq(
        slug="before_after",
        category="top_questions",
        question="Can I see before-and-after surgery photos?",
        short_label="Before and after",
        answer=_answer(
            "You can ask the clinic about consented patient examples during consultation. Photos show possibilities, not a guaranteed result for every patient.",
            "Before-and-after photos can help you understand the kinds of changes that may be possible. The clinic can show only patient images for which appropriate permission has been obtained. Lighting, angle and individual anatomy can make results look different, so photos should not be treated as a prediction of your own outcome. Discuss your goals directly with the doctor.",
        ),
        keywords=("before and after", "before-and-after photos", "surgery photos", "patient photos"),
        display_order=80,
        follow_up_slugs=("reel_result", "natural_results", "book_appointment"),
    ),
    StarterFaq(
        slug="doctor_experience",
        category="top_questions",
        question="Is Dr. Jyotsna experienced in rhinoplasty?",
        short_label="Doctor experience",
        answer=_answer(
            "Dr. Jyotsna Jagtap is an ENT surgeon with over 25 years of experience and a special focus on cosmetic and functional nose surgery.",
            "Dr. Jyotsna's published professional information describes ENT experience and a focus on functional and cosmetic nose surgery. For your particular concern, it is reasonable to ask about the proposed technique, risks and expected follow-up. The consultation is also a chance to understand whether your case needs additional tests or specialist input.",
        ),
        keywords=("is dr jyotsna experienced", "doctor experience", "rhinoplasty experience", "years of experience"),
        display_order=90,
        follow_up_slugs=("what_is_rhinoplasty", "consultation", "book_appointment"),
    ),
    StarterFaq(
        slug="online_consultation",
        category="top_questions",
        question="Can I consult the doctor online?",
        short_label="Online consultation",
        answer=_answer(
            "Please share your city and concern. Our reception team can confirm whether an online consultation is available for your case.",
            "Online consultation availability may depend on your concern and the doctor's schedule. A remote discussion may help review your goals, previous reports or next steps, but an in-person examination may still be needed to assess the nose or ears properly. Share your city and concern; reception can confirm the current booking options and fees.",
        ),
        keywords=("consult online", "online consultation", "video consultation", "remote consultation"),
        display_order=100,
        follow_up_slugs=("outstation", "book_appointment", "consultation"),
    ),
    StarterFaq(
        slug="what_is_rhinoplasty",
        category="rhinoplasty",
        question="What exactly is rhinoplasty?",
        short_label="What is rhinoplasty?",
        answer=_answer(
            "Rhinoplasty is surgery to change the shape of the nose and, in some cases, improve breathing. The treatment plan is different for each person.",
            "Rhinoplasty can change features such as the bridge, tip or overall proportions of the nose. When breathing is also a concern, the surgeon may assess structures inside the nose as well. The operation is tailored to your anatomy and goals, and not everyone needs the same technique. A consultation is needed to discuss benefits, risks and realistic expectations.",
        ),
        keywords=(
            "what is rhinoplasty",
            "what exactly is rhinoplasty",
            "tell me about nose surgery",
            "tell me about rhinoplasty",
            "explain rhinoplasty",
        ),
        display_order=10,
        follow_up_slugs=("eligible", "natural_results", "breathing_and_shape"),
    ),
    StarterFaq(
        slug="eligible",
        category="rhinoplasty",
        question="Am I a suitable candidate for nose surgery?",
        short_label="Am I eligible?",
        answer=_answer(
            "Suitability depends on your age, health, nose structure and goals. A medical consultation is needed before any decision.",
            "The doctor will consider whether facial growth is complete, your general health and your reasons for wanting surgery. Any breathing problems, previous injuries or operations also matter. During consultation, you can discuss your goals and learn whether surgery, another treatment or waiting would be more appropriate.",
        ),
        keywords=("suitable candidate", "eligible for nose surgery", "candidate for rhinoplasty"),
        display_order=20,
        follow_up_slugs=("surgery_age", "consultation", "what_is_rhinoplasty"),
    ),
    StarterFaq(
        slug="natural_results",
        category="rhinoplasty",
        question="Will my new nose look natural?",
        short_label="Natural results",
        answer=_answer(
            "The aim is to plan changes that suit your face and needs. The final result varies, and no particular appearance can be guaranteed.",
            "A natural-looking result generally means a shape that fits your facial features and remains balanced with the rest of your face. What is achievable depends on your nose structure, skin and healing. You can describe the changes you want while also discussing what you do not want changed. No surgeon can promise an exact final look.",
        ),
        keywords=("look natural", "natural results", "natural looking nose"),
        display_order=30,
        follow_up_slugs=("reel_result", "final_result", "what_is_rhinoplasty"),
    ),
    StarterFaq(
        slug="closed_scars",
        category="rhinoplasty",
        question="Does closed rhinoplasty leave visible scars?",
        short_label="Closed rhinoplasty",
        answer=_answer(
            "Closed rhinoplasty uses cuts inside the nostrils, so it usually leaves no external incision scar. Not every nose is suitable for this approach.",
            "In a closed rhinoplasty, the incisions are made inside the nostrils, so there is usually no visible external incision line. However, swelling and healing still take time, and the technique cannot address every concern equally well. The doctor will decide whether closed or open surgery is more suitable after examining your nose.",
        ),
        keywords=("visible scars", "closed rhinoplasty scars", "scarless rhinoplasty"),
        display_order=40,
        follow_up_slugs=("open_closed", "what_is_rhinoplasty", "consultation"),
    ),
    StarterFaq(
        slug="open_closed",
        category="rhinoplasty",
        question="What is the difference between open and closed rhinoplasty?",
        short_label="Open or closed",
        answer=_answer(
            "Both reshape the nose. Closed surgery uses internal cuts, while open surgery adds a small cut between the nostrils; the surgeon chooses based on your needs.",
            "Closed rhinoplasty uses cuts inside the nostrils, while an open approach also uses a small incision across the tissue between them. Both can be used to reshape nasal bone and cartilage, but they provide different surgical access. The choice depends on the complexity of correction, prior surgery and the surgeon's assessment, not simply on which sounds better.",
        ),
        keywords=("open and closed rhinoplasty", "difference between open and closed", "open rhinoplasty"),
        display_order=50,
        follow_up_slugs=("closed_scars", "what_is_rhinoplasty", "consultation"),
    ),
    StarterFaq(
        slug="crooked_nose",
        category="rhinoplasty",
        question="Can surgery straighten my crooked nose?",
        short_label="Crooked nose",
        answer=_answer(
            "Rhinoplasty may correct certain crooked or uneven noses. The doctor will examine the bone, cartilage and breathing before suggesting treatment.",
            "A crooked nose may involve the outer bone, cartilage or the internal partition that helps separate the nostrils. Treatment may focus on appearance, breathing or both. The doctor will assess how much correction is feasible and explain that some asymmetry can remain after healing.",
        ),
        keywords=("crooked nose", "straighten my nose", "uneven nose"),
        display_order=60,
        follow_up_slugs=("breathing_and_shape", "revision_surgery", "consultation"),
    ),
    StarterFaq(
        slug="nose_tip",
        category="rhinoplasty",
        question="Can only the tip of my nose be changed?",
        short_label="Nose tip",
        answer=_answer(
            "In some cases, surgery can focus on the nasal tip. The doctor will check whether a limited change or a broader approach is better.",
            "Some patients mainly want to change a drooping, rounded or uneven nasal tip. A tip-focused procedure may be possible, but the tip also needs to look balanced with the rest of the nose. The surgeon will examine the cartilage and skin before recommending the extent of treatment.",
        ),
        keywords=("nose tip", "change only the tip", "tip of my nose"),
        display_order=70,
        follow_up_slugs=("nose_shape", "natural_results", "consultation"),
    ),
    StarterFaq(
        slug="nose_hump",
        category="rhinoplasty",
        question="Can the bump on my nose be reduced?",
        short_label="Nose hump",
        answer=_answer(
            "A hump on the bridge can often be reduced with rhinoplasty. The doctor will discuss the shape that suits your face and what is achievable.",
            "A visible bump can arise from nasal bone, cartilage or both. Reducing it may require reshaping the bridge while keeping the nose structurally supported. The right amount of change depends on your facial profile and breathing needs. The consultation can help set realistic expectations about the final contour.",
        ),
        keywords=("bump on my nose", "nose hump", "reduce the bump", "dorsal hump"),
        display_order=80,
        follow_up_slugs=("nose_shape", "natural_results", "consultation"),
    ),
    StarterFaq(
        slug="wide_nose",
        category="rhinoplasty",
        question="Can rhinoplasty make a wide nose look narrower?",
        short_label="Wide nose",
        answer=_answer(
            "Some nose-width concerns may be improved through surgery. The right method depends on your skin, bone and cartilage structure.",
            "A wide appearance may come from the nasal bridge, tip or nostril base, and each area may need a different approach. Skin thickness and the underlying structure affect what can safely be changed. The goal is to discuss a balanced result rather than promise a particular narrow shape.",
        ),
        keywords=("wide nose", "narrower nose", "nose width"),
        display_order=90,
        follow_up_slugs=("nose_shape", "natural_results", "consultation"),
    ),
    StarterFaq(
        slug="revision_surgery",
        category="rhinoplasty",
        question="Can I correct a nose surgery done earlier?",
        short_label="Revision surgery",
        answer=_answer(
            "Revision rhinoplasty may help with breathing or appearance concerns after a previous operation. These cases can be more complex and need a careful review.",
            "A second operation may be considered if you have persistent breathing problems, changes in shape or concerns about healing after previous surgery. Revision cases can be harder because scar tissue and altered structures may limit options. Bring your earlier surgery notes and photographs if available, and the doctor can explain whether further treatment is advisable.",
        ),
        keywords=(
            "correct a nose surgery done earlier",
            "what happens in a revision nose surgery",
            "revision rhinoplasty",
            "second nose surgery",
        ),
        display_order=100,
        follow_up_slugs=("previous_surgeries", "consultation", "surgery_risks"),
    ),
    StarterFaq(
        slug="surgery_age",
        category="rhinoplasty",
        question="What is the right age for rhinoplasty?",
        short_label="Surgery age",
        answer=_answer(
            "Cosmetic rhinoplasty is generally considered after facial growth is complete. Medical needs and individual circumstances can affect timing.",
            "For cosmetic changes, surgeons generally prefer to wait until the nose and facial bones have largely finished growing. The appropriate timing varies, particularly for teenagers, and a parent or guardian should be involved where relevant. Functional problems or injury-related concerns may require a different assessment. The doctor can advise based on individual circumstances.",
        ),
        keywords=("right age for rhinoplasty", "how old for nose surgery", "age for rhinoplasty"),
        display_order=110,
        follow_up_slugs=("eligible", "consultation", "what_is_rhinoplasty"),
    ),
    StarterFaq(
        slug="hospital_stay",
        category="rhinoplasty",
        question="Will I need to stay in the hospital?",
        short_label="Hospital stay",
        answer=_answer(
            "Some patients go home the same day while others need observation or an overnight stay. The clinic will explain what applies to your procedure.",
            "Whether you leave on the same day depends on the procedure, anaesthesia, your health and how you recover immediately afterward. Some patients require extra monitoring or an overnight stay. Reception can confirm the planned admission process only after the surgical plan is decided. Arrange for an adult to accompany you home if advised.",
        ),
        keywords=("stay in the hospital", "hospital stay", "overnight stay", "go home the same day"),
        display_order=120,
        follow_up_slugs=("recovery", "post_surgery_care", "consultation"),
    ),
    StarterFaq(
        slug="final_result",
        category="rhinoplasty",
        question="When will I see the final shape of my nose?",
        short_label="Final result",
        answer=_answer(
            "You may notice changes after the initial swelling settles, but fine swelling and the final shape can continue improving over many months.",
            "The initial change becomes easier to see after dressings are removed and swelling begins to reduce. The bridge may settle sooner than the nasal tip, where subtle swelling can remain for many months. Healing speed varies between patients, so early photos are not the final result. Keep follow-up appointments so the surgeon can monitor progress.",
        ),
        keywords=("final shape of my nose", "final result", "when will swelling go", "see the final nose"),
        display_order=130,
        follow_up_slugs=("recovery", "before_after", "natural_results"),
    ),
    StarterFaq(
        slug="surgery_risks",
        category="rhinoplasty",
        question="Are there any risks with rhinoplasty?",
        short_label="Surgery risks",
        answer=_answer(
            "All operations have risks, including bleeding, infection, breathing problems or an unsatisfactory result. The doctor will explain your individual risks.",
            "Possible complications include bleeding, infection, breathing changes, asymmetry, poor wound healing and dissatisfaction with the appearance. Anaesthesia also carries risks that your care team will explain. The doctor should review factors specific to your health and the proposed procedure before you consent. Seek immediate medical care for severe breathing difficulty or heavy uncontrolled bleeding.",
        ),
        keywords=("risks with rhinoplasty", "rhinoplasty risks", "complications of nose surgery", "is rhinoplasty safe"),
        display_order=140,
        follow_up_slugs=("urgent_symptoms", "consultation", "recovery"),
    ),
    StarterFaq(
        slug="post_surgery_care",
        category="rhinoplasty",
        question="What precautions are needed after nose surgery?",
        short_label="After surgery",
        answer=_answer(
            "You may need to protect your nose, avoid strenuous activity and attend follow-ups. The exact precautions will be given by your surgical team.",
            "You may be advised to sleep with your head raised, avoid pressure on the nose and follow instructions for cleaning or medication. Heavy exercise, contact sports, nose blowing or wearing certain glasses may need temporary restrictions. The specific rules and their duration depend on your procedure. Contact the clinic about new fever, worsening pain or unexpected bleeding.",
        ),
        keywords=("precautions after nose surgery", "aftercare", "what does aftercare involve", "care after rhinoplasty"),
        display_order=150,
        follow_up_slugs=("recovery", "surgery_pain", "hospital_stay"),
    ),
    StarterFaq(
        slug="blocked_nose",
        category="ent",
        question="My nose is blocked often. Should I see an ENT doctor?",
        short_label="Blocked nose",
        answer=_answer(
            "Frequent blockage can happen for several reasons, including allergies or a bent nasal partition. An ENT examination can identify the likely cause.",
            "A blocked nose can be caused by allergies, infection, swollen nasal tissue or a bent internal partition. If blockage is frequent, affects sleep or mainly occurs on one side, an ENT review can help identify the reason. Treatment may involve medicines, allergy care or another approach based on the findings. Sudden severe breathing trouble needs urgent assessment.",
        ),
        keywords=("nose is blocked often", "blocked nose", "nasal blockage", "stuffy nose", "nasal congestion", "deviated septum"),
        display_order=10,
        follow_up_slugs=("sinusitis", "breathing_and_shape", "book_appointment"),
    ),
    StarterFaq(
        slug="sinusitis",
        category="ent",
        question="How do I know if I have sinusitis?",
        short_label="Sinusitis",
        answer=_answer(
            "Sinus problems may cause congestion, facial pressure and nasal discharge. Symptoms can overlap with other conditions, so an examination is useful.",
            "Sinus symptoms may include congestion, thick nasal discharge, reduced smell and pressure around the cheeks or forehead. Similar symptoms can also occur with colds or allergies, so symptoms alone do not confirm sinusitis. The doctor may examine your nose and decide whether tests are useful. Persistent, recurrent or worsening symptoms deserve assessment.",
        ),
        keywords=("do i have sinusitis", "sinus problem", "sinus symptoms", "facial pressure"),
        display_order=20,
        follow_up_slugs=("sinus_surgery", "blocked_nose", "book_appointment"),
    ),
    StarterFaq(
        slug="sinus_surgery",
        category="ent",
        question="Do all sinus problems need surgery?",
        short_label="Sinus surgery",
        answer=_answer(
            "No. Many sinus conditions improve with medicines and other care. Surgery is considered only when appropriate after evaluation.",
            "Many sinus problems are initially managed with medicines, nasal care or treatment of allergies when appropriate. Surgery may be discussed for selected ongoing or complicated conditions that do not respond to suitable treatment. An ENT examination helps identify what is causing your symptoms. Do not assume you need an operation based only on a scan or social media post.",
        ),
        keywords=("sinus surgery", "do all sinus problems need surgery", "sinus operation"),
        display_order=30,
        follow_up_slugs=("sinusitis", "consultation", "book_appointment"),
    ),
    StarterFaq(
        slug="ear_pain",
        category="ent",
        question="What should I do if I have ear pain?",
        short_label="Ear pain",
        answer=_answer(
            "Ear pain may have several causes. Avoid putting objects or drops into the ear without advice, and arrange an examination if pain persists or is severe.",
            "Ear pain may come from an ear infection, wax, jaw problems or even a throat issue. Avoid inserting cotton buds or putting unprescribed drops into the ear, especially if there is discharge. Arrange an ENT examination if pain continues, and seek urgent care for severe pain with swelling, fever, dizziness or facial weakness.",
        ),
        keywords=("ear pain", "pain in my ear", "earache"),
        display_order=40,
        follow_up_slugs=("ear_discharge", "hearing_loss", "book_appointment"),
    ),
    StarterFaq(
        slug="hearing_loss",
        category="ent",
        question="Can your clinic check reduced hearing?",
        short_label="Hearing loss",
        answer=_answer(
            "An ENT assessment can help find the reason for reduced hearing and whether testing is needed. Sudden hearing loss needs urgent same-day medical assessment.",
            "Hearing can decrease because of wax, infection, middle-ear problems or conditions affecting the inner ear. The doctor may examine your ears and recommend a hearing test when needed. If hearing drops suddenly—particularly in one ear—seek urgent medical evaluation the same day rather than waiting for a routine appointment.",
        ),
        keywords=("reduced hearing", "hearing loss", "hearing test", "sudden hearing loss"),
        display_order=50,
        follow_up_slugs=("ear_pain", "ear_discharge", "book_appointment"),
    ),
    StarterFaq(
        slug="ear_discharge",
        category="ent",
        question="Is discharge from the ear serious?",
        short_label="Ear discharge",
        answer=_answer(
            "Ear discharge can be caused by an infection or other ear problems. Keep the ear dry and arrange medical assessment; severe symptoms need urgent care.",
            "Discharge may be watery, thick or blood-stained and can have different causes, including infection or a damaged eardrum. Keep the ear dry and avoid self-cleaning or inserting drops without medical advice. An ENT doctor can examine the ear and decide on treatment. Seek urgent care if you also have severe pain, dizziness, fever or facial weakness.",
        ),
        keywords=("discharge from the ear", "ear discharge", "fluid from ear"),
        display_order=60,
        follow_up_slugs=("ear_pain", "hearing_loss", "urgent_symptoms"),
    ),
    StarterFaq(
        slug="throat_infection",
        category="ent",
        question="I get repeated throat infections. What should I do?",
        short_label="Throat infections",
        answer=_answer(
            "Repeated throat infections deserve an ENT review to identify triggers and possible treatments. Surgery is not necessary for everyone.",
            "Repeated sore throats may relate to infections, tonsil problems, reflux or other causes. Keep a note of how often episodes occur, whether fever is present and any treatments already tried. An ENT doctor can examine your throat and advise whether further tests or changes in treatment are useful. Difficulty breathing or swallowing saliva needs urgent attention.",
        ),
        keywords=("repeated throat infections", "sore throat often", "throat infection"),
        display_order=70,
        follow_up_slugs=("tonsil_surgery", "book_appointment", "urgent_symptoms"),
    ),
    StarterFaq(
        slug="tonsil_surgery",
        category="ent",
        question="When do tonsils need to be removed?",
        short_label="Tonsil surgery",
        answer=_answer(
            "Tonsil surgery may be considered for repeated severe infections or certain breathing problems. The doctor will review symptoms and treatment history.",
            "Removal of the tonsils is not recommended for every sore throat. It may be considered for frequent, well-documented severe infections or certain sleep-related breathing problems. The doctor will review your history, prior treatment and the possible benefits and risks. A consultation helps determine whether surgery is appropriate.",
        ),
        keywords=("tonsils removed", "tonsil surgery", "tonsillectomy"),
        display_order=80,
        follow_up_slugs=("throat_infection", "snoring", "consultation"),
    ),
    StarterFaq(
        slug="snoring",
        category="ent",
        question="Can an ENT doctor help with snoring?",
        short_label="Snoring",
        answer=_answer(
            "Yes. Snoring may relate to the nose or throat, and sometimes sleep apnoea. Assessment helps decide whether testing or treatment is needed.",
            "Snoring can happen because of nasal blockage, throat anatomy or sleeping position, but sometimes it is linked to obstructive sleep apnoea. Warning signs can include pauses in breathing during sleep, choking awakenings or marked daytime sleepiness. An ENT assessment may lead to further sleep-related testing or treatment. Mention these symptoms when booking.",
        ),
        keywords=("help with snoring", "snoring problem", "sleep apnoea", "sleep apnea"),
        display_order=90,
        follow_up_slugs=("blocked_nose", "tonsil_surgery", "book_appointment"),
    ),
    StarterFaq(
        slug="child_ent",
        category="ent",
        question="Do you see children for ENT problems?",
        short_label="Children ENT",
        answer=_answer(
            "Please share your child’s age and symptoms. Reception can confirm the appropriate appointment and whether the doctor sees that concern.",
            "Children can experience common ENT concerns such as ear pain, repeated infections, nasal blockage and hearing problems. The suitable doctor, appointment type and any age restrictions should be confirmed with reception. Please share the child's age, symptoms and how long they have been present. Serious breathing trouble or unusual drowsiness requires emergency care.",
        ),
        keywords=("see children", "child ent", "pediatric ent", "my child ear"),
        display_order=100,
        follow_up_slugs=("ear_pain", "book_appointment", "urgent_symptoms"),
    ),
    StarterFaq(
        slug="consultation_cost",
        category="pricing",
        question="What is the consultation fee?",
        short_label="Consultation fee",
        answer=_answer(
            "The consultation fee should be confirmed by reception when you book, as rates may change. [CLINIC TO CONFIRM CURRENT FEE]",
            "Consultation charges can differ by appointment type and may be updated by the clinic. Reception should confirm the current fee before your slot is finalized. If any additional tests or procedures are recommended, ask whether they are billed separately. [CLINIC TO CONFIRM CURRENT FEE AND POLICY]",
        ),
        keywords=("consultation fee", "consultation cost", "cost of consultation", "how much is a consultation"),
        display_order=10,
        follow_up_slugs=("procedure_cost", "book_appointment", "consultation"),
    ),
    StarterFaq(
        slug="rhinoplasty_price",
        category="pricing",
        question="Can you share a rhinoplasty price range?",
        short_label="Price range",
        answer=_answer(
            "Costs vary with the type and complexity of surgery, anaesthesia and hospital needs. [CLINIC TO APPROVE PRICE RANGE OR QUOTE POLICY]",
            "The estimate may be affected by whether treatment is cosmetic, functional or a revision operation. Hospital, anaesthesia and test requirements can also change the overall bill. The clinic should provide an approved range or individualized estimate only after assessing your case. [CLINIC TO APPROVE PRICE RANGE OR QUOTE POLICY]",
        ),
        keywords=("rhinoplasty price range", "share a rhinoplasty price", "price range for rhinoplasty"),
        display_order=20,
        follow_up_slugs=("procedure_cost", "surgery_estimate", "consultation_cost"),
    ),
    StarterFaq(
        slug="surgery_estimate",
        category="pricing",
        question="What is included in the surgery estimate?",
        short_label="Surgery estimate",
        answer=_answer(
            "Please request a written estimate showing surgeon, hospital, anaesthesia, tests and follow-up charges, plus possible additional costs. [CLINIC TO CONFIRM]",
            "A written estimate helps you understand which items are included and which may be billed separately. Ask specifically about surgeon and anaesthesia charges, hospital stay, medicines, investigations and follow-up visits. It is also helpful to ask how unforeseen extra treatment would be handled. [CLINIC TO CONFIRM STANDARD ESTIMATE ITEMS]",
        ),
        keywords=("included in the surgery estimate", "what is included in the cost", "surgery estimate"),
        display_order=30,
        follow_up_slugs=("rhinoplasty_price", "payment_options", "procedure_cost"),
    ),
    StarterFaq(
        slug="payment_options",
        category="pricing",
        question="Do you accept UPI, cards or instalments?",
        short_label="Payment options",
        answer=_answer(
            "Payment methods and instalment options must be checked with reception before booking. [CLINIC TO CONFIRM METHODS AND TERMS]",
            "The clinic should confirm available payment methods before you visit or pay a deposit. If instalments, deposits or refunds are offered, request the conditions in writing. Do not send payment to an unverified number or link. [CLINIC TO CONFIRM ACCEPTED METHODS, DEPOSIT AND REFUND TERMS]",
        ),
        keywords=("upi cards or instalments", "payment options", "instalments", "do you accept cards"),
        display_order=40,
        follow_up_slugs=("surgery_estimate", "consultation_cost", "book_appointment"),
    ),
    StarterFaq(
        slug="insurance_cover",
        category="pricing",
        question="Will insurance cover my nose or ENT surgery?",
        short_label="Insurance cover",
        answer=_answer(
            "Insurance may cover some medically necessary procedures, but cosmetic changes are often excluded. Coverage depends on your policy and insurer approval.",
            "Insurance coverage often depends on whether a procedure is medically necessary and what your policy specifically includes. Cosmetic changes are frequently excluded even when breathing-related procedures may qualify. Ask the insurer about pre-authorisation, network rules and required documents. Final approval is determined by the insurer, not by the chatbot.",
        ),
        keywords=("insurance cover", "will insurance cover", "health insurance surgery"),
        display_order=50,
        follow_up_slugs=("procedure_cost", "surgery_estimate", "consultation"),
    ),
    StarterFaq(
        slug="available_slots",
        category="consultation",
        question="What appointment slots are available?",
        short_label="Appointment slots",
        answer=_answer(
            "Share your preferred day and time using Book Consultation below. Our team will check the doctor’s schedule and confirm availability.",
            "Share your preferred date, time window and whether you need an ENT or rhinoplasty consultation. Reception will compare your preference with the doctor's schedule and contact you with an available slot. The appointment is confirmed only after the clinic acknowledges it. For urgent symptoms, do not wait for a routine appointment.",
        ),
        keywords=("appointment slots", "available slots", "what times are available"),
        display_order=10,
        follow_up_slugs=("book_appointment", "clinic_timings", "consultation"),
    ),
    StarterFaq(
        slug="clinic_timings",
        category="consultation",
        question="What are the clinic opening hours?",
        short_label="Clinic timings",
        answer=_answer(
            "Please confirm the latest OPD hours with reception before visiting. [CLINIC TO CONFIRM DAYS, HOURS AND HOLIDAYS]",
            "OPD hours may change on holidays, during operations or because of the doctor's schedule. Reception should provide the latest opening days and hours before you travel. If you are coming from outside Thane, request confirmation again close to your visit. [CLINIC TO CONFIRM CURRENT HOURS AND HOLIDAY POLICY]",
        ),
        keywords=("clinic opening hours", "clinic timings", "clinic hours", "what are your hours"),
        display_order=20,
        follow_up_slugs=("book_appointment", "clinic_location", "travel_directions"),
    ),
    StarterFaq(
        slug="what_to_bring",
        category="consultation",
        question="What should I carry for my appointment?",
        short_label="What to bring",
        answer=_answer(
            "Bring earlier prescriptions, test reports, scans, surgery records and a list of medicines if you have them. Photos of your concern may also help explain your goals.",
            "Bring any earlier prescriptions, reports, scans, allergy information and a list of medicines you currently take. For nose surgery enquiries, previous operation records or photographs may be especially useful. You can also write down your main questions so you remember to ask them. The clinic can advise if anything additional is required.",
        ),
        keywords=("what should i carry", "what to bring", "documents for appointment"),
        display_order=30,
        follow_up_slugs=("consultation", "book_appointment", "previous_surgeries"),
    ),
    StarterFaq(
        slug="consultation",
        category="consultation",
        question="What happens during the first consultation?",
        short_label="First consultation",
        answer=_answer(
            "The doctor usually asks about your concern, examines the relevant area and discusses possible next steps. Tests or follow-up may be advised if needed.",
            "The doctor will first listen to your symptoms or the change you are considering. After an examination, you may be advised about treatment options, expected benefits, limitations and whether tests are needed. A first visit does not mean you must choose surgery. You should feel comfortable asking about recovery, risks and the likely costs.",
        ),
        keywords=("first consultation", "what happens during consultation", "during consultation", "first visit"),
        display_order=40,
        follow_up_slugs=("what_to_bring", "book_appointment", "what_is_rhinoplasty"),
    ),
    StarterFaq(
        slug="travel_directions",
        category="consultation",
        question="How do I reach the clinic?",
        short_label="How to reach",
        answer=_answer(
            "The published address is 1st Floor, Krishna Tower, above Sanman Hotel, Kapurbawdi, Thane West. Confirm the address and directions before visiting.",
            "The published address is Krishna Tower in Kapurbawdi, Thane West, above Sanman Hotel. Before leaving, ask reception for the current map pin, landmark and parking or public-transport advice if available. Confirm your appointment and clinic hours at the same time. [CLINIC TO CONFIRM ADDRESS AND DIRECTIONS]",
        ),
        keywords=("how do i reach the clinic", "directions to the clinic", "how to reach"),
        display_order=50,
        follow_up_slugs=("clinic_location", "clinic_timings", "book_appointment"),
    ),
    StarterFaq(
        slug="family_member",
        category="consultation",
        question="Can a family member come with me?",
        short_label="Family member",
        answer=_answer(
            "You may request to bring a family member for support. Reception can confirm any current visitor limits or consultation-room rules.",
            "A family member can often help you remember information and support decision-making during a consultation. You may ask reception whether someone can accompany you into the consultation room. The clinic may have visitor limits or different rules for examination areas. For a child, a parent or guardian should generally attend.",
        ),
        keywords=("family member come with me", "bring someone", "attendant", "visitor"),
        display_order=60,
        follow_up_slugs=("consultation", "child_ent", "book_appointment"),
    ),
    StarterFaq(
        slug="reel_result",
        category="special",
        question="Can I get the same nose as the person in your Reel?",
        short_label="Reel result",
        answer=_answer(
            "You can share what you like about the result, but every face and nose is different. The doctor can discuss changes that may suit you personally.",
            "A Reel may show a result you like, but your starting nose shape, skin and facial features are unique. You can tell the doctor which features appeal to you rather than request an exact copy. During consultation, the doctor can explain realistic options and any limits. Individual results and healing cannot be guaranteed.",
        ),
        keywords=("same nose as the reel", "instagram reel", "same result as the video"),
        display_order=10,
        follow_up_slugs=("natural_results", "before_after", "consultation"),
    ),
    StarterFaq(
        slug="outstation",
        category="special",
        question="I live outside Thane. Can I plan surgery here?",
        short_label="Outstation patient",
        answer=_answer(
            "Yes, you can enquire from another city. Share where you live so the team can explain consultation, travel and follow-up planning.",
            "Patients travelling from another city may need to plan more than one visit for assessment, surgery and follow-up. Ask whether any preliminary discussion can be done remotely and when in-person examination is necessary. If surgery is advised, the team can explain the likely local stay and review schedule. Do not book travel based on an unconfirmed surgical date.",
        ),
        keywords=("outside thane", "outstation patient", "another city", "plan surgery from another city"),
        display_order=20,
        follow_up_slugs=("online_consultation", "hospital_stay", "book_appointment"),
    ),
    StarterFaq(
        slug="previous_surgeries",
        category="special",
        question="I have had two nose surgeries. Can the doctor help?",
        short_label="Previous surgeries",
        answer=_answer(
            "The doctor can assess complex revision concerns, but treatment depends on the condition of your nose. Please bring previous surgery records if available.",
            "After multiple operations, the nose may have scar tissue or limited remaining cartilage, which can make additional correction more complex. The doctor needs to understand your current breathing or appearance concerns and review previous operation details if available. Further surgery is not always advisable or able to achieve every requested change. A specialist assessment is the next step.",
        ),
        keywords=("two nose surgeries", "previous surgeries", "multiple nose operations", "operated twice"),
        display_order=30,
        follow_up_slugs=("revision_surgery", "what_to_bring", "consultation"),
    ),
    StarterFaq(
        slug="urgent_symptoms",
        category="special",
        question="What if I have severe bleeding or trouble breathing?",
        short_label="Urgent symptoms",
        answer=_answer(
            "Heavy uncontrolled bleeding, serious breathing difficulty or other emergency symptoms need urgent medical help. Please go to the nearest emergency department; do not wait for a chatbot reply.",
            "If you have heavy bleeding that does not stop, major difficulty breathing, fainting or rapidly worsening symptoms, seek emergency care immediately. Call local emergency services or go to the nearest emergency department; do not wait for a WhatsApp reply. The bot cannot diagnose or manage an emergency. A routine consultation can be arranged later if appropriate.",
        ),
        keywords=("severe bleeding", "trouble breathing emergency", "emergency symptoms"),
        display_order=40,
        follow_up_slugs=("surgery_risks", "book_appointment", "ear_pain"),
    ),
    StarterFaq(
        slug="ear_pain_cause",
        category="ear",
        question="Why do I have ear pain?",
        short_label="Why ear pain",
        answer=_answer(
            "Ear pain has several possible causes, including infection, wax, or pain referred from the throat or jaw. Only an examination can tell which applies to you.",
            "Do not put cotton buds, oils, or drops into the ear unless a clinician has advised them. Arrange an ENT review if pain continues. Seek prompt care for severe pain, swelling, fever, dizziness, or weakness of the face.",
        ),
        keywords=("why do i have ear pain", "why does my ear hurt", "cause of ear pain"),
        display_order=10,
        follow_up_slugs=("ear_fullness", "ear_itch_discharge", "book_appointment"),
    ),
    StarterFaq(
        slug="ear_fullness",
        category="ear",
        question="What causes blocked ears or a feeling of fullness?",
        short_label="Blocked ears",
        answer=_answer(
            "A blocked or full feeling can come from wax, a cold, pressure changes, or fluid behind the eardrum. The cause is confirmed by looking in the ear.",
            "Yawning or swallowing sometimes eases pressure after a flight or a cold. If the feeling lasts, comes with hearing change, pain, or discharge, arrange an ENT examination rather than trying to clear the ear yourself.",
        ),
        keywords=("blocked ears or a feeling of fullness", "ear feels full", "ear feels blocked"),
        display_order=20,
        follow_up_slugs=("ear_wax_removal", "ear_pain_cause", "book_appointment"),
    ),
    StarterFaq(
        slug="ear_ringing",
        category="ear",
        question="Why am I experiencing ringing or buzzing in my ears?",
        short_label="Ringing in ears",
        answer=_answer(
            "Ringing or buzzing, often called tinnitus, can accompany hearing change, wax, noise exposure, or other ear conditions. It is a symptom, not a diagnosis.",
            "Note when it started and whether hearing also changed. Avoid very loud sound. An ENT assessment can look for a treatable cause. Sudden ringing with sudden hearing loss needs same-day medical care.",
        ),
        keywords=("ringing or buzzing in my ears", "ringing in the ears", "buzzing in my ear"),
        display_order=30,
        follow_up_slugs=("sudden_hearing_loss", "ear_wax_removal", "book_appointment"),
    ),
    StarterFaq(
        slug="sudden_hearing_loss",
        category="ear",
        question="What should I do if I suddenly experience hearing loss?",
        short_label="Sudden hearing loss",
        answer=_answer(
            "Sudden hearing loss, especially in one ear, needs prompt medical attention the same day. Do not wait for a routine appointment or a reply in this chat.",
            "Contact the clinic immediately or go to urgent care or the nearest hospital. An ENT doctor can examine the ear and advise the next step. Keep the ear dry and do not insert drops or objects while you are on the way.",
        ),
        keywords=("suddenly experience hearing loss", "hearing dropped suddenly", "sudden drop in hearing"),
        display_order=40,
        follow_up_slugs=("ear_ringing", "ear_fullness", "urgent_symptoms"),
    ),
    StarterFaq(
        slug="ear_itch_discharge",
        category="ear",
        question="Why do I have itching or discharge from my ears?",
        short_label="Itch or discharge",
        answer=_answer(
            "Itching or discharge can happen with infection, irritated skin, or wax. The ear needs to be examined before any drops are used.",
            "Keep the ear dry and do not clean inside it with buds or tissue. Arrange an ENT review, sooner if there is pain, fever, hearing change, dizziness, or swelling around the ear.",
        ),
        keywords=("itching or discharge from my ears", "itchy ears with discharge", "ear itching and discharge"),
        display_order=50,
        follow_up_slugs=("ear_pain_cause", "frequent_ear_infection", "book_appointment"),
    ),
    StarterFaq(
        slug="frequent_ear_infection",
        category="ear",
        question="Do I need an ENT consultation for frequent ear infections?",
        short_label="Frequent ear infections",
        answer=_answer(
            "Repeated ear infections are a reason to see an ENT doctor. The visit is to look for a cause, not to decide on surgery from the chat.",
            "Bring a note of how often they occur, any hearing change, and medicines already used. Children with repeated infections should be discussed with the clinic, including the child's age. Fever with a very unwell child needs prompt care.",
        ),
        keywords=("frequent ear infections", "repeated ear infections", "ent consultation for ear infections"),
        display_order=60,
        follow_up_slugs=("ear_itch_discharge", "ear_pain_cause", "book_appointment"),
    ),
    StarterFaq(
        slug="ear_vertigo",
        category="ear",
        question="What causes dizziness or vertigo related to the ears?",
        short_label="Ear dizziness",
        answer=_answer(
            "A spinning feeling can come from the inner ear, but dizziness also has causes outside the ear. An examination is needed to tell them apart.",
            "Mention hearing change, ear fullness, or ringing if they happen with the dizziness. Sudden weakness, chest pain, fainting, trouble speaking, or a severe headache needs emergency care rather than an ENT appointment.",
        ),
        keywords=("dizziness or vertigo related to the ears", "spinning from the ear", "vertigo and the ear"),
        display_order=70,
        follow_up_slugs=("ear_fullness", "ear_ringing", "book_appointment"),
    ),
    StarterFaq(
        slug="ear_wax_removal",
        category="ear",
        question="How is ear wax safely removed?",
        short_label="Ear wax removal",
        answer=_answer(
            "Wax usually moves out of the ear on its own. Do not remove it with cotton buds, hairpins, ear candles, or unprescribed drops.",
            "If wax is blocking hearing or causing discomfort, a clinician can look in the ear and remove it with a method that suits what they see. The clinic can confirm the option available at your visit. Pain, discharge, or sudden hearing loss should be assessed promptly rather than treated as wax at home.",
        ),
        keywords=("how is ear wax safely removed", "safe ear wax removal", "remove ear wax safely"),
        display_order=80,
        follow_up_slugs=("ear_fullness", "sudden_hearing_loss", "book_appointment"),
    ),
    StarterFaq(
        slug="sinus_symptoms",
        category="sinus",
        question="What are the common symptoms of sinusitis?",
        short_label="Sinus symptoms",
        answer=_answer(
            "Sinusitis often causes a blocked nose, thick discharge, and pressure in the cheeks or forehead. These symptoms also overlap with a cold or allergy.",
            "Reduced smell and a feeling of congestion are common. Symptoms alone do not prove a sinus infection. An ENT examination is useful when they are severe, one-sided, or keep returning.",
        ),
        keywords=("common symptoms of sinusitis", "symptoms of sinusitis", "signs of sinusitis"),
        display_order=10,
        follow_up_slugs=("cold_or_sinusitis", "sinus_facial_pain", "book_appointment"),
    ),
    StarterFaq(
        slug="frequent_nasal_block",
        category="sinus",
        question="Why do I frequently have a blocked nose?",
        short_label="Nose blocked often",
        answer=_answer(
            "A nose that blocks often can be related to allergy, swelling inside the nose, infection, or the shape of the nasal partition. The reason is found by examination.",
            "Note whether it is one side or both, and whether it affects sleep. Do not use decongestant sprays for long periods unless a doctor has advised them. Sudden severe trouble breathing needs urgent care.",
        ),
        keywords=("why do i frequently have a blocked nose", "nose blocks again and again", "frequently blocked nose"),
        display_order=20,
        follow_up_slugs=("allergy_blocked_nose", "sinus_symptoms", "book_appointment"),
    ),
    StarterFaq(
        slug="sinus_facial_pain",
        category="sinus",
        question="What causes facial pain or pressure around my forehead and cheeks?",
        short_label="Facial pressure",
        answer=_answer(
            "Pressure around the forehead or cheeks can happen with sinus inflammation, but dental problems, migraine, and other causes feel similar.",
            "An ENT doctor can examine the nose and decide whether the sinuses are involved. Seek prompt care if pain is severe, there is swelling of the eye or forehead, high fever, or vision change.",
        ),
        keywords=("facial pain or pressure around my forehead and cheeks", "pressure in forehead and cheeks", "cheek and forehead pressure"),
        display_order=30,
        follow_up_slugs=("sinus_headache", "sinus_symptoms", "book_appointment"),
    ),
    StarterFaq(
        slug="repeated_sinus_infection",
        category="sinus",
        question="Why do I keep getting sinus infections?",
        short_label="Repeated sinusitis",
        answer=_answer(
            "Sinus symptoms that keep returning can be related to allergy, ongoing inflammation, or a blockage of drainage. Repeated episodes deserve an ENT review.",
            "Bring a note of how often they happen and what treatment you have already used. Surgery is not assumed. Many people are treated with medicines and nasal care after the cause is identified.",
        ),
        keywords=("why do i keep getting sinus infections", "repeated sinus infections", "sinus infections keep coming back"),
        display_order=40,
        follow_up_slugs=("chronic_sinusitis", "sinus_when_to_consult", "book_appointment"),
    ),
    StarterFaq(
        slug="sinus_headache",
        category="sinus",
        question="Can sinusitis cause headaches?",
        short_label="Sinus headaches",
        answer=_answer(
            "Sinus inflammation can cause a pressure-type headache in the forehead or face. Not every headache is from the sinuses.",
            "Migraine and other headaches can feel similar. An examination helps sort this out, especially if headache comes with nasal blockage or thick discharge. A sudden very severe headache, or headache with weakness or vision loss, needs emergency care.",
        ),
        keywords=("can sinusitis cause headaches", "sinus headache", "headache from sinusitis"),
        display_order=50,
        follow_up_slugs=("sinus_facial_pain", "sinus_symptoms", "book_appointment"),
    ),
    StarterFaq(
        slug="cold_or_sinusitis",
        category="sinus",
        question="What is the difference between a cold and sinusitis?",
        short_label="Cold or sinusitis",
        answer=_answer(
            "A cold is a short viral illness. Sinusitis means inflammation of the sinuses, which may follow a cold or have another cause. The chat cannot tell them apart for you.",
            "Colds often settle within about a week. Symptoms that last longer, keep returning, or come with facial pain and thick discharge are a reason to see an ENT doctor. High fever or swelling around the eye needs prompt care.",
        ),
        keywords=("difference between a cold and sinusitis", "cold versus sinusitis", "is it a cold or sinusitis"),
        display_order=60,
        follow_up_slugs=("sinus_symptoms", "sinus_when_to_consult", "book_appointment"),
    ),
    StarterFaq(
        slug="sinus_when_to_consult",
        category="sinus",
        question="When should I consult an ENT specialist for sinus problems?",
        short_label="When to see ENT",
        answer=_answer(
            "See an ENT doctor if sinus symptoms last more than about 10 days, keep returning, or affect sleep, smell, or daily activity.",
            "Also arrange a review for symptoms on one side only, or after several courses of treatment. Swelling around the eye, severe headache, high fever, or trouble breathing should be assessed urgently rather than booked as a routine visit.",
        ),
        keywords=("when should i consult an ent specialist for sinus problems", "when to see an ent for sinus", "ent for sinus problems"),
        display_order=70,
        follow_up_slugs=("chronic_sinusitis", "repeated_sinus_infection", "book_appointment"),
    ),
    StarterFaq(
        slug="chronic_sinusitis",
        category="sinus",
        question="Are there treatment options for chronic sinusitis?",
        short_label="Chronic sinusitis",
        answer=_answer(
            "Chronic sinusitis is often managed first with medicines, nasal rinses, and treatment of allergy when that is part of the problem. The plan depends on examination.",
            "An operation is considered only for selected people after suitable treatment and an ENT assessment. This chat cannot say which option is right for you, or what this clinic would recommend, until a doctor has seen you.",
        ),
        keywords=("treatment options for chronic sinusitis", "chronic sinusitis treatment", "long term sinusitis"),
        display_order=80,
        follow_up_slugs=("sinus_when_to_consult", "sinus_symptoms", "book_appointment"),
    ),
    StarterFaq(
        slug="morning_sneezing",
        category="allergy",
        question="Why do I sneeze repeatedly, especially in the morning?",
        short_label="Morning sneezing",
        answer=_answer(
            "Repeated morning sneezing is often linked to allergy, dust in bedding, or irritated nasal lining. It is not, by itself, a diagnosis.",
            "Note whether it comes with itching, a runny nose, or watery eyes. An ENT or allergy assessment can help if it happens most days. This chat cannot identify the trigger for you.",
        ),
        keywords=("sneeze repeatedly especially in the morning", "morning sneezing", "sneezing every morning"),
        display_order=10,
        follow_up_slugs=("sneeze_runny_nose", "dust_pollen_allergy", "book_appointment"),
    ),
    StarterFaq(
        slug="sneeze_runny_nose",
        category="allergy",
        question="What causes frequent sneezing and a runny nose?",
        short_label="Sneezing and runny",
        answer=_answer(
            "Frequent sneezing with a runny nose is commonly from allergy or a viral cold. Allergy tends to recur in the same settings, while a cold is usually short.",
            "If symptoms last for weeks or return through the year, an ENT review can look for allergic rhinitis or another cause. Fever with facial pain is a reason to be seen sooner.",
        ),
        keywords=("frequent sneezing and a runny nose", "sneezing and runny nose often", "runny nose and sneezing"),
        display_order=20,
        follow_up_slugs=("allergic_rhinitis", "morning_sneezing", "book_appointment"),
    ),
    StarterFaq(
        slug="dust_pollen_allergy",
        category="allergy",
        question="Can dust, pollen or pollution cause nasal allergies?",
        short_label="Dust and pollen",
        answer=_answer(
            "Yes. Dust, pollen, mould, animal dander, and polluted air can trigger nasal allergy in people who are sensitive to them.",
            "Reducing exposure may help, for example by washing bedding in hot water and keeping windows closed on high-pollen days. Which trigger applies to you, and whether testing is useful, should be decided in a consultation.",
        ),
        keywords=("dust pollen or pollution cause nasal allergies", "dust and pollen allergy", "pollution and nasal allergy"),
        display_order=30,
        follow_up_slugs=("allergic_rhinitis", "allergy_treatment", "book_appointment"),
    ),
    StarterFaq(
        slug="allergic_rhinitis",
        category="allergy",
        question="How can I tell if I have allergic rhinitis?",
        short_label="Allergic rhinitis",
        answer=_answer(
            "Allergic rhinitis often causes sneezing, an itchy or runny nose, and itchy watery eyes, especially around dust or pollen. Symptoms can look like a long cold.",
            "A doctor confirms it from your history and an examination, and sometimes with tests. This chat cannot tell you that you have it. Mention how many days a week it affects you when you book.",
        ),
        keywords=("how can i tell if i have allergic rhinitis", "do i have allergic rhinitis", "symptoms of allergic rhinitis"),
        display_order=40,
        follow_up_slugs=("sneeze_runny_nose", "allergy_treatment", "book_appointment"),
    ),
    StarterFaq(
        slug="allergy_blocked_nose",
        category="allergy",
        question="Why does my nose get blocked due to allergies?",
        short_label="Allergy blockage",
        answer=_answer(
            "Allergy can swell the lining of the nose, so one or both sides feel blocked. The swelling may change through the day.",
            "Long-term use of over-the-counter decongestant sprays can itself worsen blockage. Ask a doctor before using them regularly. An ENT review is appropriate when blockage affects sleep or does not settle.",
        ),
        keywords=("nose get blocked due to allergies", "blocked nose from allergy", "allergy makes my nose blocked"),
        display_order=50,
        follow_up_slugs=("allergy_breathing_sleep", "allergic_rhinitis", "book_appointment"),
    ),
    StarterFaq(
        slug="allergy_breathing_sleep",
        category="allergy",
        question="Can allergies cause breathing difficulties or affect sleep?",
        short_label="Allergy and sleep",
        answer=_answer(
            "Nasal allergy can make it hard to breathe through the nose and can disturb sleep. Severe difficulty breathing is not something to manage in this chat.",
            "If you cannot breathe properly, have chest pain, fainting, or swelling of the lips, tongue, or throat, seek emergency care now. For ongoing night-time blockage, an ENT consultation can look for allergy and other causes.",
        ),
        keywords=("allergies cause breathing difficulties or affect sleep", "allergy and sleep", "allergy breathing at night"),
        display_order=60,
        follow_up_slugs=("allergy_blocked_nose", "urgent_symptoms", "book_appointment"),
    ),
    StarterFaq(
        slug="allergy_treatment",
        category="allergy",
        question="What are the treatment options for recurring nasal allergies?",
        short_label="Allergy treatment",
        answer=_answer(
            "Recurring nasal allergy is commonly managed with allergen avoidance and medicines such as nasal sprays or antihistamines prescribed for you. The choice depends on an examination.",
            "This chat cannot recommend a medicine or a procedure. Immunotherapy or surgery is considered only in selected cases after a specialist assessment. The clinic can explain suitable options once you are seen.",
        ),
        keywords=("treatment options for recurring nasal allergies", "treatment for nasal allergy", "recurring nasal allergies"),
        display_order=70,
        follow_up_slugs=("allergy_when_to_consult", "allergic_rhinitis", "book_appointment"),
    ),
    StarterFaq(
        slug="allergy_when_to_consult",
        category="allergy",
        question="When should I consult an ENT specialist for allergies?",
        short_label="Allergy consult",
        answer=_answer(
            "See an ENT doctor if sneezing, a runny nose, or blockage continues for weeks, keeps returning, or disturbs sleep, work, or school.",
            "Also book a review if pharmacy medicines have not helped or you are unsure whether this is allergy. Trouble breathing, swelling of the face or throat, or a severe allergic reaction needs emergency care immediately.",
        ),
        keywords=("when should i consult an ent specialist for allergies", "when to see an ent for allergies", "ent specialist for allergies"),
        display_order=80,
        follow_up_slugs=("allergy_treatment", "allergy_breathing_sleep", "book_appointment"),
    ),
)


CATEGORY_LABELS = {
    "ear": "Ear treatments",
    "sinus": "Sinus treatments",
    "allergy": "Allergy treatments",
    "top_questions": "Top questions",
    "rhinoplasty": "Rhinoplasty",
    "ent": "ENT",
    "pricing": "Pricing",
    "consultation": "Consultation",
    "special": "Special questions",
    "candidacy": "Candidacy",
    "cosmetic_functional": "Shape and breathing",
    "preservation_revision": "Preservation & revision",
    "preparation_recovery": "Recovery and aftercare",
    "costs": "Costs",
    "clinic": "Clinic",
    "appointments": "Appointments",
}

CATEGORY_ORDER = (
    "top_questions",
    "rhinoplasty",
    "ent",
    "pricing",
    "consultation",
    "special",
    "ear",
    "sinus",
    "allergy",
    "candidacy",
    "cosmetic_functional",
    "preservation_revision",
    "preparation_recovery",
    "costs",
    "clinic",
    "appointments",
)
