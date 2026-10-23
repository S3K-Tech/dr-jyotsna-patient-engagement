"""Staged historical patient import.

upload -> validate (dry run) -> admin confirms the exact counts -> commit in chunks -> optional rollback.

Upload and validation write only to the staging tables. Patients and consent change only
after confirmation. This module never sends WhatsApp messages, never starts an opt-in
request, and never calls record_opt_in: imported consent is applied by its own rules that
keep historical dates and never override an opt-out.
"""

from __future__ import annotations

import csv
import hashlib
import io
import logging
from collections import Counter, defaultdict
from datetime import UTC, date, datetime

from sqlalchemy import and_, delete, or_, text, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.appointment import Appointment
from app.models.base import utcnow
from app.models.campaign import CampaignRecipient
from app.models.conversation import Conversation
from app.models.enums import (
    ConsentAction,
    ConsentEventType,
    ImportClassification,
    ImportRowResult,
    ImportStatus,
    OptInChannel,
    PatientSource,
    PatientStatus,
)
from app.models.message import Message
from app.models.patient import Patient, PatientConsentEvent, PatientOptIn, PatientSegmentMembership
from app.models.patient_import import PatientImportBatch, PatientImportRow
from app.services.audit import write_audit
from app.services.patient_import.parsing import (
    DATE_ORDERS,
    Issue,
    build_name,
    clean_text,
    name_key,
    CLINIC_TZ,
    parse_address,
    parse_age,
    parse_birth_date,
    parse_city,
    parse_consent,
    parse_email,
    parse_gender,
    read_table,
    safe_file_name,
    suggest_mapping,
    validate_mapping,
)
from app.services.patients.patient_service import phone_has_opt_out, record_consent_event
from app.services.whatsapp.phone import PhoneNumberError, is_indian, parse_phone

logger = logging.getLogger(__name__)

CHUNK_SIZE = 500
EXTRA_CELLS_KEY = "__extra_cells__"
FILL_FIELDS = ("email", "date_of_birth", "age", "gender", "address", "city")
DIFFERENT_DOB = "in_file_same_name_different_dob"
UNDATED_TWIN = "in_file_same_name_dob_missing"
DUPLICATE = "duplicate_in_file"
RESOLVABLE_CONFLICTS = {
    "existing_phone_name_mismatch",
    "existing_same_name_different_dob",
    DIFFERENT_DOB,
    UNDATED_TWIN,
}
RESOLUTIONS = {"skip", "import_as_new", "undecided"}
# "separate_patient" is set only by the reviewed bulk decision; both create a new, flagged patient.
CREATE_RESOLUTIONS = ("import_as_new", "separate_patient")
REVIEW_REASONS = {
    DIFFERENT_DOB: "same_name_phone_different_dob",
    UNDATED_TWIN: "same_name_phone_missing_dob",
    "existing_phone_name_mismatch": "shares_phone_with_existing_patient",
    "existing_same_name_different_dob": "same_name_as_existing_patient",
}
HOUSEHOLD_CONTACT_NAME = "Household WhatsApp contact"
CONTACT_SELF = "self"
CONTACT_PLACEHOLDER = "household_contact"
OPEN_FOR_HASH = {
    ImportStatus.uploaded.value,
    ImportStatus.validated.value,
    ImportStatus.committing.value,
    ImportStatus.committed.value,
    ImportStatus.failed.value,
}


class PatientImportError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def consent_import_enabled() -> bool:
    return get_settings().patient_import_consent_enabled


# ── Upload ────────────────────────────────────────────────────────────────────


def create_batch(db: Session, *, file_name: str, content: bytes, actor_id: str) -> PatientImportBatch:
    digest = hashlib.sha256(content).hexdigest()
    earlier = (
        db.query(PatientImportBatch)
        .filter(PatientImportBatch.file_hash == digest, PatientImportBatch.status.in_(OPEN_FOR_HASH))
        .order_by(PatientImportBatch.created_at.desc())
        .first()
    )
    if earlier is not None:
        raise PatientImportError(
            f"This exact file was already uploaded as import {earlier.id} (status: {earlier.status}). "
            "Open that import instead, or discard it first.",
            409,
        )
    table = read_table(file_name, content)
    batch = PatientImportBatch(
        file_name=safe_file_name(file_name),
        file_hash=digest,
        file_format=table.file_format,
        file_size=len(content),
        status=ImportStatus.uploaded.value,
        uploaded_by=actor_id,
        source_columns=table.headers,
        column_mapping=suggest_mapping(table.headers, consent_import_enabled()),
        options={"date_order": "auto", "allow_international": False},
        total_rows=len(table.rows),
    )
    db.add(batch)
    db.flush()
    payload = []
    for index, cells in enumerate(table.rows):
        raw = dict(zip(table.headers, cells))
        if index in table.extra_cells:
            raw[EXTRA_CELLS_KEY] = True
        payload.append(
            {
                "batch_id": batch.id,
                "row_number": index + 2,
                "raw": raw,
                "issues": [],
                "result": ImportRowResult.pending.value,
            }
        )
    for start in range(0, len(payload), 2000):
        db.bulk_insert_mappings(PatientImportRow, payload[start:start + 2000])
    write_audit(
        db,
        action="patient_import.uploaded",
        entity_type="patient_import",
        entity_id=batch.id,
        actor_id=actor_id,
        details={"file_hash": digest, "file_format": table.file_format, "total_rows": len(table.rows)},
    )
    db.commit()
    db.refresh(batch)
    return batch


# ── Dry run ───────────────────────────────────────────────────────────────────


def validate_batch(
    db: Session,
    batch: PatientImportBatch,
    *,
    mapping: dict[str, str],
    date_order: str,
    allow_international: bool,
    actor_id: str,
) -> PatientImportBatch:
    """Classify every staged row. Reads patients; writes only staging rows and the batch."""
    if batch.status not in {ImportStatus.uploaded.value, ImportStatus.validated.value}:
        raise PatientImportError("Only an uploaded or validated import can be validated.", 409)
    mapping = {target: source for target, source in mapping.items() if source}
    problems = validate_mapping(mapping, batch.source_columns, consent_import_enabled())
    if problems:
        raise PatientImportError(" ".join(problems))
    if date_order not in DATE_ORDERS:
        raise PatientImportError("Date order must be auto, dmy or mdy.")
    options = {"date_order": date_order, "allow_international": allow_international}

    rows = _rows(db, batch.id)
    for row in rows:
        normalized, issues = _normalize(row.raw, mapping, options)
        failed = any(issue.severity == "error" for issue in issues)
        row.normalized = normalized
        row.phone_key = normalized["phone"]
        row.name_key = name_key(normalized["name"]) if normalized["name"] else None
        row.classification = ImportClassification.invalid.value if failed else None
        row.consent_action = None if failed else normalized["consent"]["action"]
        row.match_patient_id = None
        row.resolution = None
        row.issues = [issue.as_dict() for issue in issues]

    _flag_duplicates_in_file(rows)
    _match_existing(db, rows)
    batch.column_mapping = mapping
    batch.options = options
    batch.summary = _summary(rows)
    batch.status = ImportStatus.validated.value
    batch.validated_at = utcnow()
    batch.error_message = None
    write_audit(
        db,
        action="patient_import.validated",
        entity_type="patient_import",
        entity_id=batch.id,
        actor_id=actor_id,
        details=_audit_counts(batch.summary),
    )
    db.commit()
    db.refresh(batch)
    return batch


