from typing import Any

from sqlalchemy import JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import TemplateStatus


class WhatsAppTemplate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Local record of a Meta-approved (or pending) WhatsApp template.

    Sending still goes through the Cloud API. This table does not invent delivery.
    """

    __tablename__ = "whatsapp_templates"

    name: Mapped[str] = mapped_column(String(255), index=True)
    language: Mapped[str] = mapped_column(String(16))
    category: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(32), default=TemplateStatus.pending.value, index=True)
    meta_template_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    body_preview: Mapped[str] = mapped_column(Text, default="")
    components: Mapped[Any | None] = mapped_column(JSON, nullable=True)
