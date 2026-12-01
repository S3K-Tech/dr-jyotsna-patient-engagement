"""Inbound WhatsApp events: store the raw payload, then update messages and conversations."""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.base import utcnow
from app.models.campaign import Campaign, CampaignRecipient
from app.models.enums import STATUS_RANK, CampaignStatus, DeliveryStatus
from app.models.message import Message
from app.models.webhook_event import WebhookEvent
from app.models.whatsapp_status_update import WhatsAppStatusUpdate
from app.services.campaigns.campaign_service import refresh_campaign_outcome
from app.services.conversations.conversation_service import ConversationService
from app.services.whatsapp.signatures import verify_meta_signature

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WebhookResult:
    """HTTP acknowledgement for one webhook delivery.

    200 means Meta should stop retrying: the event is stored, already handled,
    or permanently invalid. 503 means the event is stored and a transient failure
    can be retried safely.
    """

    status_code: int
    body: dict[str, Any]

_STATUS_MAP = {
    "sent": DeliveryStatus.sent.value,
    "delivered": DeliveryStatus.delivered.value,
    "read": DeliveryStatus.read.value,
    "failed": DeliveryStatus.failed.value,
}


class WhatsAppWebhookService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.conversations = ConversationService(self.settings)

    def signature_is_valid(self, body: bytes, signature_header: str | None) -> bool:
        return verify_meta_signature(body, signature_header, self.settings.whatsapp_app_secret)

    def process(self, db: Session, payload: dict[str, Any]) -> WebhookResult:
        if payload.get("object") not in {None, "whatsapp_business_account"}:
            try:
                self._store(db, "ignored", payload, processed=True, error=None, dedupe=True)
                db.commit()
            except IntegrityError:
                db.rollback()
            return WebhookResult(200, {"ok": True, "ignored": True})

        dedupe_key = _payload_hash(payload)
        event = self._persist_incoming(db, payload, dedupe_key)
        if event.processed:
            logger.info("whatsapp_webhook duplicate=true")
            return WebhookResult(200, {"ok": True, "duplicate": True})
        try:
            message_count = 0
            status_count = 0
            for value in _changes(payload):
                for status in value.get("statuses") or []:
                    if isinstance(status, dict):
                        status_count += 1
                        self._apply_status(db, status)
                contacts = {
                    item.get("wa_id"): (item.get("profile") or {}).get("name")
                    for item in value.get("contacts") or []
                    if isinstance(item, dict)
                }
                for message in value.get("messages") or []:
                    if isinstance(message, dict):
                        message_count += 1
                        self.conversations.ingest_inbound(db, message, contacts)
            logger.info(
                "whatsapp_webhook processed messages=%s statuses=%s",
                message_count,
                status_count,
            )
            event = db.query(WebhookEvent).filter(WebhookEvent.dedupe_key == dedupe_key).one()
            event.processed = True
            event.processing_error = None
            db.commit()
            return WebhookResult(200, {"ok": True})
        except Exception as exc:
            logger.exception("WhatsApp webhook processing failed")
            db.rollback()
            failed = db.query(WebhookEvent).filter(WebhookEvent.dedupe_key == dedupe_key).one_or_none()
            if failed is None:
                failed = self._store(
                    db,
                    "whatsapp",
                    payload,
                    processed=False,
                    error=str(exc)[:500],
                    dedupe_key=dedupe_key,
                )
            failed.processed = False
            failed.processing_error = str(exc)[:500]
            db.commit()
            # The event row is durable. 503 asks Meta to retry; outbound idempotency
            # stops a second copy of a reply that was already accepted or left uncertain.
            return WebhookResult(503, {"ok": False, "retry": True})

    def _persist_incoming(self, db: Session, payload: dict[str, Any], dedupe_key: str) -> WebhookEvent:
        event = db.query(WebhookEvent).filter(WebhookEvent.dedupe_key == dedupe_key).one_or_none()
        if event is not None:
            return event
        event = self._store(db, "whatsapp", payload, processed=False, error=None, dedupe_key=dedupe_key)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            event = db.query(WebhookEvent).filter(WebhookEvent.dedupe_key == dedupe_key).one()
        return event

    def _apply_status(self, db: Session, status: dict[str, Any]) -> None:
        wamid = status.get("id")
        raw_status = str(status.get("status") or "")
        mapped = _STATUS_MAP.get(raw_status)
        if not wamid or not mapped:
            return
        remember_status(db, wamid, mapped, status)
        message = db.query(Message).filter(Message.whatsapp_message_id == wamid).one_or_none()
        if message is None:
            return
        apply_recorded_status(db, message)

    def _store(
        self,
        db: Session,
        event_type: str,
        payload: dict[str, Any],
        *,
        processed: bool,
        error: str | None,
        dedupe: bool = False,
        dedupe_key: str | None = None,
    ) -> WebhookEvent:
        event = WebhookEvent(
            event_type=event_type,
            dedupe_key=dedupe_key if not dedupe else _payload_hash(payload),
            payload=payload,
            processed=processed,
            processing_error=error,
        )
        db.add(event)
        return event