def _normalize(raw: dict, mapping: dict[str, str], options: dict) -> tuple[dict, list[Issue]]:
    def cell(target: str) -> str | None:
        source = mapping.get(target)
        return clean_text(raw.get(source)) if source else None

    issues: list[Issue] = []
    if raw.get(EXTRA_CELLS_KEY):
        issues.append(
            Issue("extra_cells", "row", "Row has more cells than the header; values may be shifted.", "error")
        )
    name, name_issues = build_name(cell("full_name"), cell("given_name"), cell("surname"))
    issues.extend(name_issues)

    phone: str | None = None
    try:
        parsed = parse_phone(raw.get(mapping["phone"]), "91")
    except PhoneNumberError as exc:
        issues.append(Issue(f"phone_{exc.code}", "phone", str(exc), "error"))
    else:
        phone = parsed.e164
        if "trunk_zero_removed" in parsed.notes:
            issues.append(
                Issue("phone_trunk_zero_removed", "phone", "A leading 0 before the mobile number was removed.", "warning")
            )
        if not is_indian(phone) and not options["allow_international"]:
            issues.append(
                Issue(
                    "phone_not_indian",
                    "phone",
                    "Number has a non-Indian country code. Check it was not entered with the wrong code.",
                    "error",
                )
            )
            phone = None

    order = options["date_order"]
    dob, issue = parse_birth_date(cell("date_of_birth"), order)
    gender, gender_issue = parse_gender(cell("gender"))
    email, email_issue = parse_email(cell("email"))
    address, address_issue = parse_address(cell("address"))
    age, age_issue = parse_age(cell("age"))
    city, city_issue = parse_city(cell("city"))
    issues.extend(
        item for item in (issue, gender_issue, email_issue, address_issue, age_issue, city_issue) if item
    )

    consent, consent_issues = parse_consent(
        cell("consent_status"),
        cell("consent_date"),
        cell("consent_source"),
        cell("consent_evidence"),
        order,
        mapped="consent_status" in mapping,
    )
    issues.extend(consent_issues)
    normalized = {
        "name": name,
        "phone": phone,
        "email": email,
        "date_of_birth": dob.isoformat() if dob else None,
        "gender": gender,
        "address": address,
        "age": age,
        "city": city,
        "consent": consent,
        "changes": [],
        "consent_effect": "none",
        "phone_has_existing": False,
    }
    return normalized, issues


def _add_issue(row: PatientImportRow, code: str, field: str, message: str, severity: str) -> None:
    row.issues = list(row.issues or []) + [
        {"code": code, "field": field, "message": message, "severity": severity}
    ]


def _flag_duplicates_in_file(rows: list[PatientImportRow]) -> None:
    groups: dict[tuple[str, str], list[PatientImportRow]] = defaultdict(list)
    for row in rows:
        if row.classification is None:
            groups[(row.phone_key, row.name_key)].append(row)
    for members in groups.values():
        if len(members) < 2:
            continue
        by_birth: dict[str, list[PatientImportRow]] = defaultdict(list)
        undated: list[PatientImportRow] = []
        for member in members:
            birth = member.normalized["date_of_birth"]
            (by_birth[birth] if birth else undated).append(member)

        if len(by_birth) <= 1:
            # One person: the same name, phone and birth date (or no birth date) repeated.
            dated = next(iter(by_birth.values()), [])
            first = (dated or undated)[0]
            for duplicate in members:
                if duplicate is not first:
                    _mark_duplicate(duplicate, first)
            continue

        numbers = ", ".join(str(member.row_number) for member in members)
        for same in by_birth.values():
            head = same[0]
            head.classification = ImportClassification.conflict.value
            _add_issue(
                head,
                DIFFERENT_DOB,
                "row",
                f"Rows {numbers} share a name and phone but have different dates of birth. "
                "They may be different family members.",
                "conflict",
            )
            for duplicate in same[1:]:
                _mark_duplicate(duplicate, head)
        for member in undated:
            member.classification = ImportClassification.conflict.value
            _add_issue(
                member,
                UNDATED_TWIN,
                "date_of_birth",
                f"Rows {numbers} share a name and phone with different dates of birth, and this row has none, "
                "so it cannot be matched to either. Review it manually.",
                "conflict",
            )


def _mark_duplicate(row: PatientImportRow, original: PatientImportRow) -> None:
    row.classification = ImportClassification.conflict.value
    _add_issue(
        row,
        DUPLICATE,
        "row",
        f"Repeats row {original.row_number} (same name, phone and date of birth, or no date of birth). "
        "Skipped so the patient is not created twice.",
        "conflict",
    )


def _match_existing(db: Session, rows: list[PatientImportRow]) -> None:
    phones = {row.phone_key for row in rows if row.phone_key and row.classification != "invalid"}
    existing = _patients_by_phone(db, phones)
    opted_out_phones = _phones_with_opt_out(db, phones)
    for row in rows:
        if row.classification == ImportClassification.invalid.value:
            continue
        candidates = existing.get(row.phone_key, [])
        normalized = dict(row.normalized)
        normalized["phone_has_existing"] = bool(candidates)
        match: Patient | None = None
        if row.classification is None:
            if not candidates:
                row.classification = ImportClassification.new.value
            else:
                same = [patient for patient in candidates if name_key(patient.name) == row.name_key]
                if len(same) > 1:
                    row.classification = ImportClassification.conflict.value
                    _add_issue(
                        row,
                        "multiple_existing_matches",
                        "row",
                        "More than one existing patient has this name and phone. Merge them before importing.",
                        "conflict",
                    )
                elif len(same) == 1:
                    match = same[0]
                    imported_birth = normalized["date_of_birth"]
                    if match.date_of_birth and imported_birth and match.date_of_birth.isoformat() != imported_birth:
                        row.classification = ImportClassification.conflict.value
                        _add_issue(
                            row,
                            "existing_same_name_different_dob",
                            "date_of_birth",
                            "An existing patient has this name and phone but a different date of birth.",
                            "conflict",
                        )
                        match = None
                    else:
                        row.classification = ImportClassification.safe_update.value
                        row.match_patient_id = match.id
                        normalized["changes"] = [
                            name for name in FILL_FIELDS if normalized.get(name) is not None and _value(match, name) is None
                        ]
                else:
                    whatsapp = any(patient.source == PatientSource.whatsapp.value for patient in candidates)
                    detail = " One of them was created from an incoming WhatsApp message." if whatsapp else ""
                    row.classification = ImportClassification.conflict.value
                    _add_issue(
                        row,
                        "existing_phone_name_mismatch",
                        "phone",
                        "This phone already belongs to an existing patient with a different name. Decide whether "
                        "this is the same person or a household member." + detail,
                        "conflict",
                    )
        normalized["consent_effect"] = _consent_effect(
            normalized["consent"]["action"], match, row.phone_key in opted_out_phones
        )
        if normalized["consent_effect"].startswith("not_applied"):
            _add_issue(
                row,
                "consent_not_applied_opt_out",
                "consent",
                "This number has opted out. The historical consent is kept in history but not applied.",
                "consent",
            )
        row.normalized = normalized


