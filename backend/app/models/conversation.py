from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import ConversationStatus, MessageSender, MessageType


class Conversation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "conversations"

    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default=ConversationStatus.open.value, index=True)
    assigned_to: Mapped[str | None] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    attention_required: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    attention_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    attention_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_faq_slug: Mapped[str | None] = mapped_column(String(64), nullable=True)
    faq_assisted: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    auto_resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_inbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    staff_last_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Set while a patient is answering the consultation-request questions. Cleared when
    # the request is saved, or when they leave for the menu, a handoff, or an emergency.
    booking_step: Mapped[str | None] = mapped_column(String(32), nullable=True)
    booking_concern: Mapped[str | None] = mapped_column(Text, nullable=True)

    messages: Mapped[list["ConversationMessage"]] = relationship(back_populates="conversation")


class ConversationMessage(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "conversation_messages"

    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"),
        index=True,
    )
    message_id: Mapped[str | None] = mapped_column(ForeignKey("messages.id"), nullable=True)
    sender: Mapped[str] = mapped_column(String(16), default=MessageSender.patient.value)
    message_type: Mapped[str] = mapped_column(String(32), default=MessageType.text.value)
    content: Mapped[str] = mapped_column(Text, default="")
    ai_generated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")
