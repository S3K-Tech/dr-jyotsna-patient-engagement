from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class AppointmentTypeSetting(Base):
    """Visit length for one appointment type.

    Buffer columns remain stored. Scheduling ignores them; gaps are manual blocks.

    Buffers are clinic rest time, not part of the visit the patient attends.
    """

    __tablename__ = "appointment_type_settings"

    appointment_type: Mapped[str] = mapped_column(String(64), primary_key=True)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=30)
    buffer_before_minutes: Mapped[int] = mapped_column(Integer, default=60)
    buffer_after_minutes: Mapped[int] = mapped_column(Integer, default=60)


class ScheduleBlock(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A manual unavailable period or a clinic closure. Neither is an appointment."""

    __tablename__ = "schedule_blocks"

    kind: Mapped[str] = mapped_column(String(32), index=True)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(Text, default="")


class ScheduleGuard(Base):
    """One row updated inside each booking transaction so writers serialize.

    PostgreSQL also takes a transaction advisory lock. See availability.lock_schedule.
    """

    __tablename__ = "schedule_guard"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token: Mapped[int] = mapped_column(Integer, default=0)