def _consent_effect(action: str, match: Patient | None, phone_opted_out: bool) -> str:
    if action == ConsentAction.grant.value:
        current = _whatsapp_row(match) if match else None
        if phone_opted_out or (current and current.opted_out_at):
            return "not_applied_opt_out"
        if current and current.opted_in:
            return "already_opted_in"
        return "apply"
    if action == ConsentAction.withdraw.value:
        current = _whatsapp_row(match) if match else None
        if current and current.opted_out_at:
            return "already_opted_out"
        return "apply"
    return "none"


def _creates(row: PatientImportRow) -> bool:
    if row.classification == ImportClassification.new.value:
        return True
    return row.classification == ImportClassification.conflict.value and row.resolution in CREATE_RESOLUTIONS


def _codes(row: PatientImportRow) -> set[str]:
    return {issue["code"] for issue in row.issues or []}


def _households(rows: list[PatientImportRow]) -> dict[str, list[PatientImportRow]]:
    """New phone numbers that this import gives to more than one patient."""
    by_phone: dict[str, list[PatientImportRow]] = defaultdict(list)
    for row in rows:
        if _creates(row) and not row.normalized["phone_has_existing"]:
            by_phone[row.phone_key].append(row)
    return {phone: members for phone, members in by_phone.items() if len(members) > 1}


def _household_decision(members: list[PatientImportRow]) -> str | None:
    plans = {row.normalized.get("contact") for row in members}
    if CONTACT_SELF in plans:
        return CONTACT_SELF
    if CONTACT_PLACEHOLDER in plans:
        return CONTACT_PLACEHOLDER
    return None


def _summary(rows: list[PatientImportRow]) -> dict:
    classes = Counter(row.classification for row in rows)
    resolved_new = [
        row for row in rows
        if row.classification == ImportClassification.conflict.value and row.resolution in CREATE_RESOLUTIONS
    ]
    creates = [row for row in rows if row.classification == ImportClassification.new.value] + resolved_new
    updates = [
        row for row in rows
        if row.classification == ImportClassification.safe_update.value
        and (row.normalized["changes"] or row.normalized["consent_effect"] == "apply")
    ]
    unchanged = classes[ImportClassification.safe_update.value] - len(updates)
    written = creates + [row for row in rows if row.classification == ImportClassification.safe_update.value]

    per_phone = Counter(row.phone_key for row in creates)
    shared_rows = sum(1 for row in creates if per_phone[row.phone_key] > 1 or row.normalized["phone_has_existing"])
    households = _households(rows)
    decisions = Counter(_household_decision(members) for members in households.values())
    duplicates = sum(1 for row in rows if DUPLICATE in _codes(row))
    awaiting = sum(
        1 for row in rows
        if row.classification == ImportClassification.conflict.value
        and row.resolution is None
        and DUPLICATE not in _codes(row)
    )
    issue_counts: Counter[str] = Counter()
    warning_rows = 0
    for row in rows:
        codes = {issue["code"] for issue in row.issues or []}
        issue_counts.update(codes)
        if any(issue["severity"] == "warning" for issue in row.issues or []):
            warning_rows += 1
    consent = Counter(row.normalized["consent"]["action"] for row in written)
    effects = Counter(row.normalized["consent_effect"] for row in written)
    return {
        "total": len(rows),
        "new": classes[ImportClassification.new.value],
        "safe_update": classes[ImportClassification.safe_update.value],
        "conflict": classes[ImportClassification.conflict.value],
        "invalid": classes[ImportClassification.invalid.value],
        "resolved_as_new": len(resolved_new),
        "flagged_for_review": len(resolved_new),
        "duplicates_skipped": duplicates,
        "awaiting_decision": awaiting,
        "to_create": len(creates),
        "to_update": len(updates),
        "to_skip": len(rows) - len(written),
        "unchanged": unchanged,
        "rows_with_warnings": warning_rows,
        "consent_grant": consent[ConsentAction.grant.value],
        "consent_withdraw": consent[ConsentAction.withdraw.value],
        "consent_review": consent[ConsentAction.review.value],
        "consent_to_apply": effects["apply"],
        "consent_blocked_by_opt_out": effects["not_applied_opt_out"],
        "shared_phone_rows": shared_rows,
        "households": len(households),
        "households_needing_contact": decisions[None],
        "household_contacts_to_create": decisions[CONTACT_PLACEHOLDER],
        "households_with_member_contact": decisions[CONTACT_SELF],
        "issue_counts": dict(sorted(issue_counts.items())),
    }


# ── Conflict decisions ────────────────────────────────────────────────────────


def resolve_row(
    db: Session, batch: PatientImportBatch, row_id: str, resolution: str, actor_id: str
) -> PatientImportRow:
    if batch.status != ImportStatus.validated.value:
        raise PatientImportError("Conflicts can only be resolved before the import is committed.", 409)
    if resolution not in RESOLUTIONS:
        raise PatientImportError("Choose skip, import_as_new or undecided.")
    row = db.query(PatientImportRow).filter(
        PatientImportRow.id == row_id, PatientImportRow.batch_id == batch.id
    ).one_or_none()
    if row is None:
        raise PatientImportError("That row was not found in this import.", 404)
    if row.classification != ImportClassification.conflict.value:
        raise PatientImportError("Only conflicting rows need a decision.", 409)
    codes = _codes(row)
    if resolution == "import_as_new" and DUPLICATE in codes:
        raise PatientImportError("This row repeats another row and is always skipped so the patient is not duplicated.", 409)
    if resolution == "import_as_new" and not codes & RESOLVABLE_CONFLICTS:
        raise PatientImportError("This conflict cannot be imported as a separate patient. Fix the source file.", 409)
    row.resolution = None if resolution == "undecided" else resolution
    if row.resolution not in CREATE_RESOLUTIONS:
        _set_contact(row, None)
    batch.summary = _summary(_rows(db, batch.id))
    write_audit(
        db,
        action="patient_import.row_resolved",
        entity_type="patient_import",
        entity_id=batch.id,
        actor_id=actor_id,
        details={"row_number": row.row_number, "resolution": resolution},
    )
    db.commit()
    db.refresh(row)
    return row


BULK_SEPARATE_DOB = "different_dob_as_separate"


def bulk_separate_preview(db: Session, batch: PatientImportBatch) -> dict:
    """Which undecided different-birth-date rows the bulk rule would import as separate patients."""
    eligible, held = _bulk_separate_split(db, _rows(db, batch.id))
    return {
        "rule": BULK_SEPARATE_DOB,
        "eligible_rows": len(eligible),
        "eligible_groups": len({(row.phone_key, row.name_key) for row in eligible}),
        "held_for_review": dict(held),
    }


