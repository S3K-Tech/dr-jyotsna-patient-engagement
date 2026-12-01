from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models.admin_user import AdminUser
from app.models.conversation import Conversation, ConversationMessage
from app.models.faq import Faq
from app.models.faq_reply_log import FaqReplyLog
from app.models.patient import Patient
from app.schemas.dto import (
    AttentionItem,
    ConversationActivityItem,
    ConversationAppointmentRead,
    ConversationList,
    ConversationMessageRead,
    ConversationOverview,
    ConversationRead,
    FaqMatchRead,
    ReplyRequest,
    SendBlockRead,
)
from app.services.conversations.conversation_service import (
    ConversationError,
    ConversationService,
    conversation_overview,
    delivery_lookup,
    get_conversation,
    is_unread,
    last_patient_message,
    last_thread_message,
    last_thread_messages,
    list_conversations,
    mark_staff_read,
    next_open_appointment,
    reply_delivery_mode,
    within_service_window,
)
from app.services.patients.patient_service import send_eligibility
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError

router = APIRouter()


def _read(
    db: Session,
    conversation: Conversation,
    include_messages: bool,
    last: ConversationMessage | None = None,
    preview: ConversationMessage | None = None,
) -> ConversationRead:
    patient = db.get(Patient, conversation.patient_id)
    messages = []
    if include_messages:
        ordered = sorted(conversation.messages, key=lambda item: item.created_at)
        transports = delivery_lookup(db, ordered)
        messages = [
            ConversationMessageRead(
                id=item.id,
                sender=item.sender,
                message_type=item.message_type,
                content=item.content,
                ai_generated=item.ai_generated,
                created_at=item.created_at,
                delivery_status=transports[item.message_id].status if item.message_id and item.message_id in transports else None,
                delivery_note=transports[item.message_id].error_message if item.message_id and item.message_id in transports else None,
            )
            for item in ordered
        ]
    if last is None:
        last = last_patient_message(db, conversation.id)
    if preview is None:
        preview = last_thread_message(db, conversation.id)
    faq_matches = _faq_matches(db, conversation.id) if include_messages else []
    decision = send_eligibility(db, patient) if patient else None
    reply_block = decision.reply_blocks[0] if decision and decision.reply_blocks else None
    visit = next_open_appointment(db, conversation.patient_id) if include_messages else None
    return ConversationRead(
        id=conversation.id,
        patient_id=conversation.patient_id,
        patient_name=patient.name if patient else "",
        patient_phone=patient.phone_number if patient else "",
        status=conversation.status,
        assigned_to=conversation.assigned_to,
        ai_enabled=conversation.ai_enabled,
        attention_required=conversation.attention_required,
        attention_reason=conversation.attention_reason,
        attention_at=conversation.attention_at,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        last_message_at=conversation.last_message_at,
        last_inbound_at=conversation.last_inbound_at,
        last_patient_message=last.content if last else "",
        last_message=preview.content if preview else "",
        last_message_sender=preview.sender if preview else None,
        unread=is_unread(conversation),
        messages=messages,
        faq_matches=faq_matches,
        service_window_open=within_service_window(conversation),
        replies_allowed=bool(decision and decision.replies_allowed),
        reply_block=SendBlockRead(code=reply_block.code, message=reply_block.message) if reply_block else None,
        next_appointment=ConversationAppointmentRead(
            id=visit.id,
            appointment_type=visit.appointment_type,
            custom_type_name=visit.custom_type_name or "",
            start_time=visit.start_time,
            status=visit.status,
        )
        if visit
        else None,
        reply_delivery=reply_delivery_mode(),
    )


def _faq_matches(db: Session, conversation_id: str) -> list[FaqMatchRead]:
    rows = (
        db.query(FaqReplyLog)
        .filter(FaqReplyLog.conversation_id == conversation_id)
        .order_by(FaqReplyLog.created_at.asc())
        .all()
    )
    slugs = {row.faq_slug for row in rows if row.faq_slug}
    questions = {}
    if slugs:
        for faq in db.query(Faq).filter(Faq.slug.in_(slugs)).all():
            questions[faq.slug] = faq.question
    return [
        FaqMatchRead(
            match_kind=row.match_kind,
            match_reason=row.match_reason,
            faq_slug=row.faq_slug,
            faq_question=questions.get(row.faq_slug) if row.faq_slug else None,
            answer_sent=row.answer_sent,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.get("/overview", response_model=ConversationOverview)
def get_overview(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("conversations.view")),
) -> ConversationOverview:
    payload = conversation_overview(db)
    payload["attention_items"] = [AttentionItem(**item) for item in payload["attention_items"]]
    payload["today_items"] = [ConversationActivityItem(**item) for item in payload.get("today_items", [])]
    return ConversationOverview(**payload)


@router.get("", response_model=ConversationList)
def get_conversations(
    status: str | None = None,
    kind: str | None = None,
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("conversations.view")),
) -> ConversationList:
    rows, total = list_conversations(db, status, limit, offset, kind, q)
    previews = last_thread_messages(db, [row.id for row in rows])
    return ConversationList(
        items=[_read(db, row, False, preview=previews.get(row.id)) for row in rows],
        total=total,
    )


@router.get("/{conversation_id}", response_model=ConversationRead)
def get_one(
    conversation_id: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("conversations.view")),
) -> ConversationRead:
    conversation = get_conversation(db, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation was not found")
    mark_staff_read(db, conversation)
    return _read(db, conversation, True)


@router.post("/{conversation_id}/reply", response_model=ConversationRead)
def reply(
    conversation_id: str,
    body: ReplyRequest,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("conversations.reply")),
) -> ConversationRead:
    conversation = get_conversation(db, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation was not found")
    try:
        ConversationService().reply_as_admin(db, conversation, user.id, body.body)
    except ConversationError as exc:
        detail = {"code": exc.code, "message": str(exc)} if exc.code else str(exc)
        raise HTTPException(status_code=exc.status_code, detail=detail) from exc
    except MetaAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    refreshed = get_conversation(db, conversation_id)
    return _read(db, refreshed, True)


@router.post("/{conversation_id}/takeover", response_model=ConversationRead)
def takeover(
    conversation_id: str,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("conversations.takeover")),
) -> ConversationRead:
    conversation = get_conversation(db, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation was not found")
    ConversationService().takeover(db, conversation, user.id)
    return _read(db, get_conversation(db, conversation_id), True)


@router.post("/{conversation_id}/release", response_model=ConversationRead)
def release(
    conversation_id: str,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("conversations.release")),
) -> ConversationRead:
    conversation = get_conversation(db, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation was not found")
    ConversationService().release_to_bot(db, conversation, user.id)
    return _read(db, get_conversation(db, conversation_id), True)


@router.post("/{conversation_id}/resolve", response_model=ConversationRead)
def resolve(
    conversation_id: str,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("conversations.reply")),
) -> ConversationRead:
    conversation = get_conversation(db, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation was not found")
    ConversationService().resolve(db, conversation, user.id)
    return _read(db, get_conversation(db, conversation_id), True)
