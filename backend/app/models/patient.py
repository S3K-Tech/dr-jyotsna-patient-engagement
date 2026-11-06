from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    event,
    text,
    true,
)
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
    """One person. Family members may share a phone number.

    Exactly one patient per phone may be the primary contact: the WhatsApp conversation,
    inbound routing, and campaigns use that patient. Other patients on the same phone are
    household members and only receive messages about their own appointments.
    """

    __tablename__ = "patients"
    __table_args__ = (
        Index(
            "uq_patients_primary_phone",
            "phone_number",
            unique=True,
            postgresql_where=text("is_primary_contact"),
            sqlite_where=text("is_primary_contact = 1"),
        ),
        # Same person: same phone, folded name, and birth date (blank when no date is recorded).
        # A different name, or the same name with a different birth date, stays a separate record.
        UniqueConstraint("phone_number", "name_key", "birth_key", name="uq_patients_identity"),
        CheckConstraint("age IS NULL OR (age >= 0 AND age <= 130)", name="age_range"),
    )

    name: Mapped[str] = mapped_column(String(255))
    # Folded name and birth date. Blank birth_key means no date of birth was recorded.
    name_key: Mapped[str] = mapped_column(String(255), default="")
    birth_key: Mapped[str] = mapped_column(String(10), default="")
    phone_number: Mapped[str] = mapped_column(String(20), index=True)
    is_primary_contact: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    gender: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # Age in years as written in a source record on age_recorded_on. It is never turned into a date of birth.
    age: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    age_recorded_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    review_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    import_batch_id: Mapped[str | None] = mapped_column(
        ForeignKey("patient_import_batches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(32), default=PatientStatus.active.value, index=True)
    last_interaction_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    opt_ins: Mapped[list["PatientOptIn"]] = relationship(back_populates="patient")
    segments: Mapped[list[PatientSegment]] = relationship(
        secondary="patient_segment_memberships",
        back_populates="patients",
    )


class PatientOptIn(UUIDPrimaryKeyMixin, Base):
    """Current consent state per channel. History lives in PatientConsentEvent."""

    __tablename__ = "patient_opt_ins"
    __table_args__ = (UniqueConstraint("patient_id", "channel"),)

    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(32), default=OptInChannel.whatsapp.value)
    opted_in: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_source: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # When consent was given. For imported consent this is the historical date, never the import date.
    consent_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consent_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    opted_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    import_batch_id: Mapped[str | None] = mapped_column(
        ForeignKey("patient_import_batches.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    patient: Mapped[Patient] = relationship(back_populates="opt_ins")


class PatientConsentEvent(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "patient_consent_events"

    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(32), default=OptInChannel.whatsapp.value)
    event: Mapped[str] = mapped_column(String(48))
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source: Mapped[str | None] = mapped_column(String(120), nullable=True)
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    import_batch_id: Mapped[str | None] = mapped_column(
        ForeignKey("patient_import_batches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


def _sync_patient_name_key(_mapper, _connection, target: Patient) -> None:
    from app.services.patient_import.parsing import name_key

    target.name_key = name_key(target.name or "")
    born = target.date_of_birth
    target.birth_key = born.isoformat() if born is not None else ""


event.listen(Patient, "before_insert", _sync_patient_name_key)
event.listen(Patient, "before_update", _sync_patient_name_key)