def apply_bulk_separate(db: Session, batch: PatientImportBatch, *, expected_rows: int, actor_id: str) -> dict:
    if batch.status != ImportStatus.validated.value:
        raise PatientImportError("Bulk decisions can only be made before the import is committed.", 409)
    rows = _rows(db, batch.id)
    eligible, held = _bulk_separate_split(db, rows)
    if len(eligible) != expected_rows:
        raise PatientImportError("The number of affected rows has changed. Preview the decision again.", 409)
    for row in eligible:
        row.resolution = "separate_patient"
    batch.summary = _summary(rows)
    details = {"rule": BULK_SEPARATE_DOB, "rows": len(eligible), "held_for_review": dict(held)}
    write_audit(
        db,
        action="patient_import.bulk_resolved",
        entity_type="patient_import",
        entity_id=batch.id,
        actor_id=actor_id,
        details=details,
    )
    db.commit()
    return details


def _bulk_separate_split(db: Session, rows: list[PatientImportRow]) -> tuple[list[PatientImportRow], Counter[str]]:
    candidates = [
        row for row in rows
        if row.classification == ImportClassification.conflict.value
        and row.resolution is None
        and DIFFERENT_DOB in _codes(row)
    ]
    existing = _patients_by_phone(db, {row.phone_key for row in candidates})
    eligible: list[PatientImportRow] = []
    held: Counter[str] = Counter()
    for row in candidates:
        conflicts = {issue["code"] for issue in row.issues or [] if issue["severity"] == "conflict"}
        if row.normalized["phone_has_existing"] or existing.get(row.phone_key):
            held["existing_patient_on_phone"] += 1
        elif conflicts - {DIFFERENT_DOB}:
            held["other_conflict"] += 1
        else:
            eligible.append(row)
    held["missing_birth_date"] = sum(
        1 for row in rows
        if row.classification == ImportClassification.conflict.value
        and row.resolution is None
        and UNDATED_TWIN in _codes(row)
    )
    return eligible, held


# ── WhatsApp contact for shared numbers ───────────────────────────────────────


def _set_contact(row: PatientImportRow, plan: str | None) -> None:
    if (row.normalized or {}).get("contact") == plan:
        return
    normalized = dict(row.normalized or {})
    normalized["contact"] = plan
    row.normalized = normalized


def list_households(
    db: Session, batch: PatientImportBatch, *, undecided_only: bool, limit: int, offset: int
) -> tuple[list[dict], int]:
    households = _households(_rows(db, batch.id))
    items = []
    for phone, members in sorted(households.items(), key=lambda item: item[1][0].row_number):
        decision = _household_decision(members)
        if undecided_only and decision is not None:
            continue
        items.append(
            {
                "phone": phone,
                "decision": decision,
                "members": [
                    {
                        "row_id": row.id,
                        "row_number": row.row_number,
                        "name": row.normalized["name"],
                        "date_of_birth": row.normalized["date_of_birth"],
                        "gender": row.normalized["gender"],
                        "is_contact": row.normalized.get("contact") == CONTACT_SELF,
                        "needs_review": row.resolution in CREATE_RESOLUTIONS,
                    }
                    for row in members
                ],
            }
        )
    return items[offset:offset + limit], len(items)


def set_household_contact(
    db: Session, batch: PatientImportBatch, *, phone: str, row_id: str | None, actor_id: str
) -> dict:
    """Choose the WhatsApp contact for one shared number: a named member, or a separate household contact."""
    if batch.status != ImportStatus.validated.value:
        raise PatientImportError("Contacts can only be chosen before the import is committed.", 409)
    rows = _rows(db, batch.id)
    members = _households(rows).get(phone)
    if not members:
        raise PatientImportError("That number is not shared by patients in this import.", 404)
    if row_id is not None and row_id not in {row.id for row in members}:
        raise PatientImportError("That row is not one of the patients on this number.", 400)
    for row in members:
        if row_id is None:
            _set_contact(row, CONTACT_PLACEHOLDER)
        else:
            _set_contact(row, CONTACT_SELF if row.id == row_id else None)
    batch.summary = _summary(rows)
    write_audit(
        db,
        action="patient_import.household_contact_set",
        entity_type="patient_import",
        entity_id=batch.id,
        actor_id=actor_id,
        details={"mode": "member" if row_id else "household_contact", "members": len(members)},
    )
    db.commit()
    return {"decision": _household_decision(members)}


def bulk_household_preview(db: Session, batch: PatientImportBatch) -> dict:
    undecided = [members for members in _households(_rows(db, batch.id)).values() if _household_decision(members) is None]
    return {"households": len(undecided), "patients": sum(len(members) for members in undecided)}


def apply_bulk_household_contacts(
    db: Session, batch: PatientImportBatch, *, expected_households: int, actor_id: str
) -> dict:
    """Give every undecided shared number a separate household contact. Members never become the contact."""
    if batch.status != ImportStatus.validated.value:
        raise PatientImportError("Contacts can only be chosen before the import is committed.", 409)
    rows = _rows(db, batch.id)
    undecided = [members for members in _households(rows).values() if _household_decision(members) is None]
    if len(undecided) != expected_households:
        raise PatientImportError("The number of affected phone numbers has changed. Preview again.", 409)
    for members in undecided:
        for row in members:
            _set_contact(row, CONTACT_PLACEHOLDER)
    batch.summary = _summary(rows)
    details = {"households": len(undecided), "patients": sum(len(members) for members in undecided)}
    write_audit(
        db,
        action="patient_import.household_contacts_bulk",
        entity_type="patient_import",
        entity_id=batch.id,
        actor_id=actor_id,
        details=details,
    )
    db.commit()
    return details


# ── Commit ────────────────────────────────────────────────────────────────────


def confirm_commit(
    db: Session,
    batch: PatientImportBatch,
    *,
    expected_create: int,
    expected_update: int,
    actor_id: str,
) -> PatientImportBatch:
    """Lock the batch for writing once the admin has confirmed the dry-run counts."""
    resumable = {ImportStatus.failed.value, ImportStatus.committing.value}
    if batch.status not in {ImportStatus.validated.value} | resumable:
        raise PatientImportError("This import is not ready to commit. Validate it first.", 409)
    summary = _summary(_rows(db, batch.id)) if batch.status == ImportStatus.validated.value else batch.summary
    if summary.get("households_needing_contact"):
        raise PatientImportError(
            f"{summary['households_needing_contact']} shared phone numbers have no WhatsApp contact chosen. "
            "Choose one for each before importing.",
            409,
        )
    if summary["to_create"] != expected_create or summary["to_update"] != expected_update:
        raise PatientImportError(
            "The counts you confirmed no longer match this import. Review the dry run again.", 409
        )
    other = (
        db.query(PatientImportBatch.id)
        .filter(
            PatientImportBatch.file_hash == batch.file_hash,
            PatientImportBatch.id != batch.id,
            PatientImportBatch.status.in_([ImportStatus.committing.value, ImportStatus.committed.value]),
        )
        .first()
    )
    if other is not None:
        raise PatientImportError("This file has already been imported.", 409)
    if batch.status == ImportStatus.validated.value:
        summary["planned_rows"] = summary["to_create"] + summary["safe_update"]
        moved = db.execute(
            update(PatientImportBatch)
            .where(PatientImportBatch.id == batch.id, PatientImportBatch.status == ImportStatus.validated.value)
            .values(
                status=ImportStatus.committing.value,
                confirmed_by=actor_id,
                confirmed_at=utcnow(),
                summary=summary,
                updated_at=utcnow(),
            )
        ).rowcount
        if moved != 1:
            db.rollback()
            raise PatientImportError("This import is already being committed.", 409)
        action = "patient_import.confirmed"
    else:
        db.execute(
            update(PatientImportBatch)
            .where(PatientImportBatch.id == batch.id)
            .values(status=ImportStatus.committing.value, error_message=None, updated_at=utcnow())
        )
        action = "patient_import.resumed"
    write_audit(
        db,
        action=action,
        entity_type="patient_import",
        entity_id=batch.id,
        actor_id=actor_id,
        details={"to_create": expected_create, "to_update": expected_update},
    )
    db.commit()
    db.refresh(batch)
    return batch


