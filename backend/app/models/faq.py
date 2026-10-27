from sqlalchemy import Boolean, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Faq(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Approved answer the WhatsApp assistant may send. Replies are copied from this row."""

    __tablename__ = "faqs"

    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    category: Mapped[str] = mapped_column(String(32), index=True)
    question: Mapped[str] = mapped_column(String(255))
    short_label: Mapped[str] = mapped_column(String(24), default="")
    answer: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text, default="")
    read_more: Mapped[str] = mapped_column(Text, default="")
    verification_required: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    verification_resolved: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    keywords: Mapped[list] = mapped_column(JSON, default=lambda: [])
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    follow_up_slugs: Mapped[list] = mapped_column(JSON, default=lambda: [])
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