def remember_status(db: Session, wamid: str, mapped: str, status: dict[str, Any]) -> None:
    """Keep the strongest webhook status for this message id."""
    when = _from_unix(status.get("timestamp")) or utcnow()
    error_code, error_message = _status_error(status)
    row = (
        db.query(WhatsAppStatusUpdate)
        .filter(WhatsAppStatusUpdate.whatsapp_message_id == wamid)
        .one_or_none()
    )
    if row is None:
        db.add(
            WhatsAppStatusUpdate(
                whatsapp_message_id=wamid,
                status=mapped,
                occurred_at=when,
                error_code=error_code,
                error_message=error_message,
            )
        )
        db.flush()
        return
    if not _should_advance(row.status, mapped):
        return
    row.status = mapped
    row.occurred_at = when
    row.error_code = error_code
    row.error_message = error_message


def apply_recorded_status(db: Session, message: Message) -> None:
    """Copy a stored webhook onto the message and its campaign recipient.

    Acceptance by the send API is not delivery. Only this path, fed by a webhook,
    may mark a message delivered, read, or failed after acceptance.
    """
    if not message.whatsapp_message_id:
        return
    row = (
        db.query(WhatsAppStatusUpdate)
        .filter(WhatsAppStatusUpdate.whatsapp_message_id == message.whatsapp_message_id)
        .one_or_none()
    )
    if row is None:
        return
    when = row.occurred_at or utcnow()
    advance_delivery(
        message,
        row.status,
        when=when,
        error_code=row.error_code,
        error_message=row.error_message,
    )
    recipient = db.query(CampaignRecipient).filter(CampaignRecipient.message_id == message.id).one_or_none()
    if recipient is None and message.campaign_id:
        recipient = (
            db.query(CampaignRecipient)
            .filter(
                CampaignRecipient.campaign_id == message.campaign_id,
                CampaignRecipient.patient_id == message.patient_id,
            )
            .one_or_none()
        )
    if recipient is None:
        return
    advance_delivery(
        recipient,
        row.status,
        when=when,
        error_code=row.error_code,
        error_message=row.error_message,
    )
    if recipient.message_id is None:
        recipient.message_id = message.id
    _refresh_campaign_if_finished(db, recipient.campaign_id)


def _refresh_campaign_if_finished(db: Session, campaign_id: str) -> None:
    campaign = db.get(Campaign, campaign_id)
    if campaign is None or campaign.status not in {CampaignStatus.sent.value, CampaignStatus.failed.value}:
        return
    db.flush()
    refresh_campaign_outcome(db, campaign)


def advance_delivery(
    row: Any,
    new_status: str,
    *,
    when: datetime,
    error_code: str | None = None,
    error_message: str | None = None,
) -> None:
    current = row.status or DeliveryStatus.pending.value
    if not _should_advance(current, new_status):
        return
    row.status = new_status
    if new_status == DeliveryStatus.failed.value:
        row.failed_at = when
        if error_code is not None and hasattr(row, "error_code"):
            row.error_code = error_code
        if error_message is not None and hasattr(row, "error_message"):
            row.error_message = error_message
        return
    if hasattr(row, "error_code"):
        row.error_code = None
    if hasattr(row, "error_message"):
        row.error_message = None
    if row.sent_at is None and new_status in {
        DeliveryStatus.sent.value,
        DeliveryStatus.delivered.value,
        DeliveryStatus.read.value,
    }:
        row.sent_at = when
    if new_status in {DeliveryStatus.delivered.value, DeliveryStatus.read.value} and row.delivered_at is None:
        row.delivered_at = when
    if new_status == DeliveryStatus.read.value:
        row.read_at = when


def _should_advance(current: str, new: str) -> bool:
    if new == DeliveryStatus.failed.value:
        return current != DeliveryStatus.read.value
    if current == DeliveryStatus.failed.value:
        return False
    try:
        return STATUS_RANK[DeliveryStatus(new)] >= STATUS_RANK[DeliveryStatus(current)]
    except (KeyError, ValueError):
        return False


def _changes(payload: dict[str, Any]):
    for entry in payload.get("entry") or []:
        if not isinstance(entry, dict):
            continue
        for change in entry.get("changes") or []:
            if isinstance(change, dict) and isinstance(change.get("value"), dict):
                yield change["value"]


def _payload_hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _from_unix(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(int(value), tz=UTC)
    except (TypeError, ValueError, OSError):
        return None


def _status_error(status: dict[str, Any]) -> tuple[str | None, str | None]:
    errors = status.get("errors") or []
    if not errors or not isinstance(errors[0], dict):
        return None, None
    error = errors[0]
    code = error.get("code")
    title = str(error.get("title") or error.get("message") or "").strip()
    error_data = error.get("error_data") if isinstance(error.get("error_data"), dict) else {}
    details = str(error_data.get("details") or "").strip()
    parts = [title or "WhatsApp delivery failed"]
    if code is not None:
        parts[0] += f" ({code})"
    if details and details != title:
        parts.append(details)
    return (str(code) if code is not None else None, ": ".join(parts)[:500])
