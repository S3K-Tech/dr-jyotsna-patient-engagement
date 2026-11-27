from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import ReminderStatus, ReminderWindow
from app.models.message import Message


class AppointmentReminder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One WhatsApp utility reminder window for a single appointment.

    Duplicate protection is the unique (appointment_id, window) pair plus
    Message.idempotency_key, which includes the window and the due time.
    Rescheduling updates these same rows instead of inserting another pair.
    """

    __tablename__ = "appointment_reminders"
    __table_args__ = (
        UniqueConstraint("appointment_id", "window", name="uq_appointment_reminders_appointment_window"),
    )

    appointment_id: Mapped[str] = mapped_column(
        ForeignKey("appointments.id", ondelete="CASCADE"),
        index=True,
    )
    window: Mapped[str] = mapped_column(String(16), default=ReminderWindow.hours_24.value)
    status: Mapped[str] = mapped_column(String(32), default=ReminderStatus.scheduled.value, index=True)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    message_id: Mapped[str | None] = mapped_column(ForeignKey("messages.id"), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    message: Mapped[Message | None] = relationship()
