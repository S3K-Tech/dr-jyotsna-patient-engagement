"""Conversation inbox and the path from an inbound WhatsApp message to a reply.

Patient questions are answered from the clinic's saved FAQs. This path does not
call Gemini or any other generative model. Marketing opt-in is never inferred
from an inbound message unless the patient sends an explicit opt-in keyword.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings, get_settings
from app.models.base import utcnow
from app.models.conversation import Conversation, ConversationMessage
from app.models.faq_reply_log import FaqReplyLog
from app.models.appointment import Appointment
from app.models.enums import (
    AppointmentStatus,
    AttentionReason,
    ConversationStatus,
    DeliveryStatus,
    MessageDirection,
    MessageSender,
    MessageType,
    PatientSource,
    PatientStatus,
)
from app.models.message import Message
from app.models.patient import Patient
from app.services.audit import write_audit
from app.services.consultations.consultation_service import record_whatsapp_appointment_request
from app.services.faq.faq_service import list_faqs
from app.services.faq.flow import TurnPlan, plan_turn, sections_payload
from app.services.patients.patient_service import (
    get_patient_by_phone,
    keyword_action,
    phone_has_opt_out,
    record_opt_in,
    record_opt_out,
    reply_block_reason,
    send_eligibility,
    whatsapp_opt_in,
)
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError, MetaWhatsAppService
from app.services.whatsapp.phone import normalize_whatsapp_sender
from app.services.whatsapp.test_recipients import test_recipient_block

logger = logging.getLogger(__name__)

SERVICE_WINDOW = timedelta(hours=24)
CLINIC_TZ = ZoneInfo("Asia/Kolkata")
_OPEN_VISITS = (
    AppointmentStatus.scheduled.value,
    AppointmentStatus.confirmed.value,
    AppointmentStatus.rescheduled.value,
)
OPT_OUT_TEXT = (
    "You are opted out of WhatsApp messages from Dr. Jyotsna Jagtap's clinic. "
    "Reply START if you want to opt in again."
)
OPT_IN_TEXT = (
    "You are opted in to WhatsApp messages from Dr. Jyotsna Jagtap's "
    "ENT Hospital & Rhinoplasty Center. Reply STOP to opt out."
)
TAKEOVER_TEXT = "A member of the clinic team has joined this chat and will reply to you here."
REASON_LABELS = {
    AttentionReason.human_requested.value: "Patient requested human assistance",
    AttentionReason.faq_not_found.value: "Unanswered question",
    AttentionReason.appointment_request.value: "Appointment request",
    AttentionReason.appointment_cancel.value: "Appointment cancellation request",
    AttentionReason.appointment_reschedule.value: "Appointment change request",
    AttentionReason.appointment_details.value: "Appointment details request",
    AttentionReason.medical_question.value: "Personal medical question",
    AttentionReason.emergency.value: "Possible emergency",
    AttentionReason.complaint.value: "Patient complaint",
    AttentionReason.other.value: "Other",
}

_ATTENTION_PRIORITY = {
    AttentionReason.emergency.value: 50,
    AttentionReason.medical_question.value: 40,
    AttentionReason.complaint.value: 35,
    AttentionReason.human_requested.value: 30,
    AttentionReason.appointment_cancel.value: 25,
    AttentionReason.appointment_reschedule.value: 25,
    AttentionReason.appointment_details.value: 20,
    AttentionReason.appointment_request.value: 20,
    AttentionReason.faq_not_found.value: 10,
    AttentionReason.other.value: 5,
}


class ConversationError(Exception):
    def __init__(self, message: str, status_code: int = 400, code: str | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class ConversationService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def ingest_inbound(self, db: Session, raw: dict, contacts: dict[str, str | None]) -> None:
        wamid = raw.get("id")
        sender = str(raw.get("from") or "")
        if not wamid or not sender:
            logger.info("whatsapp_inbound ignored reason=missing_id_or_sender type=%s", raw.get("type"))
            return
        phone = normalize_whatsapp_sender(sender)
        profile_name = contacts.get(sender) or "WhatsApp contact"
        # Only the primary contact owns a phone's conversation. If the phone belongs to household
        # members with no primary yet, a separate contact record is created rather than guessing
        # which family member is writing.
        patient = get_patient_by_phone(db, phone)
        if patient is None:
            patient = Patient(
                name=str(profile_name).strip() or "WhatsApp contact",
                phone_number=phone,
                status=PatientStatus.active.value,
                is_primary_contact=True,
                source=PatientSource.whatsapp.value,
            )
            db.add(patient)
            db.flush()

        conversation = self._conversation_for(db, patient)
        text, selection_id = extract_incoming(raw)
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
            # A webhook retry must not append another consent event for the same STOP.
            if not phone_has_opt_out(db, patient.phone_number):
                record_opt_out(db, patient, None, "whatsapp_keyword")
                db.commit()
            self._send_operational(db, patient, conversation, OPT_OUT_TEXT, f"reply:{wamid}")
            return
        if action == "opt_in":
            current = whatsapp_opt_in(patient)
            already_in = bool(current and current.opted_in and current.opted_out_at is None)
            if not already_in:
                record_opt_in(db, patient, "whatsapp_keyword", None)
                db.commit()
            self._send_operational(db, patient, conversation, OPT_IN_TEXT, f"reply:{wamid}")
            return

        from app.services.appointments.feedback_service import handle_inbound_feedback

        paused = automation_paused(conversation)
        blocked = reply_block_reason(db, patient) is not None
        if handle_inbound_feedback(
            db,
            patient,
            conversation,
            text,
            selection_id,
            str(wamid),
            allow_reply=not paused and not blocked,
        ):
            return
        if paused or blocked:
            # Opt-out blocks the bot without opening a new staff handoff.
            # A conversation staff already own still keeps the new message visible.
            logger.info(
                "whatsapp_inbound no_reply paused=%s blocked=%s status=%s attention_reason=%s ai_enabled=%s",
                paused,
                blocked,
                conversation.status,
                conversation.attention_reason,
                conversation.ai_enabled,
            )
            if paused:
                self._hold_for_staff(db, conversation)
            return

        self._reply_with_faq(db, patient, conversation, text, selection_id, f"reply:{wamid}")

    def reply_as_admin(self, db: Session, conversation: Conversation, actor_id: str, body: str) -> ConversationMessage:
        text = body.strip()
        if not text:
            raise ConversationError("Reply text is required.")
        if not within_service_window(conversation):
            raise ConversationError(
                "The 24-hour WhatsApp service window is closed. "
                "Send an approved template campaign instead of a free-form reply.",
                409,
                code="service_window_closed",
            )
        patient = db.get(Patient, conversation.patient_id)
        if patient is None:
            raise ConversationError("Patient was not found.", 404)
        blocks = send_eligibility(db, patient).reply_blocks
        if blocks:
            raise ConversationError(blocks[0].message, 409, code=blocks[0].code)
        limited = test_recipient_block(self.settings, patient.phone_number)
        if limited:
            return self._store_outbound(
                db,
                patient,
                conversation,
                text,
                None,
                sender=MessageSender.admin.value,
                ai_generated=False,
                idempotency_key=None,
                actor_id=actor_id,
                status=DeliveryStatus.skipped.value,
                error_code="test_recipient",
                error_message=limited,
            )
        if self.settings.reply_dry_run:
            logger.info(
                "Staff reply on conversation %s recorded as a dry run. WhatsApp was not contacted.",
                conversation.id,
            )
            return self._store_outbound(
                db,
                patient,
                conversation,
                text,
                None,
                sender=MessageSender.admin.value,
                ai_generated=False,
                idempotency_key=None,
                actor_id=actor_id,
                status=DeliveryStatus.skipped.value,
                error_code="dry_run",
                error_message="Simulated. This message was not sent through WhatsApp.",
            )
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
        conversation.status = ConversationStatus.pending_human.value
        conversation.attention_required = True
        if not conversation.attention_reason:
            conversation.attention_reason = AttentionReason.human_requested.value
        if conversation.attention_at is None:
            conversation.attention_at = utcnow()
        conversation.auto_resolved = False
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
        patient = db.get(Patient, conversation.patient_id)
        if patient is not None:
            self._notify_takeover(db, patient, conversation)
        return conversation

    def release_to_bot(self, db: Session, conversation: Conversation, actor_id: str) -> Conversation:
        conversation.assigned_to = None
        conversation.ai_enabled = True
        conversation.status = ConversationStatus.open.value
        conversation.attention_required = False
        conversation.attention_reason = None
        conversation.attention_at = None
        conversation.auto_resolved = False
        conversation.updated_at = utcnow()
        write_audit(
            db,
            action="conversation.release",
            entity_type="conversation",
            entity_id=conversation.id,
            actor_id=actor_id,
        )
        db.commit()
        db.refresh(conversation)
        return conversation

    def resolve(self, db: Session, conversation: Conversation, actor_id: str) -> Conversation:
        was_waiting = conversation.attention_required
        conversation.status = ConversationStatus.resolved.value
        conversation.attention_required = False
        conversation.attention_reason = None
        conversation.attention_at = None
        if was_waiting:
            conversation.auto_resolved = False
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

    def _reply_with_faq(
        self,
        db: Session,
        patient: Patient,
        conversation: Conversation,
        text: str,
        selection_id: str | None,
        idempotency_key: str,
    ) -> None:
        plan = plan_turn(
            text,
            selection_id,
            list_faqs(db),
            booking_step=conversation.booking_step,
            booking_concern=conversation.booking_concern,
            last_faq_slug=conversation.last_faq_slug,
        )
        _apply_plan(conversation, plan)
        _apply_booking(conversation, plan)
        # Only the appointment detector opens a consultation request. Talking to
        # the clinic, a medical question, or an FAQ answer does not.
        if plan.attention_reason == AttentionReason.appointment_request.value:
            record_whatsapp_appointment_request(
                db,
                patient=patient,
                conversation=conversation,
                message=text,
                concern=plan.request_concern,
                preferred_timing=plan.request_timing,
            )
        db.commit()
        logger.info(
            "whatsapp_faq_plan match_kind=%s match_reason=%s interactive=%s parts=%s",
            plan.match_kind,
            plan.match_reason,
            [part.kind for part in plan.parts],
            len(plan.parts),
        )
        first_key = f"{idempotency_key}:0"
        already_replied = self._outbound_exists(db, first_key)
        answer_sent = self._send_parts(db, patient, conversation, plan, idempotency_key)
        if already_replied:
            return
        # Slug and result only. The patient message stays in the conversation thread
        # and is not copied here.
        db.add(
            FaqReplyLog(
                conversation_id=conversation.id,
                match_kind=plan.match_kind,
                match_reason=plan.match_reason,
                faq_slug=plan.matched_slug,
                answer_sent=answer_sent,
            )
        )
        db.commit()

    def _notify_takeover(self, db: Session, patient: Patient, conversation: Conversation) -> None:
        if not within_service_window(conversation):
            return
        if send_eligibility(db, patient).reply_blocks:
            return
        try:
            self._send_operational(
                db,
                patient,
                conversation,
                TAKEOVER_TEXT,
                f"takeover:{conversation.id}",
            )
        except Exception:
            logger.exception("Takeover acknowledgement was not confirmed")

    def _hold_for_staff(self, db: Session, conversation: Conversation) -> None:
        """A paused chat keeps new patient messages visible in the staff inbox."""
        if conversation.attention_required and conversation.attention_reason:
            if conversation.attention_at is None:
                conversation.attention_at = utcnow()
                conversation.updated_at = utcnow()
                db.commit()
            return
        conversation.attention_required = True
        if not conversation.attention_reason:
            conversation.attention_reason = AttentionReason.human_requested.value
        if conversation.attention_at is None:
            conversation.attention_at = utcnow()
        conversation.updated_at = utcnow()
        db.commit()

    def _send_operational(
        self,
        db: Session,
        patient: Patient,
        conversation: Conversation,
        text: str,
        idempotency_key: str,
    ) -> None:
        self._attempt_outbound(
            db,
            patient,
            conversation,
            text,
            idempotency_key,
            sender=MessageSender.system.value,
            message_type=MessageType.text.value,
            deliver=lambda: self._deliver_text(patient.phone_number, text),
        )

    def _send_parts(
        self,
        db: Session,
        patient: Patient,
        conversation: Conversation,
        plan: TurnPlan,
        idempotency_key: str,
    ) -> bool:
        answer_sent = False
        for index, part in enumerate(plan.parts):
            key = f"{idempotency_key}:{index}"
            interactive = part.kind != "text" and bool(part.sections)
            message_type = MessageType.interactive.value if interactive else MessageType.text.value

            def deliver(part=part, interactive=interactive):
                if not interactive:
                    return self._deliver_text(patient.phone_number, part.body)
                try:
                    return MetaWhatsAppService(self.settings).send_interactive(
                        to_e164=patient.phone_number,
                        body=part.body,
                        kind=part.kind,
                        sections=sections_payload(part),
                        list_button=part.list_button,
                    )
                except MetaAPIError as exc:
                    if exc.retryable or exc.ambiguous:
                        raise
                    logger.warning(
                        "whatsapp_outbound interactive_failed fallback=text status=%s error_code=%s",
                        exc.status_code,
                        exc.error_code,
                    )
                    return self._deliver_text(patient.phone_number, part.body)

            outcome = self._attempt_outbound(
                db,
                patient,
                conversation,
                part.transcript,
                key,
                sender=MessageSender.system.value,
                message_type=message_type,
                deliver=deliver,
            )
            confirmed = outcome == "sent" or self._confirmed_outbound(db, key)
            if index == 0 and plan.answer_intended and confirmed:
                answer_sent = True
            if not confirmed:
                return answer_sent
        return answer_sent

    def _attempt_outbound(
        self,
        db: Session,
        patient: Patient,
        conversation: Conversation,
        text: str,
        idempotency_key: str,
        *,
        sender: str,
        message_type: str,
        deliver,
    ) -> str:
        """Send one outbound reply at most once for this idempotency key.

        The row is committed before the provider call. A later retry sends only
        when that attempt never started. A started attempt without a message id
        is uncertain and is not sent again. Retryable provider errors propagate
        so the webhook can be retried; the reserved row records that the send
        itself may be tried again.
        """
        reserved = self._reserve_outbound(
            db,
            patient,
            conversation,
            text,
            idempotency_key,
            message_type,
        )
        if reserved is None:
            return "skipped"
        limited = test_recipient_block(self.settings, patient.phone_number)
        if limited:
            logger.info("whatsapp_outbound skipped reason=test_recipient")
            self._mark_skipped(db, patient, conversation, reserved, "test_recipient", limited)
            return "skipped"
        try:
            sent = deliver()
        except MetaAPIError as exc:
            outcome = self._settle_provider_error(db, conversation, reserved, exc)
            if exc.retryable and not exc.ambiguous:
                raise
            return outcome
        except Exception:
            self._mark_uncertain(db, conversation, reserved, "The send did not finish after it was started.")
            raise
        self._complete_outbound(
            db,
            patient,
            conversation,
            reserved,
            sent.whatsapp_message_id,
            sender=sender,
            message_type=message_type,
        )
        return "sent"

    def _reserve_outbound(
        self,
        db: Session,
        patient: Patient,
        conversation: Conversation,
        text: str,
        idempotency_key: str,
        message_type: str,
    ) -> Message | None:
        existing = self._outbound_row(db, idempotency_key)
        if existing is None:
            existing = Message(
                patient_id=patient.id,
                conversation_id=conversation.id,
                direction=MessageDirection.outbound.value,
                message_type=message_type,
                content=text,
                status=DeliveryStatus.pending.value,
                idempotency_key=idempotency_key,
            )
            db.add(existing)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                existing = self._outbound_row(db, idempotency_key)
                if existing is None:
                    raise
                return self._claim_existing(db, conversation, existing)
            return self._claim_pending(db, existing)
        return self._claim_existing(db, conversation, existing)

    def _claim_existing(self, db: Session, conversation: Conversation, message: Message) -> Message | None:
        if message.whatsapp_message_id or message.status in {
            DeliveryStatus.sent.value,
            DeliveryStatus.delivered.value,
            DeliveryStatus.read.value,
            DeliveryStatus.uncertain.value,
        }:
            return None
        if message.status == DeliveryStatus.failed.value and message.error_code != "retryable":
            return None
        if message.status == DeliveryStatus.failed.value and message.error_code == "retryable":
            updated = (
                db.query(Message)
                .filter(
                    Message.id == message.id,
                    Message.status == DeliveryStatus.failed.value,
                    Message.error_code == "retryable",
                    Message.whatsapp_message_id.is_(None),
                )
                .update(
                    {
                        Message.status: DeliveryStatus.pending.value,
                        Message.error_code: None,
                        Message.error_message: None,
                        Message.failed_at: None,
                    },
                    synchronize_session=False,
                )
            )
            db.commit()
            if updated != 1:
                return None
            db.refresh(message)
        if message.status == DeliveryStatus.sending.value:
            self._mark_uncertain(
                db,
                conversation,
                message,
                "A previous attempt did not confirm a WhatsApp message id. It was not sent again.",
            )
            return None
        if message.status != DeliveryStatus.pending.value or message.error_code is not None:
            return None
        return self._claim_pending(db, message)

    def _claim_pending(self, db: Session, message: Message) -> Message | None:
        updated = (
            db.query(Message)
            .filter(
                Message.id == message.id,
                Message.status == DeliveryStatus.pending.value,
                Message.error_code.is_(None),
                Message.whatsapp_message_id.is_(None),
            )
            .update({Message.status: DeliveryStatus.sending.value}, synchronize_session=False)
        )
        db.commit()
        if updated != 1:
            return None
        db.refresh(message)
        return message

    def _settle_provider_error(
        self,
        db: Session,
        conversation: Conversation,
        message: Message,
        exc: MetaAPIError,
    ) -> str:
        logger.warning(
            "whatsapp_outbound failed retryable=%s ambiguous=%s status=%s error_code=%s",
            exc.retryable,
            exc.ambiguous,
            exc.status_code,
            exc.error_code,
        )
        if exc.ambiguous:
            self._mark_uncertain(db, conversation, message, str(exc))
            return "uncertain"
        now = utcnow()
        message.status = DeliveryStatus.failed.value
        message.failed_at = now
        message.error_code = "retryable" if exc.retryable else (str(exc.error_code) if exc.error_code is not None else "permanent")
        message.error_message = str(exc)[:500]
        db.commit()
        self._system_note(db, conversation, f"Reply was not sent through WhatsApp. {exc}")
        return "failed"

    def _mark_uncertain(self, db: Session, conversation: Conversation, message: Message, reason: str) -> None:
        updated = (
            db.query(Message)
            .filter(
                Message.id == message.id,
                Message.whatsapp_message_id.is_(None),
                Message.status == DeliveryStatus.sending.value,
            )
            .update(
                {
                    Message.status: DeliveryStatus.uncertain.value,
                    Message.error_code: "uncertain",
                    Message.error_message: reason[:500],
                },
                synchronize_session=False,
            )
        )
        db.commit()
        if updated == 1:
            preview = " ".join((message.content or "").split())[:240]
            self._system_note(
                db,
                conversation,
                "WhatsApp did not confirm this reply. It was not sent again automatically."
                + (f" Attempted text: {preview}" if preview else ""),
            )

    def _complete_outbound(
        self,
        db: Session,
        patient: Patient,
        conversation: Conversation,
        message: Message,
        whatsapp_message_id: str,
        *,
        sender: str,
        message_type: str,
    ) -> None:
        now = utcnow()
        message.whatsapp_message_id = whatsapp_message_id
        message.status = DeliveryStatus.sent.value
        message.sent_at = now
        message.error_code = None
        message.error_message = None
        message.message_type = message_type
        db.add(
            ConversationMessage(
                conversation_id=conversation.id,
                message_id=message.id,
                sender=sender,
                message_type=message_type,
                content=message.content,
                ai_generated=False,
            )
        )
        conversation.last_message_at = now
        conversation.updated_at = now
        patient.last_interaction_at = now
        db.commit()
        logger.info("whatsapp_outbound sent type=%s", message_type)

    def _mark_skipped(
        self,
        db: Session,
        patient: Patient,
        conversation: Conversation,
        message: Message,
        error_code: str,
        reason: str,
    ) -> None:
        message.status = DeliveryStatus.skipped.value
        message.error_code = error_code
        message.error_message = reason[:500]
        db.add(
            ConversationMessage(
                conversation_id=conversation.id,
                message_id=message.id,
                sender=MessageSender.system.value,
                message_type=message.message_type,
                content=message.content,
                ai_generated=False,
            )
        )
        conversation.last_message_at = utcnow()
        conversation.updated_at = utcnow()
        patient.last_interaction_at = utcnow()
        db.commit()

    def _system_note(self, db: Session, conversation: Conversation, content: str) -> None:
        db.add(
            ConversationMessage(
                conversation_id=conversation.id,
                sender=MessageSender.system.value,
                message_type=MessageType.text.value,
                content=content[:1000],
                ai_generated=False,
            )
        )
        db.commit()

    def _confirmed_outbound(self, db: Session, idempotency_key: str) -> bool:
        row = self._outbound_row(db, idempotency_key)
        return bool(row and row.whatsapp_message_id)

    def _deliver_text(self, phone_number: str, text: str):
        return MetaWhatsAppService(self.settings).send_text(to_e164=phone_number, body=text)

    def _store_outbound(
        self,
        db: Session,
        patient: Patient,
        conversation: Conversation,
        text: str,
        whatsapp_message_id: str | None,
        *,
        sender: str,
        ai_generated: bool,
        idempotency_key: str | None,
        actor_id: str | None,
        message_type: str = MessageType.text.value,
        status: str = DeliveryStatus.sent.value,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> ConversationMessage:
        now = utcnow()
        delivered = status == DeliveryStatus.sent.value
        transport = Message(
            patient_id=patient.id,
            conversation_id=conversation.id,
            direction=MessageDirection.outbound.value,
            message_type=message_type,
            whatsapp_message_id=whatsapp_message_id,
            content=text,
            status=status,
            idempotency_key=idempotency_key,
            error_code=error_code,
            error_message=error_message,
            sent_at=now if delivered else None,
        )
        db.add(transport)
        db.flush()
        thread_message = ConversationMessage(
            conversation_id=conversation.id,
            message_id=transport.id,
            sender=sender,
            message_type=message_type,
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

    def _outbound_row(self, db: Session, idempotency_key: str) -> Message | None:
        return db.query(Message).filter(Message.idempotency_key == idempotency_key).one_or_none()

    def _outbound_exists(self, db: Session, idempotency_key: str) -> bool:
        return self._outbound_row(db, idempotency_key) is not None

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


def list_conversations(
    db: Session,
    status: str | None,
    limit: int,
    offset: int,
    kind: str | None = None,
    query_text: str | None = None,
) -> tuple[list[Conversation], int]:
    query = db.query(Conversation)
    if status:
        query = query.filter(Conversation.status == status)
    search = (query_text or "").strip()
    if search:
        like = f"%{search}%"
        query = query.join(Patient, Patient.id == Conversation.patient_id).filter(
            or_(Patient.name.ilike(like), Patient.phone_number.ilike(like))
        )
    if kind == "faq":
        query = _routine_faq(query)
    elif kind == "attention":
        query = query.filter(Conversation.attention_required.is_(True))
    elif kind == "human":
        query = query.filter(Conversation.status == ConversationStatus.pending_human.value)
    elif kind == "resolved":
        query = query.filter(Conversation.status == ConversationStatus.resolved.value)
    elif kind == "unread":
        query = query.filter(_unread_clause())
    total = query.count()
    rows = query.order_by(Conversation.last_message_at.desc().nullslast(), Conversation.updated_at.desc())
    return rows.offset(offset).limit(limit).all(), total


def _routine_faq(query):
    """Conversations the FAQ assistant handled on its own and nobody needs to look at."""
    return query.filter(
        Conversation.faq_assisted.is_(True),
        Conversation.attention_required.is_(False),
        Conversation.status == ConversationStatus.open.value,
    )


def last_patient_message(db: Session, conversation_id: str) -> ConversationMessage | None:
    return (
        db.query(ConversationMessage)
        .filter(
            ConversationMessage.conversation_id == conversation_id,
            ConversationMessage.sender == MessageSender.patient.value,
        )
        .order_by(ConversationMessage.created_at.desc())
        .first()
    )


def last_thread_message(db: Session, conversation_id: str) -> ConversationMessage | None:
    return (
        db.query(ConversationMessage)
        .filter(ConversationMessage.conversation_id == conversation_id)
        .order_by(ConversationMessage.created_at.desc())
        .first()
    )


def last_thread_messages(db: Session, conversation_ids: list[str]) -> dict[str, ConversationMessage]:
    if not conversation_ids:
        return {}
    latest = (
        db.query(
            ConversationMessage.conversation_id.label("conversation_id"),
            func.max(ConversationMessage.created_at).label("latest"),
        )
        .filter(ConversationMessage.conversation_id.in_(conversation_ids))
        .group_by(ConversationMessage.conversation_id)
        .subquery()
    )
    rows = (
        db.query(ConversationMessage)
        .join(
            latest,
            (ConversationMessage.conversation_id == latest.c.conversation_id)
            & (ConversationMessage.created_at == latest.c.latest),
        )
        .all()
    )
    found: dict[str, ConversationMessage] = {}
    for row in rows:
        found.setdefault(row.conversation_id, row)
    return found


def is_unread(conversation: Conversation) -> bool:
    if conversation.last_inbound_at is None:
        return False
    if conversation.staff_last_read_at is None:
        return True
    return _aware(conversation.last_inbound_at) > _aware(conversation.staff_last_read_at)


def _unread_clause():
    return Conversation.last_inbound_at.is_not(None) & (
        Conversation.staff_last_read_at.is_(None)
        | (Conversation.last_inbound_at > Conversation.staff_last_read_at)
    )


def mark_staff_read(db: Session, conversation: Conversation) -> None:
    now = utcnow()
    if conversation.staff_last_read_at is not None and _aware(conversation.staff_last_read_at) >= now:
        return
    conversation.staff_last_read_at = now
    db.commit()
    db.refresh(conversation)


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def next_open_appointment(db: Session, patient_id: str) -> Appointment | None:
    now = utcnow()
    return (
        db.query(Appointment)
        .filter(
            Appointment.patient_id == patient_id,
            Appointment.status.in_(_OPEN_VISITS),
            Appointment.end_time >= now,
        )
        .order_by(Appointment.start_time.asc())
        .first()
    )


def delivery_lookup(db: Session, messages: list[ConversationMessage]) -> dict[str, Message]:
    ids = [item.message_id for item in messages if item.message_id]
    if not ids:
        return {}
    rows = db.query(Message).filter(Message.id.in_(ids)).all()
    return {row.id: row for row in rows}


def reply_delivery_mode(settings: Settings | None = None) -> str:
    current = settings or get_settings()
    return "dry_run" if current.reply_dry_run else "live"


def _clinic_day_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    current = now.astimezone(CLINIC_TZ) if now else datetime.now(CLINIC_TZ)
    start = current.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    return start.astimezone(UTC), end.astimezone(UTC)


def conversation_overview(db: Session) -> dict:
    faq_conversations = _routine_faq(db.query(Conversation)).count()
    resolved = (
        db.query(Conversation).filter(Conversation.status == ConversationStatus.resolved.value).count()
    )
    resolved_automatically = (
        db.query(Conversation)
        .filter(
            Conversation.auto_resolved.is_(True),
            Conversation.attention_required.is_(False),
            Conversation.status != ConversationStatus.pending_human.value,
        )
        .count()
    )
    needs_attention = db.query(Conversation).filter(Conversation.attention_required.is_(True)).count()
    human_conversations = (
        db.query(Conversation)
        .filter(Conversation.status == ConversationStatus.pending_human.value)
        .count()
    )
    waiting = (
        db.query(Conversation)
        .filter(Conversation.attention_required.is_(True))
        .order_by(Conversation.updated_at.desc())
        .limit(50)
        .all()
    )
    items = []
    for conversation in waiting:
        patient = db.get(Patient, conversation.patient_id)
        last = last_patient_message(db, conversation.id)
        reason = conversation.attention_reason
        items.append(
            {
                "id": conversation.id,
                "patient_name": patient.name if patient else "",
                "patient_phone": patient.phone_number if patient else "",
                "reason": reason or AttentionReason.other.value,
                "reason_label": REASON_LABELS.get(reason or "", "Other"),
                "last_message": last.content if last else "",
                "last_message_at": last.created_at if last else conversation.last_message_at,
                "attention_at": conversation.attention_at,
                "status": conversation.status,
                "ai_enabled": conversation.ai_enabled,
            }
        )
    return {
        "faq_conversations": faq_conversations,
        "resolved_automatically": resolved_automatically,
        "needs_attention": needs_attention,
        "human_conversations": human_conversations,
        "resolved": resolved,
        "attention_items": items,
        **_daily_overview(db),
        "reply_delivery": reply_delivery_mode(),
    }


def _daily_overview(db: Session) -> dict:
    start, end = _clinic_day_bounds()
    active_today = (
        db.query(Conversation)
        .filter(Conversation.last_message_at.is_not(None), Conversation.last_message_at >= start, Conversation.last_message_at < end)
        .count()
    )
    new_today = (
        db.query(Conversation)
        .filter(Conversation.created_at >= start, Conversation.created_at < end)
        .count()
    )
    incoming_today = (
        db.query(ConversationMessage)
        .filter(
            ConversationMessage.sender == MessageSender.patient.value,
            ConversationMessage.created_at >= start,
            ConversationMessage.created_at < end,
        )
        .count()
    )
    latest = (
        db.query(
            ConversationMessage.conversation_id.label("conversation_id"),
            func.max(ConversationMessage.created_at).label("latest"),
        )
        .group_by(ConversationMessage.conversation_id)
        .subquery()
    )
    last_from_patient = {
        conversation_id
        for (conversation_id,) in db.query(ConversationMessage.conversation_id)
        .join(
            latest,
            (ConversationMessage.conversation_id == latest.c.conversation_id)
            & (ConversationMessage.created_at == latest.c.latest),
        )
        .filter(ConversationMessage.sender == MessageSender.patient.value)
        .all()
    }
    flagged = {conversation_id for (conversation_id,) in db.query(Conversation.id).filter(Conversation.attention_required.is_(True)).all()}
    awaiting_staff_reply = len(last_from_patient | flagged)
    resolved_today = (
        db.query(Conversation)
        .filter(
            Conversation.status == ConversationStatus.resolved.value,
            Conversation.updated_at >= start,
            Conversation.updated_at < end,
        )
        .count()
    )
    today_rows = (
        db.query(Conversation)
        .filter(Conversation.last_message_at.is_not(None), Conversation.last_message_at >= start, Conversation.last_message_at < end)
        .order_by(Conversation.last_message_at.desc())
        .limit(20)
        .all()
    )
    previews = last_thread_messages(db, [row.id for row in today_rows])
    today_items = []
    for conversation in today_rows:
        patient = db.get(Patient, conversation.patient_id)
        last = previews.get(conversation.id)
        today_items.append(
            {
                "id": conversation.id,
                "patient_name": patient.name if patient else "",
                "patient_phone": patient.phone_number if patient else "",
                "last_message": last.content if last else "",
                "last_message_at": last.created_at if last else conversation.last_message_at,
                "attention_required": conversation.attention_required,
                "unread": is_unread(conversation),
            }
        )
    return {
        "active_today": active_today,
        "new_today": new_today,
        "incoming_today": incoming_today,
        "awaiting_staff_reply": awaiting_staff_reply,
        "resolved_today": resolved_today,
        "today_items": today_items,
    }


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


def extract_incoming(raw: dict) -> tuple[str, str | None]:
    kind = raw.get("type")
    if kind == "text":
        return str((raw.get("text") or {}).get("body") or ""), None
    if kind == "interactive":
        interactive = raw.get("interactive") or {}
        button = interactive.get("button_reply") or {}
        listing = interactive.get("list_reply") or {}
        chosen = button or listing
        title = str(chosen.get("title") or "")
        selection = str(chosen.get("id") or "").strip() or None
        return title, selection
    if kind == "button":
        button = raw.get("button") or {}
        payload = str(button.get("payload") or "").strip() or None
        return str(button.get("text") or ""), payload
    return f"[{kind or 'message'}]", None


def extract_incoming_text(raw: dict) -> str:
    text, _selection = extract_incoming(raw)
    return text


def _apply_booking(conversation: Conversation, plan: TurnPlan) -> None:
    action = plan.booking_step_set
    if action is None:
        return
    if action == "clear":
        conversation.booking_step = None
        conversation.booking_concern = None
    elif action == "concern":
        conversation.booking_step = "concern"
        conversation.booking_concern = None
    elif action == "timing":
        conversation.booking_step = "timing"
        conversation.booking_concern = (plan.booking_concern or "")[:4000] or None
    else:
        conversation.booking_step = action


def automation_paused(conversation: Conversation) -> bool:
    """Staff takeover and an open human handoff stop automatic FAQ replies.

    An unanswered FAQ still flags Needs Attention, but it does not pause the
    assistant. The patient can type another saved question or use the menu.
    """
    if not conversation.ai_enabled:
        return True
    if conversation.status != ConversationStatus.pending_human.value:
        return False
    return conversation.attention_reason != AttentionReason.faq_not_found.value


def _apply_plan(conversation: Conversation, plan: TurnPlan) -> None:
    conversation.faq_assisted = True
    if plan.auto_resolved is True:
        conversation.auto_resolved = True
        if plan.answer_intended and plan.matched_slug:
            conversation.last_faq_slug = plan.matched_slug
    elif plan.auto_resolved is False:
        conversation.auto_resolved = False
    if plan.attention is True:
        _flag_attention(conversation, plan.attention_reason)
    if plan.set_status:
        conversation.status = plan.set_status
    conversation.updated_at = utcnow()


def _flag_attention(conversation: Conversation, reason: str | None) -> None:
    """Keep one open notification. Opening, reading, or a later FAQ does not create a duplicate."""
    incoming = reason or AttentionReason.other.value
    if conversation.attention_required:
        current = conversation.attention_reason or AttentionReason.other.value
        if _ATTENTION_PRIORITY.get(incoming, 0) > _ATTENTION_PRIORITY.get(current, 0):
            conversation.attention_reason = incoming
        if conversation.attention_at is None:
            conversation.attention_at = utcnow()
        return
    conversation.attention_required = True
    conversation.attention_reason = incoming
    conversation.attention_at = utcnow()


def _message_type(kind: str | None) -> str:
    if kind in {item.value for item in MessageType}:
        return str(kind)
    return MessageType.unknown.value


def _from_unix(value) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(int(value), tz=UTC)
    except (TypeError, ValueError, OSError):
        return None
