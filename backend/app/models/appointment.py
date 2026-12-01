from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import AppointmentStatus, AppointmentType
from app.models.patient import Patient


class Appointment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A visit booked for one existing patient. Calendar sync is a later phase."""

    __tablename__ = "appointments"

    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    appointment_type: Mapped[str] = mapped_column(String(64), default=AppointmentType.ent_consultation.value)
    # Set only when appointment_type is other. Existing rows stay blank and still read as Other.
    custom_type_name: Mapped[str] = mapped_column(String(80), default="", server_default="")
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), default=AppointmentStatus.scheduled.value, index=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    # Blank on older rows. Readers treat blank as New Clinic without rewriting data.
    clinic_location: Mapped[str] = mapped_column(String(32), default="", server_default="")
    # Filled when Google Calendar integration is connected. Unused in phase 1.
    calendar_event_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    patient: Mapped[Patient] = relationship()
    reminders: Mapped[list["AppointmentReminder"]] = relationship(
        "AppointmentReminder",
        cascade="all, delete-orphan",
    )
    notifications: Mapped[list["AppointmentNotification"]] = relationship(
        "AppointmentNotification",
        cascade="all, delete-orphan",
    )
    feedback: Mapped["AppointmentFeedback | None"] = relationship(
        "AppointmentFeedback",
        back_populates="appointment",
        cascade="all, delete-orphan",
        uselist=False,
    )
