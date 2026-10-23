"""Fill age and city on patients from the staged rows of the import that created them.

For imports committed before patients had age and city columns. Reads only staged values
already in the database: no file is re-imported, no patient is created or deleted, only blank
fields are filled, and updated_at is left alone so "Undo import" still recognises the
patients as unedited. Consent and opt-outs are not touched.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.enums import ImportRowResult, ImportStatus
from app.models.patient import Patient
from app.models.patient_import import PatientImportBatch, PatientImportRow
from app.services.audit import write_audit
from app.services.patient_import.parsing import (
    AGE_HEADERS,
    CLINIC_TZ,
    clean_text,
    header_key,
    name_key,
    parse_age,
    parse_city,
)

CITY_HEADERS = frozenset({"city", "town"})


@dataclass
class BackfillReport:
    batches: int = 0
    rows_checked: int = 0
    age_filled: int = 0
    city_filled: int = 0
    outcomes: Counter[str] = field(default_factory=Counter)

    def as_dict(self) -> dict:
        return {
            "batches": self.batches,
            "rows_checked": self.rows_checked,
            "age_filled": self.age_filled,
            "city_filled": self.city_filled,
            "outcomes": dict(sorted(self.outcomes.items())),
        }


def _column(batch: PatientImportBatch, target: str, headers: frozenset[str]) -> str | None:
    mapped = (batch.column_mapping or {}).get(target)
    if mapped:
        return mapped
    matches = [column for column in batch.source_columns or [] if header_key(column) in headers]
    return matches[0] if len(matches) == 1 else None


def backfill_age_and_city(db: Session, *, apply: bool, actor_id: str | None = None) -> BackfillReport:
    report = BackfillReport()
    batches = (
        db.query(PatientImportBatch)
        .filter(PatientImportBatch.status == ImportStatus.committed.value)
        .order_by(PatientImportBatch.committed_at.asc())
        .all()
    )
    for batch in batches:
        age_column = _column(batch, "age", AGE_HEADERS)
        city_column = _column(batch, "city", CITY_HEADERS)
        if age_column is None and city_column is None:
            report.outcomes["batch_without_age_or_city_column"] += 1
            continue
        report.batches += 1
        committed = batch.committed_at or batch.confirmed_at or batch.created_at
        recorded_on = committed.astimezone(CLINIC_TZ).date() if committed.tzinfo else committed.date()
        rows = (
            db.query(PatientImportRow)
            .filter(
                PatientImportRow.batch_id == batch.id,
                PatientImportRow.result == ImportRowResult.created.value,
                PatientImportRow.patient_id.is_not(None),
            )
            .order_by(PatientImportRow.row_number.asc())
            .all()
        )
        for row in rows:
            report.rows_checked += 1
            raw = row.raw or {}
            if not raw:
                report.outcomes["staged_values_removed"] += 1
                continue
            patient = db.get(Patient, row.patient_id)
            if patient is None or patient.import_batch_id != batch.id:
                report.outcomes["patient_not_from_this_import"] += 1
                continue
            if row.name_key and name_key(patient.name) != row.name_key:
                report.outcomes["patient_renamed_since_import"] += 1
                continue
            if patient.phone_number != row.phone_key:
                report.outcomes["patient_phone_changed_since_import"] += 1
                continue
            values: dict = {}
            if age_column and patient.age is None:
                age, issue = parse_age(clean_text(raw.get(age_column)))
                if issue:
                    report.outcomes[issue.code] += 1
                elif age is None:
                    report.outcomes["age_blank_in_file"] += 1
                else:
                    values["age"] = age
                    values["age_recorded_on"] = recorded_on
            elif age_column:
                report.outcomes["age_already_set"] += 1
            if city_column and patient.city is None:
                city, issue = parse_city(clean_text(raw.get(city_column)))
                if issue:
                    report.outcomes[issue.code] += 1
                elif city is None:
                    report.outcomes["city_blank_in_file"] += 1
                else:
                    values["city"] = city
            elif city_column:
                report.outcomes["city_already_set"] += 1
            if not values:
                continue
            report.age_filled += "age" in values
            report.city_filled += "city" in values
            if apply:
                db.execute(
                    update(Patient)
                    .where(Patient.id == patient.id)
                    .values(**values, updated_at=Patient.updated_at)
                    .execution_options(synchronize_session=False)
                )
    if apply:
        write_audit(
            db,
            action="patient_import.demographics_backfilled",
            entity_type="patient_import",
            entity_id=None,
            actor_id=actor_id,
            details={**report.as_dict(), "ran_at": datetime.now(CLINIC_TZ).isoformat()},
        )
        db.commit()
    else:
        db.rollback()
    return report
