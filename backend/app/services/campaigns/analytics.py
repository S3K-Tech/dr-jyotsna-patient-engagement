from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.campaign import Campaign, CampaignRecipient
from app.models.enums import CampaignStatus, DeliveryStatus, MessageDirection, OptInChannel, PatientSource
from app.models.message import Message
from app.models.patient import Patient, PatientOptIn

_SENT = {DeliveryStatus.sent.value, DeliveryStatus.delivered.value, DeliveryStatus.read.value}
_DELIVERED = {DeliveryStatus.delivered.value, DeliveryStatus.read.value}

DELIVERY_LABELS = {
    DeliveryStatus.pending.value: "Queued",
    DeliveryStatus.sending.value: "Sending",
    DeliveryStatus.sent.value: "Sent · awaiting delivery confirmation",
    DeliveryStatus.delivered.value: "Delivered",
    DeliveryStatus.read.value: "Read",
    DeliveryStatus.failed.value: "Failed",
    DeliveryStatus.uncertain.value: "Unknown · awaiting delivery confirmation",
    DeliveryStatus.skipped.value: "Excluded",
}


def overview(db: Session) -> dict:
    total_patients = (
        db.query(func.count(Patient.id))
        .filter(or_(Patient.source.is_(None), Patient.source != PatientSource.household_contact.value))
        .scalar()
        or 0
    )
    opt_ins = (
        db.query(func.count(PatientOptIn.id))
        .filter(
            PatientOptIn.channel == OptInChannel.whatsapp.value,
            PatientOptIn.opted_in.is_(True),
            PatientOptIn.opted_out_at.is_(None),
        )
        .scalar()
        or 0
    )
    active_campaigns = (
        db.query(func.count(Campaign.id))
        .filter(Campaign.status.in_([CampaignStatus.scheduled.value, CampaignStatus.sending.value]))
        .scalar()
        or 0
    )
    messages_sent = _outbound_count(db, _SENT)
    messages_delivered = _outbound_count(db, _DELIVERED)
    messages_read = _outbound_count(db, {DeliveryStatus.read.value})
    replies = (
        db.query(func.count(Message.id))
        .filter(Message.direction == MessageDirection.inbound.value)
        .scalar()
        or 0
    )
    recent = (
        db.query(Campaign).order_by(Campaign.created_at.desc()).limit(5).all()
    )
    return {
        "total_patients": total_patients,
        "whatsapp_opt_ins": opt_ins,
        "active_campaigns": active_campaigns,
        "messages_sent": messages_sent,
        "messages_delivered": messages_delivered,
        "messages_read": messages_read,
        "replies": replies,
        "delivery_rate": _rate(messages_delivered, messages_sent),
        "read_rate": _rate(messages_read, messages_sent),
        "recent_campaigns": [_campaign_summary(db, campaign) for campaign in recent],
        "campaign_performance": [
            _campaign_summary(db, campaign)
            for campaign in db.query(Campaign).order_by(Campaign.created_at.desc()).limit(20).all()
        ],
    }


def campaign_stats(db: Session, campaign_id: str) -> dict:
    counts = dict(
        db.query(CampaignRecipient.status, func.count(CampaignRecipient.id))
        .filter(CampaignRecipient.campaign_id == campaign_id)
        .group_by(CampaignRecipient.status)
        .all()
    )
    total = sum(counts.values())
    sent = sum(counts.get(status, 0) for status in _SENT)
    delivered = sum(counts.get(status, 0) for status in _DELIVERED)
    read = counts.get(DeliveryStatus.read.value, 0)
    failed = counts.get(DeliveryStatus.failed.value, 0)
    queued = counts.get(DeliveryStatus.pending.value, 0)
    sending = counts.get(DeliveryStatus.sending.value, 0)
    # Accepted by Meta and still waiting for a delivered or read webhook.
    awaiting_delivery = counts.get(DeliveryStatus.sent.value, 0)
    unknown = counts.get(DeliveryStatus.uncertain.value, 0)
    pending = queued
    excluded = counts.get(DeliveryStatus.skipped.value, 0)
    replies = (
        db.query(func.count(Message.id))
        .filter(Message.campaign_id == campaign_id, Message.direction == MessageDirection.inbound.value)
        .scalar()
        or 0
    )
    recipients = (
        db.query(CampaignRecipient, Patient.name, Message.whatsapp_message_id)
        .join(Patient, Patient.id == CampaignRecipient.patient_id)
        .outerjoin(Message, Message.id == CampaignRecipient.message_id)
        .filter(CampaignRecipient.campaign_id == campaign_id)
        .order_by(Patient.name.asc(), CampaignRecipient.id.asc())
        .all()
    )
    return {
        "total_recipients": total,
        "sent": sent,
        "queued": queued,
        "sending": sending,
        "awaiting_delivery": awaiting_delivery,
        "delivered": delivered,
        "read": read,
        "failed": failed,
        "unknown": unknown,
        "pending": pending,
        "excluded": excluded,
        "replies": replies,
        "delivery_rate": _rate(delivered, sent),
        "read_rate": _rate(read, sent),
        "recipients": [
            {
                "patient_id": recipient.patient_id,
                "patient_name": name or "Patient",
                "status": recipient.status,
                "status_label": DELIVERY_LABELS.get(recipient.status, recipient.status),
                "has_whatsapp_message_id": bool(wamid),
                "error_message": recipient.error_message,
                "sent_at": recipient.sent_at,
                "delivered_at": recipient.delivered_at,
                "read_at": recipient.read_at,
                "failed_at": recipient.failed_at,
            }
            for recipient, name, wamid in recipients
        ],
    }


def _campaign_summary(db: Session, campaign: Campaign) -> dict:
    stats = campaign_stats(db, campaign.id)
    return {
        "id": campaign.id,
        "name": campaign.name,
        "status": campaign.status,
        "audience_type": campaign.audience_type,
        "scheduled_at": campaign.scheduled_at,
        "created_at": campaign.created_at,
        **stats,
    }


def _outbound_count(db: Session, statuses: set[str]) -> int:
    return (
        db.query(func.count(Message.id))
        .filter(Message.direction == MessageDirection.outbound.value, Message.status.in_(statuses))
        .scalar()
        or 0
    )


def _rate(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return round(numerator / denominator, 4)
