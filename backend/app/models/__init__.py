"""Import every model so Alembic and create_all see the full metadata."""

from app.models.admin_user import AdminUser
from app.models.appointment import Appointment
from app.models.appointment_feedback import AppointmentFeedback
from app.models.appointment_notification import AppointmentNotification
from app.models.appointment_reminder import AppointmentReminder
from app.models.appointment_schedule import AppointmentTypeSetting, ScheduleBlock, ScheduleGuard
from app.models.audit import AuditLog
from app.models.base import Base
from app.models.campaign import Campaign, CampaignRecipient
from app.models.content import Content
from app.models.consultation_request import ConsultationRequest
from app.models.conversation import Conversation, ConversationMessage
from app.models.faq import Faq
from app.models.faq_reply_log import FaqReplyLog
from app.models.knowledge import KnowledgeBaseDocument
from app.models.message import Message
from app.models.patient import (
    Patient,
    PatientConsentEvent,
    PatientOptIn,
    PatientSegment,
    PatientSegmentMembership,
)
from app.models.patient_import import PatientImportBatch, PatientImportRow
from app.models.webhook_event import WebhookEvent
from app.models.whatsapp import WhatsAppTemplate
from app.models.whatsapp_status_update import WhatsAppStatusUpdate

__all__ = [
    "AdminUser",
    "Appointment",
    "AppointmentFeedback",
    "AppointmentNotification",
    "AppointmentReminder",
    "AppointmentTypeSetting",
    "ScheduleBlock",
    "ScheduleGuard",
    "AuditLog",
    "Base",
    "Campaign",
    "CampaignRecipient",
    "ConsultationRequest",
    "Content",
    "Conversation",
    "ConversationMessage",
    "Faq",
    "FaqReplyLog",
    "KnowledgeBaseDocument",
    "Message",
    "Patient",
    "PatientConsentEvent",
    "PatientImportBatch",
    "PatientImportRow",
    "PatientOptIn",
    "PatientSegment",
    "PatientSegmentMembership",
    "WebhookEvent",
    "WhatsAppStatusUpdate",
    "WhatsAppTemplate",
]
