from enum import StrEnum


class AdminRole(StrEnum):
    admin = "admin"
    staff = "staff"


class PatientStatus(StrEnum):
    active = "active"
    inactive = "inactive"


class OptInChannel(StrEnum):
    whatsapp = "whatsapp"


class PatientSource(StrEnum):
    manual = "manual"
    whatsapp = "whatsapp"
    import_ = "import"
    household_contact = "household_contact"


class ConsentEventType(StrEnum):
    """Append-only consent history entries. PatientOptIn holds the current state."""

    opt_in = "opt_in"
    opt_out = "opt_out"
    historical_opt_in = "historical_opt_in"
    historical_opt_out = "historical_opt_out"
    historical_opt_in_not_applied = "historical_opt_in_not_applied"
    import_rolled_back = "import_rolled_back"


class ImportStatus(StrEnum):
    uploaded = "uploaded"
    validated = "validated"
    committing = "committing"
    committed = "committed"
    failed = "failed"
    discarded = "discarded"
    rolled_back = "rolled_back"


class ImportClassification(StrEnum):
    new = "new"
    safe_update = "safe_update"
    conflict = "conflict"
    invalid = "invalid"


class ImportRowResult(StrEnum):
    pending = "pending"
    created = "created"
    updated = "updated"
    unchanged = "unchanged"
    skipped = "skipped"
    rolled_back = "rolled_back"
    preserved = "preserved"


class ConsentAction(StrEnum):
    grant = "grant"
    withdraw = "withdraw"
    review = "review"


class AudienceType(StrEnum):
    """Communication preferences. These are not medical-condition segments."""

    all_opted_in = "all_opted_in"
    rhinoplasty_interested = "rhinoplasty_interested"
    general_ent = "general_ent"
    clinic_updates = "clinic_updates"


class ContentCategory(StrEnum):
    rhinoplasty = "rhinoplasty"
    ent_education = "ent_education"
    sinus = "sinus"
    ear_health = "ear_health"
    allergy = "allergy"
    vertigo = "vertigo"
    snoring_sleep_apnea = "snoring_sleep_apnea"
    facial_aesthetic = "facial_aesthetic"
    clinic_updates = "clinic_updates"


class MediaType(StrEnum):
    text = "text"
    image = "image"
    video = "video"
    flyer = "flyer"


class CampaignType(StrEnum):
    """Broadcast kinds only. Appointment reminders belong to an individual patient workflow."""

    educational = "educational"
    clinic_update = "clinic_update"
    marketing = "marketing"


class CampaignStatus(StrEnum):
    draft = "draft"
    scheduled = "scheduled"
    sending = "sending"
    sent = "sent"
    failed = "failed"
    cancelled = "cancelled"


class DeliveryStatus(StrEnum):
    pending = "pending"
    sent = "sent"
    delivered = "delivered"
    read = "read"
    failed = "failed"


class MessageDirection(StrEnum):
    outbound = "outbound"
    inbound = "inbound"


class MessageType(StrEnum):
    template = "template"
    text = "text"
    image = "image"
    video = "video"
    interactive = "interactive"
    document = "document"
    unknown = "unknown"


class ConversationStatus(StrEnum):
    open = "open"
    pending_human = "pending_human"
    resolved = "resolved"


class AttentionReason(StrEnum):
    human_requested = "human_requested"
    faq_not_found = "faq_not_found"
    appointment_request = "appointment_request"
    medical_question = "medical_question"
    emergency = "emergency"
    other = "other"


class FaqCategory(StrEnum):
    top_questions = "top_questions"
    rhinoplasty = "rhinoplasty"
    ent = "ent"
    pricing = "pricing"
    consultation = "consultation"
    special = "special"
    candidacy = "candidacy"
    cosmetic_functional = "cosmetic_functional"
    preservation_revision = "preservation_revision"
    preparation_recovery = "preparation_recovery"
    costs = "costs"
    clinic = "clinic"
    appointments = "appointments"
    ear = "ear"
    sinus = "sinus"
    allergy = "allergy"


class MessageSender(StrEnum):
    patient = "patient"
    ai = "ai"
    admin = "admin"
    system = "system"


class TemplateStatus(StrEnum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    paused = "paused"
    unknown = "unknown"


class AppointmentType(StrEnum):
    ent_consultation = "ent_consultation"
    rhinoplasty_consultation = "rhinoplasty_consultation"
    follow_up = "follow_up"
    other = "other"


class AppointmentStatus(StrEnum):
    scheduled = "scheduled"
    confirmed = "confirmed"
    rescheduled = "rescheduled"
    cancelled = "cancelled"
    completed = "completed"
    no_show = "no_show"


class ReminderWindow(StrEnum):
    """How far before the visit the WhatsApp utility reminder is due."""

    hours_24 = "24h"
    hours_2 = "2h"


class ConsultationSource(StrEnum):
    """Where the enquiry was recorded. This is not a message channel consent flag."""

    staff = "staff"
    whatsapp = "whatsapp"
    website = "website"


class ConsultationStatus(StrEnum):
    """Review state for a consultation request. Booking a visit is a separate appointment."""

    new = "new"
    contacted = "contacted"
    scheduled = "scheduled"
    declined = "declined"
    withdrawn = "withdrawn"


class ReminderStatus(StrEnum):
    """Local reminder lifecycle. Delivery detail after send comes from Message.status."""

    scheduled = "scheduled"
    sent = "sent"
    failed = "failed"
    not_applicable = "not_applicable"
    suppressed = "suppressed"


STATUS_RANK = {
    DeliveryStatus.pending: 0,
    DeliveryStatus.sent: 1,
    DeliveryStatus.delivered: 2,
    DeliveryStatus.read: 3,
    DeliveryStatus.failed: 4,
}
