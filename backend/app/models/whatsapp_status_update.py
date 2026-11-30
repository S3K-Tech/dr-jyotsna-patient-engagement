from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin, utcnow


class WhatsAppStatusUpdate(UUIDPrimaryKeyMixin, Base):
    """Latest Meta delivery webhook for a message id, even if the send row was not saved yet.

    Meta can report delivered or failed before the send request finishes storing the id.
    The row is applied to the message and campaign recipient once that id exists.
    """

    __tablename__ = "whatsapp_status_updates"

    whatsapp_message_id: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(32))
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
