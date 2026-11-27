from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import LifecycleEvent, ReminderStatus
from app.models.message import Message


class AppointmentNotification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One WhatsApp notice for an appointment lifecycle event.

    Duplicate protection is the unique idempotency key. Reschedules include the
    previous and new start instants, so a later move can be sent without repeating
    the notice for an earlier pair of times. Delivery detail lives on Message.
    """

    __tablename__ = "appointment_notifications"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_appointment_notifications_idempotency_key"),
    )

    appointment_id: Mapped[str] = mapped_column(
        ForeignKey("appointments.id", ondelete="CASCADE"),
        index=True,
    )
    event: Mapped[str] = mapped_column(String(32), default=LifecycleEvent.booked.value, index=True)
    status: Mapped[str] = mapped_column(String(32), default=ReminderStatus.scheduled.value, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(255))
    previous_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    new_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    message_id: Mapped[str | None] = mapped_column(ForeignKey("messages.id"), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    message: Mapped[Message | None] = relationship()
