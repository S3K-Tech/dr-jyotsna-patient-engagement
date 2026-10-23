"""Patient records and WhatsApp consent.

A phone number is not consent. Outbound marketing uses active opt-in rows only.
Several patients may share one phone; only the primary contact for that phone owns the
WhatsApp conversation and can be a campaign recipient.
"""

from datetime import datetime

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Query, Session, joinedload

from app.models.base import utcnow
from app.models.enums import AudienceType, ConsentEventType, OptInChannel, PatientSource, PatientStatus
from app.models.patient import (
    Patient,
    PatientConsentEvent,
    PatientOptIn,
    PatientSegment,
    PatientSegmentMembership,
)
from app.services.audit import write_audit
from app.services.whatsapp.phone import normalize_phone

UNKNOWN_VALUE = "unknown"
OPT_OUT_KEYWORDS = {"stop", "unsubscribe", "opt out", "opt-out", "stop all"}
OPT_IN_KEYWORDS = {"start", "subscribe", "opt in", "opt-in", "unstop"}


class PatientError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def keyword_action(text: str) -> str | None:
    normalized = " ".join(text.strip().lower().split())
    if normalized in OPT_OUT_KEYWORDS:
        return "opt_out"
    if normalized in OPT_IN_KEYWORDS:
        return "opt_in"
    return None


def get_patient_by_phone(db: Session, phone: str) -> Patient | None:
    """The primary contact for a phone: the patient a WhatsApp message from that number belongs to."""
    return (
        db.query(Patient)
        .filter(Patient.phone_number == phone, Patient.is_primary_contact.is_(True))
        .one_or_none()
    )


def patients_on_phone(db: Session, phone: str) -> list[Patient]:
    return db.query(Patient).filter(Patient.phone_number == phone).order_by(Patient.created_at.asc()).all()


def whatsapp_opt_in(patient: Patient) -> PatientOptIn | None:
    for row in patient.opt_ins:
        if row.channel == OptInChannel.whatsapp.value:
            return row
    return None


def is_marketing_eligible(patient: Patient) -> bool:
    if patient.status != PatientStatus.active.value or not patient.is_primary_contact:
        return False
    row = whatsapp_opt_in(patient)
    return bool(row and row.opted_in and row.opted_out_at is None)


def phone_has_opt_out(db: Session, phone: str) -> bool:
    """A STOP from a shared phone is recorded on its primary contact but applies to everyone on it."""
    return (
        db.query(PatientOptIn.id)
        .join(Patient, Patient.id == PatientOptIn.patient_id)
        .filter(
            Patient.phone_number == phone,
            PatientOptIn.channel == OptInChannel.whatsapp.value,
            PatientOptIn.opted_out_at.is_not(None),
        )
        .first()
        is not None
    )


def reminder_block_reason(db: Session, patient: Patient | None) -> str | None:
    """Why a service reminder must not go to this patient, or None if it may.

    Reminders do not need a marketing opt-in, but an inactive patient or any opt-out on
    the phone suppresses them. The consent model has one WhatsApp flag, so a STOP stops
    reminders too until the patient opts in again.
    """
    if patient is None:
        return "Patient was not found."
    if patient.status != PatientStatus.active.value:
        return "Patient is inactive, so reminders are suppressed."
    if phone_has_opt_out(db, patient.phone_number):
        return "This WhatsApp number has opted out, so reminders are suppressed."
    return None


def eligible_patients_query(db: Session, audience_type: str) -> Query:
    query = (
        db.query(Patient)
        .join(PatientOptIn, PatientOptIn.patient_id == Patient.id)
        .filter(Patient.status == PatientStatus.active.value)
        .filter(Patient.is_primary_contact.is_(True))
        .filter(PatientOptIn.channel == OptInChannel.whatsapp.value)
        .filter(PatientOptIn.opted_in.is_(True))
        .filter(PatientOptIn.opted_out_at.is_(None))
    )
    if audience_type != AudienceType.all_opted_in.value:
        query = (
            query.join(PatientSegmentMembership, PatientSegmentMembership.patient_id == Patient.id)
            .join(PatientSegment, PatientSegment.id == PatientSegmentMembership.segment_id)
            .filter(PatientSegment.slug == audience_type)
        )
    return query.distinct()


