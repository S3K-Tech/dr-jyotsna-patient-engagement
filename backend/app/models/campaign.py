from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import AudienceType, CampaignStatus, CampaignType, DeliveryStatus


class Campaign(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A broadcast to many opted-in patients. Appointment reminders are per-patient and do not use this table."""

    __tablename__ = "campaigns"

    name: Mapped[str] = mapped_column(String(255))
    campaign_type: Mapped[str] = mapped_column(String(32), default=CampaignType.educational.value)
    message_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    # None means "everyone in audience_type"; a list limits the send to those patients (opt-in is still re-checked).
    selected_patient_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # Server-side filters and selection mode. When set, this is the audience the preview and the send share.
    audience_spec: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    content_id: Mapped[str | None] = mapped_column(ForeignKey("contents.id"), nullable=True)
    whatsapp_template_id: Mapped[str | None] = mapped_column(
        ForeignKey("whatsapp_templates.id"),
        nullable=True,
    )
    audience_type: Mapped[str] = mapped_column(String(64), default=AudienceType.all_opted_in.value)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default=CampaignStatus.draft.value, index=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    recipients: Mapped[list["CampaignRecipient"]] = relationship(back_populates="campaign")


class CampaignRecipient(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "campaign_recipients"
    __table_args__ = (UniqueConstraint("campaign_id", "patient_id"),)

    campaign_id: Mapped[str] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    message_id: Mapped[str | None] = mapped_column(ForeignKey("messages.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default=DeliveryStatus.pending.value, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    campaign: Mapped[Campaign] = relationship(back_populates="recipients")
