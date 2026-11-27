from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.appointment import Appointment
from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import FeedbackRequestStatus
from app.models.message import Message
from app.models.patient import Patient


class AppointmentFeedback(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One feedback request for one completed appointment.

    The public link carries ``token`` only. Patient and appointment ids are not
    part of the link. A second completion reuses this row instead of inserting
    another request.
    """

    __tablename__ = "appointment_feedback"
    __table_args__ = (
        UniqueConstraint("appointment_id", name="uq_appointment_feedback_appointment_id"),
        UniqueConstraint("idempotency_key", name="uq_appointment_feedback_idempotency_key"),
        UniqueConstraint("token", name="uq_appointment_feedback_token"),
        CheckConstraint("rating IS NULL OR (rating >= 1 AND rating <= 5)", name="rating"),
    )

    appointment_id: Mapped[str] = mapped_column(ForeignKey("appointments.id", ondelete="CASCADE"))
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(
        String(32),
        default=FeedbackRequestStatus.scheduled.value,
        index=True,
    )
    idempotency_key: Mapped[str] = mapped_column(String(255))
    token: Mapped[str] = mapped_column(String(128))
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    message_id: Mapped[str | None] = mapped_column(ForeignKey("messages.id"), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    rating_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    comment_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    appointment: Mapped[Appointment] = relationship(back_populates="feedback")
    patient: Mapped[Patient] = relationship()
    message: Mapped[Message | None] = relationship()
