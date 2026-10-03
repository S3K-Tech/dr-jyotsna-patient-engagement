from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import OptInChannel, PatientStatus


class PatientSegment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Interest or communication preference. Not a diagnosis or condition list."""

    __tablename__ = "patient_segments"

    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    description: Mapped[str] = mapped_column(Text, default="")

    patients: Mapped[list["Patient"]] = relationship(
        secondary="patient_segment_memberships",
        back_populates="segments",
    )


class PatientSegmentMembership(Base):
    __tablename__ = "patient_segment_memberships"
    __table_args__ = (UniqueConstraint("patient_id", "segment_id"),)

    patient_id: Mapped[str] = mapped_column(
        ForeignKey("patients.id", ondelete="CASCADE"),
        primary_key=True,
    )
    segment_id: Mapped[str] = mapped_column(
        ForeignKey("patient_segments.id", ondelete="CASCADE"),
        primary_key=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Patient(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "patients"

    name: Mapped[str] = mapped_column(String(255))
    phone_number: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default=PatientStatus.active.value, index=True)
    last_interaction_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    opt_ins: Mapped[list["PatientOptIn"]] = relationship(back_populates="patient")
    segments: Mapped[list[PatientSegment]] = relationship(
        secondary="patient_segment_memberships",
        back_populates="patients",
    )


class PatientOptIn(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "patient_opt_ins"
    __table_args__ = (UniqueConstraint("patient_id", "channel"),)

    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(32), default=OptInChannel.whatsapp.value)
    opted_in: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_source: Mapped[str | None] = mapped_column(String(120), nullable=True)
    consent_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    opted_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    patient: Mapped[Patient] = relationship(back_populates="opt_ins")
