from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import ImportRowResult, ImportStatus


class PatientImportBatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One uploaded spreadsheet. Also the audit record for the import (no patient data here)."""

    __tablename__ = "patient_import_batches"

    file_name: Mapped[str] = mapped_column(String(255))
    file_hash: Mapped[str] = mapped_column(String(64), index=True)
    file_format: Mapped[str] = mapped_column(String(8))
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(32), default=ImportStatus.uploaded.value, index=True)
    uploaded_by: Mapped[str | None] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    source_columns: Mapped[list] = mapped_column(JSON, default=list)
    column_mapping: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    options: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    processed_rows: Mapped[int] = mapped_column(Integer, default=0)
    created_count: Mapped[int] = mapped_column(Integer, default=0)
    updated_count: Mapped[int] = mapped_column(Integer, default=0)
    unchanged_count: Mapped[int] = mapped_column(Integer, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, default=0)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_by: Mapped[str | None] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rolled_back_by: Mapped[str | None] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    rolled_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rollback_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class PatientImportRow(UUIDPrimaryKeyMixin, Base):
    """A staged spreadsheet row. Nothing here touches patients until the batch is committed."""

    __tablename__ = "patient_import_rows"
    __table_args__ = (UniqueConstraint("batch_id", "row_number"),)

    batch_id: Mapped[str] = mapped_column(
        ForeignKey("patient_import_batches.id", ondelete="CASCADE"),
        index=True,
    )
    row_number: Mapped[int] = mapped_column(Integer)
    raw: Mapped[dict] = mapped_column(JSON, default=dict)
    normalized: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    classification: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    issues: Mapped[list] = mapped_column(JSON, default=list)
    consent_action: Mapped[str | None] = mapped_column(String(16), nullable=True)
    phone_key: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    name_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    match_patient_id: Mapped[str | None] = mapped_column(
        ForeignKey("patients.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolution: Mapped[str | None] = mapped_column(String(24), nullable=True)
    result: Mapped[str] = mapped_column(String(16), default=ImportRowResult.pending.value, index=True)
    patient_id: Mapped[str | None] = mapped_column(
        ForeignKey("patients.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    previous: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