def run_commit(batch_id: str) -> None:
    db = SessionLocal()
    try:
        commit_batch(db, batch_id)
    finally:
        db.close()


def commit_batch(db: Session, batch_id: str) -> None:
    key = _lock_key(batch_id)
    if not _try_lock(db, key):
        return
    try:
        batch = db.get(PatientImportBatch, batch_id)
        if batch is None or batch.status != ImportStatus.committing.value:
            return
        db.query(PatientImportRow).filter(
            PatientImportRow.batch_id == batch_id,
            PatientImportRow.result == ImportRowResult.pending.value,
            or_(
                PatientImportRow.classification == ImportClassification.invalid.value,
                and_(
                    PatientImportRow.classification == ImportClassification.conflict.value,
                    or_(
                        PatientImportRow.resolution.is_(None),
                        PatientImportRow.resolution.not_in(CREATE_RESOLUTIONS),
                    ),
                ),
            ),
        ).update({"result": ImportRowResult.skipped.value}, synchronize_session=False)
        db.commit()
        household = _household_sizes(db, batch_id)

        while True:
            chunk = (
                db.query(PatientImportRow)
                .filter(
                    PatientImportRow.batch_id == batch_id,
                    PatientImportRow.result == ImportRowResult.pending.value,
                )
                .order_by(PatientImportRow.row_number.asc())
                .limit(CHUNK_SIZE)
                .all()
            )
            if not chunk:
                break
            first, last = chunk[0].row_number, chunk[-1].row_number
            try:
                outcomes = _commit_chunk(db, batch, chunk, household)
                batch.processed_rows += len(chunk)
                batch.created_count += outcomes[ImportRowResult.created.value]
                batch.updated_count += outcomes[ImportRowResult.updated.value]
                batch.unchanged_count += outcomes[ImportRowResult.unchanged.value]
                batch.skipped_count += outcomes[ImportRowResult.skipped.value]
                batch.updated_at = utcnow()
                db.commit()
            except Exception as exc:
                db.rollback()
                _fail_commit(db, batch_id, exc, first, last)
                return

        batch.skipped_count = (
            db.query(PatientImportRow)
            .filter(PatientImportRow.batch_id == batch_id, PatientImportRow.result == ImportRowResult.skipped.value)
            .count()
        )
        batch.status = ImportStatus.committed.value
        batch.committed_at = utcnow()
        write_audit(
            db,
            action="patient_import.committed",
            entity_type="patient_import",
            entity_id=batch.id,
            actor_id=batch.confirmed_by,
            details={
                "file_hash": batch.file_hash,
                "created": batch.created_count,
                "updated": batch.updated_count,
                "unchanged": batch.unchanged_count,
                "skipped": batch.skipped_count,
            },
        )
        db.commit()
    finally:
        _unlock(db, key)


def _fail_commit(db: Session, batch_id: str, exc: Exception, first: int, last: int) -> None:
    # Database errors can echo row values, so only the error type is stored and logged.
    logger.error("Patient import %s failed between rows %s and %s: %s", batch_id, first, last, type(exc).__name__)
    batch = db.get(PatientImportBatch, batch_id)
    if batch is None:
        return
    batch.status = ImportStatus.failed.value
    batch.error_message = (
        f"{type(exc).__name__} while writing rows {first}-{last}. Rows before them were saved. "
        "Confirm again to resume; rows already written are not repeated."
    )
    write_audit(
        db,
        action="patient_import.failed",
        entity_type="patient_import",
        entity_id=batch_id,
        actor_id=batch.confirmed_by,
        details={"error": type(exc).__name__, "first_row": first, "last_row": last},
    )
    db.commit()


def _household_sizes(db: Session, batch_id: str) -> Counter[str]:
    rows = (
        db.query(PatientImportRow.phone_key)
        .filter(
            PatientImportRow.batch_id == batch_id,
            or_(
                PatientImportRow.classification == ImportClassification.new.value,
                and_(
                    PatientImportRow.classification == ImportClassification.conflict.value,
                    PatientImportRow.resolution.in_(CREATE_RESOLUTIONS),
                ),
            ),
        )
        .all()
    )
    return Counter(row[0] for row in rows)


def _commit_chunk(
    db: Session, batch: PatientImportBatch, chunk: list[PatientImportRow], household: Counter[str]
) -> Counter[str]:
    on_phone: dict[str, list[Patient]] = defaultdict(list)
    for patient in db.query(Patient).filter(Patient.phone_number.in_({row.phone_key for row in chunk})).all():
        on_phone[patient.phone_number].append(patient)
    outcomes: Counter[str] = Counter()
    for row in chunk:
        if row.classification == ImportClassification.safe_update.value:
            result = _apply_update(db, batch, row)
        else:
            result = _apply_create(db, batch, row, on_phone, household)
        row.result = result
        row.committed_at = utcnow()
        outcomes[result] += 1
    db.flush()
    return outcomes


