"""Which saved FAQ matched an inbound message, and whether that answer was sent.

The row stores a slug and a result code only. It does not copy the patient's
message or any symptom description.
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin, utcnow


class FaqReplyLog(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "faq_reply_logs"

    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    match_kind: Mapped[str] = mapped_column(String(32))
    match_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    faq_slug: Mapped[str | None] = mapped_column(String(64), nullable=True)
    answer_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
