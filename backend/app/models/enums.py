from enum import StrEnum


class AdminRole(StrEnum):
    admin = "admin"
    staff = "staff"


class PatientStatus(StrEnum):
    active = "active"
    inactive = "inactive"


class OptInChannel(StrEnum):
    whatsapp = "whatsapp"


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
    rhinoplasty = "rhinoplasty"
    ent = "ent"
    consultation = "consultation"
    clinic = "clinic"
    appointments = "appointments"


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


class ReminderStatus(StrEnum):
    """Local reminder lifecycle. Delivery detail after send comes from Message.status."""

    scheduled = "scheduled"
    sent = "sent"
    failed = "failed"
    not_applicable = "not_applicable"


STATUS_RANK = {
    DeliveryStatus.pending: 0,
    DeliveryStatus.sent: 1,
    DeliveryStatus.delivered: 2,
    DeliveryStatus.read: 3,
    DeliveryStatus.failed: 4,
}