def _apply_create(
    db: Session,
    batch: PatientImportBatch,
    row: PatientImportRow,
    on_phone: dict[str, list[Patient]],
    household: Counter[str],
) -> str:
    data = row.normalized
    others = on_phone[row.phone_key]
    if row.classification == ImportClassification.new.value and any(
        patient.import_batch_id != batch.id for patient in others
    ):
        _add_issue(
            row,
            "changed_since_preview",
            "phone",
            "A patient with this phone was added after the dry run, so this row was skipped. Import it again.",
            "conflict",
        )
        return ImportRowResult.skipped.value
    has_contact = any(patient.is_primary_contact for patient in others)
    preexisting = any(patient.import_batch_id != batch.id for patient in others)
    placeholder: Patient | None = None
    if household[row.phone_key] == 1:
        primary = not others
    elif preexisting or has_contact:
        primary = False
    elif data.get("contact") == CONTACT_SELF:
        primary = True
    elif data.get("contact") == CONTACT_PLACEHOLDER:
        primary = False
        placeholder = Patient(
            name=HOUSEHOLD_CONTACT_NAME,
            phone_number=row.phone_key,
            status=PatientStatus.active.value,
            is_primary_contact=True,
            source=PatientSource.household_contact.value,
            review_reason="household_contact",
            import_batch_id=batch.id,
        )
        db.add(placeholder)
        db.flush()
        others.append(placeholder)
    else:
        # Another member of this household is the chosen contact and has not been written yet.
        primary = False
    patient = Patient(
        name=data["name"],
        phone_number=row.phone_key,
        email=data["email"],
        date_of_birth=date.fromisoformat(data["date_of_birth"]) if data["date_of_birth"] else None,
        gender=data["gender"],
        address=data["address"],
        age=data.get("age"),
        age_recorded_on=_age_recorded_on(data.get("age")),
        city=data.get("city"),
        status=PatientStatus.active.value,
        is_primary_contact=primary,
        source=PatientSource.import_.value,
        review_reason=_review_reason(row),
        import_batch_id=batch.id,
    )
    db.add(patient)
    db.flush()
    others.append(patient)
    consent = _apply_consent(db, batch, patient, data["consent"])
    db.flush()
    row.patient_id = patient.id
    row.previous = {"fields": {}, "consent": consent, "updated_at": _iso(patient.updated_at)}
    if placeholder is not None:
        row.previous["household_contact_id"] = placeholder.id
        row.previous["household_contact_updated_at"] = _iso(placeholder.updated_at)
    return ImportRowResult.created.value


def _age_recorded_on(age: int | None) -> date | None:
    return datetime.now(CLINIC_TZ).date() if age is not None else None


def _review_reason(row: PatientImportRow) -> str | None:
    if row.resolution not in CREATE_RESOLUTIONS:
        return None
    codes = _codes(row)
    for code, reason in REVIEW_REASONS.items():
        if code in codes:
            return reason
    return "import_conflict_resolved"


def _apply_update(db: Session, batch: PatientImportBatch, row: PatientImportRow) -> str:
    data = row.normalized
    patient = db.get(Patient, row.match_patient_id) if row.match_patient_id else None
    if patient is None or patient.phone_number != row.phone_key or name_key(patient.name) != row.name_key:
        _add_issue(
            row,
            "changed_since_preview",
            "row",
            "The matching patient changed after the dry run, so this row was skipped. Import it again.",
            "conflict",
        )
        return ImportRowResult.skipped.value
    filled: dict[str, str | int] = {}
    for name in FILL_FIELDS:
        incoming = data.get(name)
        if incoming is None or _value(patient, name) is not None:
            continue
        setattr(patient, name, date.fromisoformat(incoming) if name == "date_of_birth" else incoming)
        filled[name] = incoming
    if "age" in filled and patient.age_recorded_on is None:
        patient.age_recorded_on = _age_recorded_on(filled["age"])
        filled["age_recorded_on"] = patient.age_recorded_on.isoformat()
    if filled:
        patient.updated_at = utcnow()
    consent = _apply_consent(db, batch, patient, data["consent"])
    db.flush()
    row.patient_id = patient.id
    row.previous = {"fields": filled, "consent": consent, "updated_at": _iso(patient.updated_at)}
    return ImportRowResult.updated.value if filled or consent else ImportRowResult.unchanged.value


def _apply_consent(db: Session, batch: PatientImportBatch, patient: Patient, consent: dict) -> dict | None:
    """Apply documented historical consent. Returns the prior state when it changed anything."""
    action = consent["action"]
    if action == ConsentAction.review.value:
        return None
    occurred = datetime.fromisoformat(consent["occurred_at"]) if consent["occurred_at"] else None
    source, evidence = consent["source"], consent["evidence"]
    current = (
        db.query(PatientOptIn)
        .filter(PatientOptIn.patient_id == patient.id, PatientOptIn.channel == OptInChannel.whatsapp.value)
        .one_or_none()
    )

    def history(event: str) -> None:
        record_consent_event(
            db,
            patient.id,
            event,
            occurred_at=occurred,
            source=source,
            evidence=evidence,
            import_batch_id=batch.id,
        )

    if action == ConsentAction.grant.value:
        if phone_has_opt_out(db, patient.phone_number) or (current and current.opted_out_at):
            history(ConsentEventType.historical_opt_in_not_applied.value)
            return None
        if current and current.opted_in:
            history(ConsentEventType.historical_opt_in.value)
            return None
        previous = _snapshot(current)
        if current is None:
            current = PatientOptIn(patient_id=patient.id, channel=OptInChannel.whatsapp.value, opted_in=False)
            db.add(current)
        current.opted_in = True
        current.consent_source = source
        current.consent_timestamp = occurred
        current.consent_evidence = evidence
        current.opted_out_at = None
        history(ConsentEventType.historical_opt_in.value)
    else:
        if current and current.opted_out_at:
            history(ConsentEventType.historical_opt_out.value)
            return None
        previous = _snapshot(current)
        if current is None:
            current = PatientOptIn(patient_id=patient.id, channel=OptInChannel.whatsapp.value, opted_in=False)
            db.add(current)
        current.opted_in = False
        current.opted_out_at = occurred or utcnow()
        if evidence:
            current.consent_evidence = evidence
        history(ConsentEventType.historical_opt_out.value)
    now = utcnow()
    current.import_batch_id = batch.id
    current.updated_at = now
    db.flush()
    previous["applied_at"] = _iso(current.updated_at)
    return previous


def _snapshot(row: PatientOptIn | None) -> dict:
    if row is None:
        return {"existed": False}
    return {
        "existed": True,
        "opted_in": row.opted_in,
        "consent_source": row.consent_source,
        "consent_timestamp": _iso(row.consent_timestamp),
        "consent_evidence": row.consent_evidence,
        "opted_out_at": _iso(row.opted_out_at),
        "import_batch_id": row.import_batch_id,
    }


# ── Rollback, discard, purge ──────────────────────────────────────────────────