def list_patients(
    db: Session,
    *,
    search: str | None = None,
    status: str | None = None,
    opt_in: str | None = None,
    segment: str | None = None,
    gender: str | None = None,
    city: str | None = None,
    age_min: int | None = None,
    age_max: int | None = None,
    age_unknown: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Patient], int]:
    query = db.query(Patient)
    if search:
        like = f"%{search.strip()}%"
        query = query.filter(or_(Patient.name.ilike(like), Patient.phone_number.ilike(like)))
    if status:
        query = query.filter(Patient.status == status)
    if gender == UNKNOWN_VALUE:
        query = query.filter(Patient.gender.is_(None))
    elif gender:
        query = query.filter(Patient.gender == gender)
    if city == UNKNOWN_VALUE:
        query = query.filter(Patient.city.is_(None))
    elif city and city.strip():
        query = query.filter(func.lower(Patient.city) == city.strip().lower())
    if age_unknown:
        query = query.filter(Patient.age.is_(None))
    else:
        # A range never matches patients whose age is not recorded.
        if age_min is not None:
            query = query.filter(Patient.age >= age_min)
        if age_max is not None:
            query = query.filter(Patient.age <= age_max)
    if segment:
        query = (
            query.join(PatientSegmentMembership, PatientSegmentMembership.patient_id == Patient.id)
            .join(PatientSegment, PatientSegment.id == PatientSegmentMembership.segment_id)
            .filter(PatientSegment.slug == segment)
        )
    if opt_in == "opted_in":
        query = query.join(PatientOptIn, PatientOptIn.patient_id == Patient.id).filter(
            and_(
                PatientOptIn.channel == OptInChannel.whatsapp.value,
                PatientOptIn.opted_in.is_(True),
                PatientOptIn.opted_out_at.is_(None),
            )
        )
    elif opt_in == "opted_out":
        query = query.join(PatientOptIn, PatientOptIn.patient_id == Patient.id).filter(
            PatientOptIn.channel == OptInChannel.whatsapp.value,
            PatientOptIn.opted_out_at.is_not(None),
        )
    elif opt_in == "missing":
        opted = (
            db.query(PatientOptIn.patient_id)
            .filter(
                PatientOptIn.channel == OptInChannel.whatsapp.value,
                PatientOptIn.opted_in.is_(True),
                PatientOptIn.opted_out_at.is_(None),
            )
            .subquery()
        )
        query = query.filter(~Patient.id.in_(opted))

    total = query.with_entities(func.count(func.distinct(Patient.id))).scalar() or 0
    id_rows = (
        query.with_entities(Patient.id, Patient.created_at)
        .distinct()
        .order_by(Patient.created_at.desc(), Patient.id.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    ids = [row[0] for row in id_rows]
    if not ids:
        return [], int(total)
    loaded = (
        db.query(Patient)
        .options(joinedload(Patient.opt_ins), joinedload(Patient.segments))
        .filter(Patient.id.in_(ids))
        .all()
    )
    order = {patient_id: index for index, patient_id in enumerate(ids)}
    loaded.sort(key=lambda patient: order[patient.id])
    return loaded, int(total)


def patient_filter_options(db: Session) -> dict:
    """Values that exist in the data, with counts, so filters offer only real choices."""

    def counted(column) -> list[dict]:
        rows = (
            db.query(column, func.count(Patient.id))
            .filter(column.is_not(None))
            .group_by(column)
            .order_by(func.count(Patient.id).desc(), column.asc())
            .all()
        )
        return [{"value": value, "count": count} for value, count in rows]

    city_rows = (
        db.query(func.min(Patient.city), func.count(Patient.id))
        .filter(Patient.city.is_not(None))
        .group_by(func.lower(Patient.city))
        .order_by(func.min(Patient.city).asc())
        .all()
    )
    genders = counted(Patient.gender)
    unknown_gender = db.query(func.count(Patient.id)).filter(Patient.gender.is_(None)).scalar() or 0
    if unknown_gender:
        genders.append({"value": UNKNOWN_VALUE, "count": unknown_gender})
    age_known, age_min, age_max = (
        db.query(func.count(Patient.age), func.min(Patient.age), func.max(Patient.age)).one()
    )
    total = db.query(func.count(Patient.id)).scalar() or 0
    return {
        "cities": [{"value": value, "count": count} for value, count in city_rows],
        "genders": genders,
        "statuses": counted(Patient.status),
        "age_known": int(age_known or 0),
        "age_unknown": int(total - (age_known or 0)),
        "age_min": age_min,
        "age_max": age_max,
    }


def create_patient(
    db: Session,
    *,
    name: str,
    phone_number: str,
    email: str | None,
    segment_slugs: list[str],
    opt_in: bool,
    consent_source: str | None,
    actor_id: str | None,
) -> Patient:
    phone = normalize_phone(phone_number)
    if patients_on_phone(db, phone):
        raise PatientError("A patient with this phone number already exists.", 409)
    if not opt_in:
        raise PatientError("WhatsApp consent is required to add a patient.")
    if not consent_source or not consent_source.strip():
        raise PatientError("Record where WhatsApp consent was collected.")
    patient = Patient(
        name=name.strip(),
        phone_number=phone,
        email=email,
        status=PatientStatus.active.value,
        is_primary_contact=True,
        source=PatientSource.manual.value,
    )
    db.add(patient)
    db.flush()
    _set_segments(db, patient, segment_slugs)
    record_opt_in(db, patient, consent_source.strip(), actor_id)
    write_audit(
        db,
        action="patient.created",
        entity_type="patient",
        entity_id=patient.id,
        actor_id=actor_id,
        details={"opt_in": True},
    )
    db.commit()
    db.refresh(patient)
    return patient


def update_patient(
    db: Session,
    patient: Patient,
    *,
    name: str | None,
    email: str | None,
    status: str | None,
    segment_slugs: list[str] | None,
    actor_id: str | None,
) -> Patient:
    if name is not None:
        patient.name = name.strip()
    if email is not None:
        patient.email = email or None
    if status is not None:
        patient.status = status
    if segment_slugs is not None:
        _set_segments(db, patient, segment_slugs)
    patient.updated_at = utcnow()
    write_audit(
        db,
        action="patient.updated",
        entity_type="patient",
        entity_id=patient.id,
        actor_id=actor_id,
    )
    db.commit()
    db.refresh(patient)
    return patient


def record_opt_in(db: Session, patient: Patient, consent_source: str, actor_id: str | None) -> PatientOptIn:
    row = _opt_in_row(db, patient)
    now = utcnow()
    row.opted_in = True
    row.consent_source = consent_source
    row.consent_timestamp = now
    row.opted_out_at = None
    row.updated_at = now
    record_consent_event(
        db,
        patient.id,
        ConsentEventType.opt_in.value,
        occurred_at=now,
        source=consent_source,
        actor_id=actor_id,
    )
    write_audit(
        db,
        action="patient.opt_in",
        entity_type="patient",
        entity_id=patient.id,
        actor_id=actor_id,
        details={"channel": OptInChannel.whatsapp.value, "consent_source": consent_source},
    )
    return row


def record_opt_out(db: Session, patient: Patient, actor_id: str | None, source: str) -> PatientOptIn:
    row = _opt_in_row(db, patient)
    now = utcnow()
    row.opted_in = False
    row.opted_out_at = now
    row.updated_at = now
    record_consent_event(
        db,
        patient.id,
        ConsentEventType.opt_out.value,
        occurred_at=now,
        source=source,
        actor_id=actor_id,
    )
    write_audit(
        db,
        action="patient.opt_out",
        entity_type="patient",
        entity_id=patient.id,
        actor_id=actor_id,
        details={"channel": OptInChannel.whatsapp.value, "source": source},
    )
    return row


def record_consent_event(
    db: Session,
    patient_id: str,
    event: str,
    *,
    occurred_at: datetime | None,
    source: str | None = None,
    evidence: str | None = None,
    actor_id: str | None = None,
    import_batch_id: str | None = None,
) -> PatientConsentEvent:
    row = PatientConsentEvent(
        patient_id=patient_id,
        channel=OptInChannel.whatsapp.value,
        event=event,
        occurred_at=occurred_at,
        source=source,
        evidence=evidence,
        actor_id=actor_id,
        import_batch_id=import_batch_id,
        created_at=utcnow(),
    )
    db.add(row)
    return row


def designate_primary_contact(db: Session, patient: Patient, actor_id: str) -> Patient:
    """Make a household member the WhatsApp contact for a phone that has none yet.

    Refused when the phone already has a primary contact: moving an existing conversation
    to another family member is a separate, manual decision.
    """
    if patient.is_primary_contact:
        return patient
    current = get_patient_by_phone(db, patient.phone_number)
    if current is not None:
        raise PatientError(
            "This phone number already has a WhatsApp contact. Changing it would move existing "
            "conversations to another person, so it is not done automatically.",
            409,
        )
    patient.is_primary_contact = True
    patient.updated_at = utcnow()
    write_audit(
        db,
        action="patient.primary_contact_designated",
        entity_type="patient",
        entity_id=patient.id,
        actor_id=actor_id,
    )
    db.commit()
    db.refresh(patient)
    return patient


def _opt_in_row(db: Session, patient: Patient) -> PatientOptIn:
    row = (
        db.query(PatientOptIn)
        .filter(
            PatientOptIn.patient_id == patient.id,
            PatientOptIn.channel == OptInChannel.whatsapp.value,
        )
        .one_or_none()
    )
    if row is None:
        row = PatientOptIn(patient_id=patient.id, channel=OptInChannel.whatsapp.value, opted_in=False)
        db.add(row)
        db.flush()
    return row


def _set_segments(db: Session, patient: Patient, slugs: list[str]) -> None:
    allowed = {item.value for item in AudienceType if item != AudienceType.all_opted_in}
    unknown = [slug for slug in slugs if slug not in allowed]
    if unknown:
        raise PatientError("Unknown audience segment. Do not store medical conditions as segments.")
    db.query(PatientSegmentMembership).filter(PatientSegmentMembership.patient_id == patient.id).delete()
    if not slugs:
        return
    segments = db.query(PatientSegment).filter(PatientSegment.slug.in_(slugs)).all()
    found = {segment.slug for segment in segments}
    missing = [slug for slug in slugs if slug not in found]
    if missing:
        raise PatientError("One or more segments are not configured.")
    for segment in segments:
        db.add(PatientSegmentMembership(patient_id=patient.id, segment_id=segment.id))
