"""Conversation inbox and the path from an inbound WhatsApp message to a reply.

AI is secondary. Marketing opt-in is never inferred from an inbound message
unless the patient sends an explicit opt-in keyword.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings, get_settings
from app.models.base import utcnow
from app.models.conversation import Conversation, ConversationMessage
from app.models.enums import (
    ConversationStatus,
    DeliveryStatus,
    MessageDirection,
    MessageSender,
    MessageType,
    PatientStatus,
)
from app.models.message import Message
from app.models.patient import Patient
from app.services.ai.gemini_ai_service import HANDOFF_REPLY, AINotConfigured, GeminiAIService
from app.services.audit import write_audit
from app.services.patients.patient_service import (
    get_patient_by_phone,
    keyword_action,
    record_opt_in,
    record_opt_out,
)
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError, MetaWhatsAppService
from app.services.whatsapp.phone import normalize_phone

logger = logging.getLogger(__name__)

SERVICE_WINDOW = timedelta(hours=24)
OPT_OUT_TEXT = (
    "You are opted out of WhatsApp messages from Dr. Jyotsna Jagtap's clinic. "
    "Reply START if you want to opt in again."
)
OPT_IN_TEXT = (
    "You are opted in to WhatsApp messages from Dr. Jyotsna Jagtap's "
    "ENT Hospital & Rhinoplasty Center. Reply STOP to opt out."
)
HUMAN_FALLBACK = (
    "Thank you for your message. A member of the clinic team will follow up. "
    "This chat cannot provide a diagnosis or personal medical advice."
)


class ConversationError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


class ConversationService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def ingest_inbound(self, db: Session, raw: dict, contacts: dict[str, str | None]) -> None:
        wamid = raw.get("id")
        sender = str(raw.get("from") or "")
        if not wamid or not sender:
            return
        phone = normalize_phone(f"+{sender}")
        profile_name = contacts.get(sender) or "WhatsApp contact"
        patient = get_patient_by_phone(db, phone)
        if patient is None:
            patient = Patient(
                name=str(profile_name).strip() or "WhatsApp contact",
                phone_number=phone,
                status=PatientStatus.active.value,
            )
            db.add(patient)
            db.flush()

        conversation = self._conversation_for(db, patient)
        text = extract_incoming_text(raw)
        message_type = _message_type(raw.get("type"))
        now = _from_unix(raw.get("timestamp")) or utcnow()

        transport = db.query(Message).filter(Message.whatsapp_message_id == wamid).one_or_none()
        if transport is None:
            if conversation.status == ConversationStatus.resolved.value:
                conversation.status = ConversationStatus.open.value
            conversation.last_inbound_at = now
            conversation.last_message_at = now
            conversation.updated_at = utcnow()
            patient.last_interaction_at = now
            transport = Message(
                patient_id=patient.id,
                campaign_id=self._attribute_campaign(db, patient.id, now),
                conversation_id=conversation.id,
                direction=MessageDirection.inbound.value,
                message_type=message_type,
                whatsapp_message_id=wamid,
                content=text,
                status=DeliveryStatus.delivered.value,
                sent_at=now,
                delivered_at=now,
            )
            db.add(transport)
            db.flush()
            db.add(
                ConversationMessage(
                    conversation_id=conversation.id,
                    message_id=transport.id,
                    sender=MessageSender.patient.value,
                    message_type=message_type,
                    content=text,
                    ai_generated=False,
                )
            )
            db.commit()

        action = keyword_action(text)
        if action == "opt_out":
            record_opt_out(db, patient, None, "whatsapp_keyword")
            db.commit()
            self._send_operational(db, patient, conversation, OPT_OUT_TEXT, f"reply:{wamid}")
            return
        if action == "opt_in":
            record_opt_in(db, patient, "whatsapp_keyword", None)
            db.commit()
            self._send_operational(db, patient, conversation, OPT_IN_TEXT, f"reply:{wamid}")
            return

        if not conversation.ai_enabled or conversation.status == ConversationStatus.pending_human.value:
            return

        self._reply_with_ai(db, patient, conversation, text, f"reply:{wamid}")

    def reply_as_admin(self, db: Session, conversation: Conversation, actor_id: str, body: str) -> ConversationMessage:
        text = body.strip()
        if not text:
            raise ConversationError("Reply text is required.")
        if not within_service_window(conversation):
            raise ConversationError(
                "The 24-hour WhatsApp service window is closed. "
                "Send an approved template campaign instead of a free-form reply.",
                409,
            )
        patient = db.get(Patient, conversation.patient_id)
        if patient is None:
            raise ConversationError("Patient was not found.", 404)
        sent = self._deliver_text(patient.phone_number, text)
        return self._store_outbound(
            db,
            patient,
            conversation,
            text,
            sent.whatsapp_message_id,
            sender=MessageSender.admin.value,
            ai_generated=False,
            idempotency_key=None,
            actor_id=actor_id,
        )

    def takeover(self, db: Session, conversation: Conversation, actor_id: str) -> Conversation:
        conversation.assigned_to = actor_id
        conversation.ai_enabled = False
        if conversation.status == ConversationStatus.resolved.value:
            conversation.status = ConversationStatus.open.value
        conversation.updated_at = utcnow()
        write_audit(
            db,
            action="conversation.takeover",
            entity_type="conversation",
            entity_id=conversation.id,
            actor_id=actor_id,
        )
        db.commit()
        db.refresh(conversation)
        return conversation

    def set_ai_enabled(self, db: Session, conversation: Conversation, enabled: bool, actor_id: str) -> Conversation:
        conversation.ai_enabled = enabled
        if enabled and conversation.status == ConversationStatus.pending_human.value:
            conversation.status = ConversationStatus.open.value
        conversation.updated_at = utcnow()
        write_audit(
            db,
            action="conversation.ai_updated",
            entity_type="conversation",
            entity_id=conversation.id,
            actor_id=actor_id,
            details={"ai_enabled": enabled},
        )
        db.commit()
        db.refresh(conversation)
        return conversation

    def resolve(self, db: Session, conversation: Conversation, actor_id: str) -> Conversation:
        conversation.status = ConversationStatus.resolved.value
        conversation.updated_at = utcnow()
        write_audit(
            db,
            action="conversation.resolved",
            entity_type="conversation",
            entity_id=conversation.id,
            actor_id=actor_id,
        )
        db.commit()
        db.refresh(conversation)
        return conversation

    def _reply_with_ai(
        self,
        db: Session,
        patient: Patient,
        conversation: Conversation,
        text: str,
        idempotency_key: str,
    ) -> None:
        if self._outbound_exists(db, idempotency_key):
            return
        history = _history(db, conversation.id)
        try:
            result = GeminiAIService(self.settings).generate_reply(
                db,
                patient_message=text,
                history=history,
            )
            reply = result.reply
            handoff = result.handoff
        except AINotConfigured:
            logger.info("Gemini is not configured; escalating conversation to the clinic team")
            reply = HUMAN_FALLBACK
            handoff = True
        except Exception:
            logger.exception("Gemini request failed")
            reply = HUMAN_FALLBACK
            handoff = True

        if handoff:
            conversation.status = ConversationStatus.pending_human.value
            conversation.ai_enabled = False
            conversation.updated_at = utcnow()
            db.commit()
        self._send_operational(db, patient, conversation, reply, idempotency_key, ai_generated=True)

    def _send_operational(
        self,
        db: Session,
        patient: Patient,
        conversation: Conversation,
        text: str,
        idempotency_key: str,
        ai_generated: bool = False,
    ) -> None:
        if self._outbound_exists(db, idempotency_key):
            return
        try:
            sent = self._deliver_text(patient.phone_number, text)
        except MetaAPIError as exc:
            logger.warning("WhatsApp reply was not sent: %s", exc)
            db.add(
                ConversationMessage(
                    conversation_id=conversation.id,
                    sender=MessageSender.system.value,
                    message_type=MessageType.text.value,
                    content=f"Reply was not sent through WhatsApp. {exc}",
                    ai_generated=False,
                )
            )
            db.commit()
            return
        self._store_outbound(
            db,
            patient,
            conversation,
            text,
            sent.whatsapp_message_id,
            sender=MessageSender.ai.value if ai_generated else MessageSender.system.value,
            ai_generated=ai_generated,
            idempotency_key=idempotency_key,
            actor_id=None,
        )

    def _deliver_text(self, phone_number: str, text: str):
        return MetaWhatsAppService(self.settings).send_text(to_e164=phone_number, body=text)

    def _store_outbound(
        self,
        db: Session,
        patient: Patient,
        conversation: Conversation,
        text: str,
        whatsapp_message_id: str,
        *,
        sender: str,
        ai_generated: bool,
        idempotency_key: str | None,
        actor_id: str | None,
    ) -> ConversationMessage:
        now = utcnow()
        transport = Message(
            patient_id=patient.id,
            conversation_id=conversation.id,
            direction=MessageDirection.outbound.value,
            message_type=MessageType.text.value,
            whatsapp_message_id=whatsapp_message_id,
            content=text,
            status=DeliveryStatus.sent.value,
            idempotency_key=idempotency_key,
            sent_at=now,
        )
        db.add(transport)
        db.flush()
        thread_message = ConversationMessage(
            conversation_id=conversation.id,
            message_id=transport.id,
            sender=sender,
            message_type=MessageType.text.value,
            content=text,
            ai_generated=ai_generated,
        )
        db.add(thread_message)
        conversation.last_message_at = now
        conversation.updated_at = now
        patient.last_interaction_at = now
        if actor_id:
            write_audit(
                db,
                action="conversation.reply",
                entity_type="conversation",
                entity_id=conversation.id,
                actor_id=actor_id,
            )
        db.commit()
        db.refresh(thread_message)
        return thread_message

    def _outbound_exists(self, db: Session, idempotency_key: str) -> bool:
        return (
            db.query(Message.id)
            .filter(Message.idempotency_key == idempotency_key)
            .first()
            is not None
        )

    def _conversation_for(self, db: Session, patient: Patient) -> Conversation:
        conversation = (
            db.query(Conversation).filter(Conversation.patient_id == patient.id).one_or_none()
        )
        if conversation is None:
            conversation = Conversation(patient_id=patient.id, status=ConversationStatus.open.value, ai_enabled=True)
            db.add(conversation)
            db.flush()
        return conversation

    def _attribute_campaign(self, db: Session, patient_id: str, now: datetime) -> str | None:
        window_start = now - timedelta(hours=self.settings.campaign_reply_window_hours)
        outbound = (
            db.query(Message)
            .filter(
                Message.patient_id == patient_id,
                Message.direction == MessageDirection.outbound.value,
                Message.campaign_id.is_not(None),
                Message.created_at >= window_start,
            )
            .order_by(Message.created_at.desc())
            .first()
        )
        return outbound.campaign_id if outbound else None


def list_conversations(db: Session, status: str | None, limit: int, offset: int) -> tuple[list[Conversation], int]:
    query = db.query(Conversation)
    if status:
        query = query.filter(Conversation.status == status)
    total = query.count()
    rows = query.order_by(Conversation.updated_at.desc())
    return rows.offset(offset).limit(limit).all(), total


def get_conversation(db: Session, conversation_id: str) -> Conversation | None:
    return (
        db.query(Conversation)
        .options(joinedload(Conversation.messages))
        .filter(Conversation.id == conversation_id)
        .one_or_none()
    )


def within_service_window(conversation: Conversation) -> bool:
    last = conversation.last_inbound_at
    if last is None:
        return False
    if last.tzinfo is None:
        last = last.replace(tzinfo=UTC)
    return datetime.now(UTC) - last < SERVICE_WINDOW


def extract_incoming_text(raw: dict) -> str:
    kind = raw.get("type")
    if kind == "text":
        return str((raw.get("text") or {}).get("body") or "")
    if kind == "interactive":
        interactive = raw.get("interactive") or {}
        button = interactive.get("button_reply") or {}
        listing = interactive.get("list_reply") or {}
        return str(button.get("title") or listing.get("title") or "")
    if kind == "button":
        return str((raw.get("button") or {}).get("text") or "")
    return f"[{kind or 'message'}]"


def _message_type(kind: str | None) -> str:
    if kind in {item.value for item in MessageType}:
        return str(kind)
    return MessageType.unknown.value


def _history(db: Session, conversation_id: str) -> list[tuple[str, str]]:
    rows = (
        db.query(ConversationMessage)
        .filter(ConversationMessage.conversation_id == conversation_id)
        .order_by(ConversationMessage.created_at.desc())
        .limit(8)
        .all()
    )
    rows.reverse()
    return [(row.sender, row.content) for row in rows]


def _from_unix(value) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(int(value), tz=UTC)
    except (TypeError, ValueError, OSError):
        return None