def rollback_batch(db: Session, batch: PatientImportBatch, actor_id: str) -> PatientImportBatch:
    """Undo a committed import without touching anything that has been used since.

    Created patients are deleted only if nothing links to them. Filled-in fields and imported
    consent are reverted only if they still hold the imported value. Everything else is kept
    and reported.
    """
    if batch.status not in {ImportStatus.committed.value, ImportStatus.failed.value}:
        raise PatientImportError("Only a committed or failed import can be rolled back.", 409)
    key = _lock_key(batch.id)
    if not _try_lock(db, key):
        raise PatientImportError("This import is busy. Try again in a moment.", 409)
    try:
        tally: Counter[str] = Counter()
        reasons: Counter[str] = Counter()
        rows = (
            db.query(PatientImportRow)
            .filter(
                PatientImportRow.batch_id == batch.id,
                PatientImportRow.result.in_([ImportRowResult.created.value, ImportRowResult.updated.value]),
            )
            .order_by(PatientImportRow.row_number.asc())
            .all()
        )
        for start in range(0, len(rows), CHUNK_SIZE):
            for row in rows[start:start + CHUNK_SIZE]:
                if row.result == ImportRowResult.created.value:
                    outcome, why = _rollback_created(db, batch, row)
                else:
                    outcome, why = _rollback_updated(db, batch, row)
                tally[outcome] += 1
                reasons.update(why)
            db.commit()
        for row in rows:
            contact_id = (row.previous or {}).get("household_contact_id")
            if contact_id:
                outcome, why = _rollback_household_contact(db, batch, contact_id, row.previous)
                tally[outcome] += 1
                reasons.update(why)
        db.commit()
        batch.status = ImportStatus.rolled_back.value
        batch.rolled_back_at = utcnow()
        batch.rolled_back_by = actor_id
        batch.rollback_summary = {"outcomes": dict(tally), "kept_because": dict(reasons)}
        write_audit(
            db,
            action="patient_import.rolled_back",
            entity_type="patient_import",
            entity_id=batch.id,
            actor_id=actor_id,
            details=batch.rollback_summary,
        )
        db.commit()
        db.refresh(batch)
        return batch
    finally:
        _unlock(db, key)


def _rollback_created(db: Session, batch: PatientImportBatch, row: PatientImportRow) -> tuple[str, list[str]]:
    patient = db.get(Patient, row.patient_id) if row.patient_id else None
    if patient is None:
        row.result = ImportRowResult.rolled_back.value
        return "already_removed", []
    reasons = _linked_activity(db, batch, patient, (row.previous or {}).get("updated_at"))
    if reasons:
        row.result = ImportRowResult.preserved.value
        _add_issue(row, "rollback_kept", "row", "Kept during rollback: " + ", ".join(reasons) + ".", "warning")
        return "kept", reasons
    _delete_patient(db, patient)
    row.result = ImportRowResult.rolled_back.value
    return "deleted", []


def _rollback_household_contact(
    db: Session, batch: PatientImportBatch, contact_id: str, previous: dict
) -> tuple[str, list[str]]:
    contact = db.get(Patient, contact_id)
    if contact is None:
        return "household_contact_already_removed", []
    members = db.query(Patient.id).filter(Patient.phone_number == contact.phone_number, Patient.id != contact.id)
    reasons = ["household members kept"] if members.first() is not None else []
    reasons += _linked_activity(db, batch, contact, previous.get("household_contact_updated_at"))
    if reasons:
        return "household_contact_kept", reasons
    _delete_patient(db, contact)
    return "household_contact_deleted", []


def _delete_patient(db: Session, patient: Patient) -> None:
    patient_id = patient.id
    db.expunge(patient)
    db.execute(delete(PatientConsentEvent).where(PatientConsentEvent.patient_id == patient_id))
    db.execute(delete(PatientOptIn).where(PatientOptIn.patient_id == patient_id))
    db.execute(
        update(PatientImportRow)
        .where(or_(PatientImportRow.patient_id == patient_id, PatientImportRow.match_patient_id == patient_id))
        .values(patient_id=None, match_patient_id=None)
    )
    deleted = db.execute(delete(Patient).where(Patient.id == patient_id)).rowcount
    if deleted != 1:
        raise PatientImportError("A patient could not be removed during rollback. Nothing in this chunk was changed.", 409)


def _rollback_updated(db: Session, batch: PatientImportBatch, row: PatientImportRow) -> tuple[str, list[str]]:
    patient = db.get(Patient, row.patient_id) if row.patient_id else None
    if patient is None:
        row.result = ImportRowResult.rolled_back.value
        return "already_removed", []
    previous = row.previous or {}
    kept: list[str] = []
    reverted = False
    for name, imported in (previous.get("fields") or {}).items():
        if _value(patient, name) == imported:
            setattr(patient, name, None)
            reverted = True
        else:
            kept.append(f"{name} edited since import")
    consent = previous.get("consent")
    if consent is not None:
        current = (
            db.query(PatientOptIn)
            .filter(PatientOptIn.patient_id == patient.id, PatientOptIn.channel == OptInChannel.whatsapp.value)
            .one_or_none()
        )
        if current and current.import_batch_id == batch.id and _same_instant(current.updated_at, consent["applied_at"]):
            if consent["existed"]:
                current.opted_in = consent["opted_in"]
                current.consent_source = consent["consent_source"]
                current.consent_timestamp = _parse(consent["consent_timestamp"])
                current.consent_evidence = consent["consent_evidence"]
                current.opted_out_at = _parse(consent["opted_out_at"])
                current.import_batch_id = consent["import_batch_id"]
                current.updated_at = utcnow()
            else:
                db.delete(current)
            record_consent_event(
                db,
                patient.id,
                ConsentEventType.import_rolled_back.value,
                occurred_at=utcnow(),
                source="import rollback",
                import_batch_id=batch.id,
            )
        else:
            kept.append("consent changed since import")
    if reverted:
        patient.updated_at = utcnow()
    row.result = ImportRowResult.preserved.value if kept else ImportRowResult.rolled_back.value
    if kept:
        _add_issue(row, "rollback_kept", "row", "Kept during rollback: " + ", ".join(kept) + ".", "warning")
        return "partly_kept", kept
    return "reverted", []


def _linked_activity(
    db: Session, batch: PatientImportBatch, patient: Patient, recorded_updated_at: str | None
) -> list[str]:
    checks = [
        ("messages", db.query(Message.id).filter(Message.patient_id == patient.id)),
        ("conversation", db.query(Conversation.id).filter(Conversation.patient_id == patient.id)),
        ("appointments", db.query(Appointment.id).filter(Appointment.patient_id == patient.id)),
        ("campaign recipients", db.query(CampaignRecipient.id).filter(CampaignRecipient.patient_id == patient.id)),
        (
            "preferences",
            db.query(PatientSegmentMembership.patient_id).filter(PatientSegmentMembership.patient_id == patient.id),
        ),
        (
            "consent changed outside this import",
            db.query(PatientConsentEvent.id).filter(
                PatientConsentEvent.patient_id == patient.id,
                or_(
                    PatientConsentEvent.import_batch_id.is_(None),
                    PatientConsentEvent.import_batch_id != batch.id,
                ),
            ),
        ),
        (
            "used by another import",
            db.query(PatientImportRow.id).filter(
                PatientImportRow.batch_id != batch.id,
                or_(PatientImportRow.patient_id == patient.id, PatientImportRow.match_patient_id == patient.id),
            ),
        ),
    ]
    reasons = [label for label, query in checks if query.first() is not None]
    if not _same_instant(patient.updated_at, recorded_updated_at):
        reasons.append("edited since import")
    return reasons


def discard_batch(db: Session, batch: PatientImportBatch, actor_id: str) -> PatientImportBatch:
    if batch.status not in {ImportStatus.uploaded.value, ImportStatus.validated.value}:
        raise PatientImportError("Only an import that has not been committed can be discarded.", 409)
    db.execute(delete(PatientImportRow).where(PatientImportRow.batch_id == batch.id))
    batch.status = ImportStatus.discarded.value
    write_audit(
        db,
        action="patient_import.discarded",
        entity_type="patient_import",
        entity_id=batch.id,
        actor_id=actor_id,
        details={"file_hash": batch.file_hash},
    )
    db.commit()
    db.refresh(batch)
    return batch


