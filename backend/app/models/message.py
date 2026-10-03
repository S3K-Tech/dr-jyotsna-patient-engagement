from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import DeliveryStatus, MessageDirection, MessageType


class Message(UUIDPrimaryKeyMixin, Base):
    """WhatsApp transport record. Status webhooks update this row by Meta message id."""

    __tablename__ = "messages"

    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    campaign_id: Mapped[str | None] = mapped_column(ForeignKey("campaigns.id"), nullable=True, index=True)
    conversation_id: Mapped[str | None] = mapped_column(ForeignKey("conversations.id"), nullable=True, index=True)
    direction: Mapped[str] = mapped_column(String(16), default=MessageDirection.outbound.value)
    message_type: Mapped[str] = mapped_column(String(32), default=MessageType.text.value)
    whatsapp_message_id: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, index=True)
    content: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default=DeliveryStatus.pending.value, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