def purge_staged_values(db: Session, batch: PatientImportBatch, actor_id: str) -> PatientImportBatch:
    """Remove copied spreadsheet values once they are no longer needed. Rollback data is kept."""
    if batch.status not in {ImportStatus.committed.value, ImportStatus.rolled_back.value}:
        raise PatientImportError("Staged values can be removed only after commit or rollback.", 409)
    # Rows imported as separate patients keep their source values so the review flag can be checked later.
    kept = (
        db.query(PatientImportRow)
        .filter(
            PatientImportRow.batch_id == batch.id,
            PatientImportRow.resolution.in_(CREATE_RESOLUTIONS),
            PatientImportRow.result.in_([ImportRowResult.created.value, ImportRowResult.preserved.value]),
        )
        .count()
    )
    db.execute(
        update(PatientImportRow)
        .where(
            PatientImportRow.batch_id == batch.id,
            or_(
                PatientImportRow.resolution.is_(None),
                PatientImportRow.resolution.not_in(CREATE_RESOLUTIONS),
                PatientImportRow.result.not_in([ImportRowResult.created.value, ImportRowResult.preserved.value]),
            ),
        )
        .values(raw={}, normalized=None, name_key=None)
    )
    write_audit(
        db,
        action="patient_import.staging_purged",
        entity_type="patient_import",
        entity_id=batch.id,
        actor_id=actor_id,
        details={"rows_kept_for_review": kept},
    )
    db.commit()
    db.refresh(batch)
    return batch


# ── Review helpers ────────────────────────────────────────────────────────────


def list_rows(
    db: Session,
    batch: PatientImportBatch,
    *,
    classification: str | None,
    issue: str | None,
    limit: int,
    offset: int,
    view: str | None = None,
) -> tuple[list[PatientImportRow], int]:
    query = db.query(PatientImportRow).filter(PatientImportRow.batch_id == batch.id)
    if classification:
        query = query.filter(PatientImportRow.classification == classification)
    rows = query.order_by(PatientImportRow.row_number.asc()).all()
    if issue:
        rows = [row for row in rows if any(item["code"] == issue for item in row.issues or [])]
    if view:
        rows = [row for row in rows if _in_view(row, view)]
    return rows[offset:offset + limit], len(rows)


ROW_VIEWS = ("awaiting", "duplicates", "separate", "skipped")
REPORT_KINDS = ("issues", "skipped", "review")


def _skipped(row: PatientImportRow) -> bool:
    if row.result == ImportRowResult.skipped.value:
        return True
    if row.result != ImportRowResult.pending.value:
        return False
    if row.classification == ImportClassification.invalid.value:
        return True
    return row.classification == ImportClassification.conflict.value and row.resolution not in CREATE_RESOLUTIONS


def _in_view(row: PatientImportRow, view: str) -> bool:
    codes = _codes(row)
    if view == "awaiting":
        return row.classification == ImportClassification.conflict.value and row.resolution is None and DUPLICATE not in codes
    if view == "duplicates":
        return DUPLICATE in codes
    if view == "separate":
        return row.resolution in CREATE_RESOLUTIONS
    if view == "skipped":
        return _skipped(row)
    return True


def report_csv(db: Session, batch: PatientImportBatch, kind: str = "issues") -> str:
    """Rows for review with only the mapped source columns.

    issues: invalid, conflicting and warning rows. skipped: rows that are (or will be) left out.
    review: rows imported as separate patients that carry a review flag.
    """
    columns = list(dict.fromkeys((batch.column_mapping or {}).values()))
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["row_number", "classification", "decision", "issue_codes", "issue_details", *columns])
    for row in _rows(db, batch.id):
        issues = [item for item in row.issues or [] if item["severity"] != "consent"]
        if kind == "skipped" and not _skipped(row):
            continue
        if kind == "review" and not _in_view(row, "separate"):
            continue
        if kind == "issues" and row.classification not in {"invalid", "conflict"} and not issues:
            continue
        writer.writerow(
            [
                row.row_number,
                row.classification or "",
                row.resolution or "",
                ";".join(item["code"] for item in issues),
                " | ".join(item["message"] for item in issues),
                *[_spreadsheet_safe((row.raw or {}).get(column, "")) for column in columns],
            ]
        )
    return out.getvalue()


def _spreadsheet_safe(value) -> str:
    text_value = "" if value is None else str(value)
    if text_value[:1] in {"=", "+", "-", "@", "\t", "\r"}:
        return "'" + text_value
    return text_value


# ── Small helpers ─────────────────────────────────────────────────────────────


def _rows(db: Session, batch_id: str) -> list[PatientImportRow]:
    return (
        db.query(PatientImportRow)
        .filter(PatientImportRow.batch_id == batch_id)
        .order_by(PatientImportRow.row_number.asc())
        .all()
    )


def _patients_by_phone(db: Session, phones: set[str]) -> dict[str, list[Patient]]:
    found: dict[str, list[Patient]] = defaultdict(list)
    ordered = sorted(phones)
    for start in range(0, len(ordered), 500):
        for patient in db.query(Patient).filter(Patient.phone_number.in_(ordered[start:start + 500])).all():
            found[patient.phone_number].append(patient)
    return found


def _phones_with_opt_out(db: Session, phones: set[str]) -> set[str]:
    found: set[str] = set()
    ordered = sorted(phones)
    for start in range(0, len(ordered), 500):
        rows = (
            db.query(Patient.phone_number)
            .join(PatientOptIn, PatientOptIn.patient_id == Patient.id)
            .filter(
                Patient.phone_number.in_(ordered[start:start + 500]),
                PatientOptIn.channel == OptInChannel.whatsapp.value,
                PatientOptIn.opted_out_at.is_not(None),
            )
            .all()
        )
        found.update(row[0] for row in rows)
    return found


def _whatsapp_row(patient: Patient | None) -> PatientOptIn | None:
    if patient is None:
        return None
    for row in patient.opt_ins:
        if row.channel == OptInChannel.whatsapp.value:
            return row
    return None


def _value(patient: Patient, name: str):
    value = getattr(patient, name)
    return value.isoformat() if isinstance(value, date) else value


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.isoformat()


def _parse(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _same_instant(current: datetime | None, recorded: str | None) -> bool:
    if current is None or recorded is None:
        return current is None and recorded is None
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    return current == datetime.fromisoformat(recorded)


def _audit_counts(summary: dict) -> dict:
    return {key: value for key, value in summary.items() if key != "issue_counts"}


def _lock_key(batch_id: str) -> int:
    digest = hashlib.sha256(f"patient_import:{batch_id}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") & 0x7FFFFFFFFFFFFFFF


def _try_lock(db: Session, key: int) -> bool:
    bind = db.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return True
    return bool(db.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": key}).scalar())


def _unlock(db: Session, key: int) -> None:
    bind = db.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return
    db.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": key})
    db.commit()
