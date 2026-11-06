"""Patient records and WhatsApp consent.

A phone number is not consent. Outbound marketing uses active opt-in rows only.
Several patients may share one phone; only the primary contact for that phone owns the
WhatsApp conversation and can be a campaign recipient.
"""

from dataclasses import dataclass, field
from typing import NoReturn
from datetime import UTC, date, datetime

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Query, Session, aliased, joinedload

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
from app.services.patient_import.parsing import name_key
from app.services.whatsapp.phone import normalize_phone

DUPLICATE_PATIENT_MESSAGE = "Patient record already exists. Please open the existing patient profile."

UNKNOWN_VALUE = "unknown"
OPT_OUT_KEYWORDS = {"stop", "unsubscribe", "opt out", "opt-out", "stop all"}
OPT_IN_KEYWORDS = {"start", "subscribe", "opt in", "opt-in", "unstop"}
GENDERS = {"female", "male", "transgender", "other"}
MAX_AGE = 130

REMINDER_INACTIVE = "Patient is inactive, so reminders are suppressed."
REMINDER_OPTED_OUT = "This WhatsApp number has opted out, so reminders are suppressed."
REPLY_OPTED_OUT = (
    "This patient opted out of WhatsApp messages. "
    "A free-form reply cannot be sent until they reply START or staff record a re-subscription."
)
REPLY_PHONE_OPTED_OUT = (
    "Another patient sharing this phone number opted out. "
    "A free-form reply cannot be sent to this number."
)


class PatientError(Exception):
    def __init__(self, message: str, status_code: int = 400, code: str | None = None, extra: dict | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.extra = extra or {}


@dataclass(frozen=True)
class SendBlock:
    code: str
    message: str


@dataclass(frozen=True)
class SendEligibility:
    """The one answer to "may WhatsApp go to this patient?", shared by sending code and the patient page.

    consent_state is what the page shows as WhatsApp consent. A STOP recorded on any patient
    sharing the phone makes it "opted_out", because that is what sending enforces.
    """

    consent_state: str
    phone_opted_out: bool
    opted_out_on_other_record: bool
    campaign_blocks: list[SendBlock] = field(default_factory=list)
    reminder_blocks: list[SendBlock] = field(default_factory=list)
    reply_blocks: list[SendBlock] = field(default_factory=list)

    @property
    def campaigns_allowed(self) -> bool:
        return not self.campaign_blocks

    @property
    def reminders_allowed(self) -> bool:
        return not self.reminder_blocks

    @property
    def replies_allowed(self) -> bool:
        return not self.reply_blocks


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


def lookup_same_patient(db: Session, phone_number: str, name: str) -> tuple[str, Patient | None, list[Patient]]:
    """Find the person this form would duplicate. A different name on the phone is not a duplicate."""
    phone = normalize_phone(phone_number)
    display = " ".join((name or "").split())
    if not display or not any(char.isalpha() for char in display):
        raise PatientError("Enter the patient's name using letters.", 422)
    existing = patients_on_phone(db, phone)
    return phone, _same_patient(existing, display), existing


def whatsapp_opt_in(patient: Patient) -> PatientOptIn | None:
    for row in patient.opt_ins:
        if row.channel == OptInChannel.whatsapp.value:
            return row
    return None


def _opted_out_phones_select(phones: list[str] | None = None):
    holder = aliased(Patient)
    statement = (
        select(holder.phone_number)
        .join(PatientOptIn, PatientOptIn.patient_id == holder.id)
        .where(
            PatientOptIn.channel == OptInChannel.whatsapp.value,
            PatientOptIn.opted_out_at.is_not(None),
        )
    )
    if phones is not None:
        statement = statement.where(holder.phone_number.in_(phones))
    return statement


def phone_has_opt_out(db: Session, phone: str) -> bool:
    """A STOP from a shared phone is recorded on its primary contact but applies to everyone on it."""
    return bool(opted_out_phones(db, [phone]))


def opted_out_phones(db: Session, phones: list[str]) -> set[str]:
    if not phones:
        return set()
    return {row[0] for row in db.execute(_opted_out_phones_select(list(set(phones))).distinct())}


def send_eligibility(db: Session, patient: Patient, *, phone_opted_out: bool | None = None) -> SendEligibility:
    row = whatsapp_opt_in(patient)
    own_opted_out = bool(row and row.opted_out_at is not None)
    own_active = bool(row and row.opted_in and row.opted_out_at is None)
    if phone_opted_out is None:
        phone_opted_out = own_opted_out or phone_has_opt_out(db, patient.phone_number)
    phone_opted_out = phone_opted_out or own_opted_out
    on_other_record = phone_opted_out and not own_opted_out

    if phone_opted_out:
        consent_state = "opted_out"
    elif own_active:
        consent_state = "opted_in"
    else:
        consent_state = "no_opt_in"

    inactive = patient.status != PatientStatus.active.value
    campaign: list[SendBlock] = []
    if own_opted_out:
        campaign.append(SendBlock("opted_out", "This patient opted out of WhatsApp messages."))
    elif on_other_record:
        campaign.append(
            SendBlock(
                "phone_opted_out",
                "Another patient sharing this phone number opted out, and an opt-out applies to the whole number.",
            )
        )
    elif not own_active:
        campaign.append(SendBlock("no_opt_in", "No active WhatsApp opt-in is recorded."))
    if inactive:
        campaign.append(SendBlock("inactive", "Patient status is Inactive. Inactive patients do not receive campaigns."))
    if not patient.is_primary_contact:
        campaign.append(
            SendBlock(
                "not_primary_contact",
                "This patient shares a phone number and is not its WhatsApp contact. Campaigns go to the contact.",
            )
        )

    reminder: list[SendBlock] = []
    if inactive:
        reminder.append(SendBlock("inactive", REMINDER_INACTIVE))
    if phone_opted_out:
        reminder.append(SendBlock("opted_out", REMINDER_OPTED_OUT))

    # Staff/FAQ replies are patient-initiated service messages. A recorded STOP
    # blocks them. Inactive status and a missing marketing opt-in do not: those
    # apply to outreach (campaigns, reminders), not to an open 24-hour window.
    reply: list[SendBlock] = []
    if own_opted_out:
        reply.append(SendBlock("opted_out", REPLY_OPTED_OUT))
    elif on_other_record:
        reply.append(SendBlock("phone_opted_out", REPLY_PHONE_OPTED_OUT))

    return SendEligibility(
        consent_state=consent_state,
        phone_opted_out=phone_opted_out,
        opted_out_on_other_record=on_other_record,
        campaign_blocks=campaign,
        reminder_blocks=reminder,
        reply_blocks=reply,
    )


def reminder_block_reason(db: Session, patient: Patient | None) -> str | None:
    """Why a service reminder must not go to this patient, or None if it may.

    Reminders do not need a marketing opt-in, but an inactive patient or any opt-out on
    the phone suppresses them. The consent model has one WhatsApp flag, so a STOP stops
    reminders too until the patient opts in again.
    """
    if patient is None:
        return "Patient was not found."
    blocks = send_eligibility(db, patient).reminder_blocks
    return blocks[0].message if blocks else None


def reply_block_reason(db: Session, patient: Patient | None) -> str | None:
    """Why a free-form WhatsApp reply must not go to this patient, or None if it may.

    Replies still need an open 24-hour service window; that check lives on the conversation.
    A STOP on this phone is the only consent block. Inactive patients who write in can
    still receive a support reply.
    """
    if patient is None:
        return "Patient was not found."
    blocks = send_eligibility(db, patient).reply_blocks
    return blocks[0].message if blocks else None


def eligible_patients_query(db: Session, audience_type: str) -> Query:
    query = (
        db.query(Patient)
        .join(PatientOptIn, PatientOptIn.patient_id == Patient.id)
        .filter(Patient.status == PatientStatus.active.value)
        .filter(Patient.is_primary_contact.is_(True))
        .filter(PatientOptIn.channel == OptInChannel.whatsapp.value)
        .filter(PatientOptIn.opted_in.is_(True))
        .filter(PatientOptIn.opted_out_at.is_(None))
        .filter(Patient.phone_number.not_in(_opted_out_phones_select()))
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
    campaign_eligible: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Patient], int]:
    query = db.query(Patient)
    if campaign_eligible:
        eligible_ids = eligible_patients_query(db, AudienceType.all_opted_in.value).with_entities(Patient.id)
        query = query.filter(Patient.id.in_(eligible_ids.subquery().select()))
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
    # Same rule as send_eligibility: an opt-out anywhere on the phone counts as opted out.
    if opt_in == "opted_in":
        query = query.join(PatientOptIn, PatientOptIn.patient_id == Patient.id).filter(
            and_(
                PatientOptIn.channel == OptInChannel.whatsapp.value,
                PatientOptIn.opted_in.is_(True),
                PatientOptIn.opted_out_at.is_(None),
                Patient.phone_number.not_in(_opted_out_phones_select()),
            )
        )
    elif opt_in == "opted_out":
        query = query.filter(Patient.phone_number.in_(_opted_out_phones_select()))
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
        query = query.filter(~Patient.id.in_(opted.select())).filter(
            Patient.phone_number.not_in(_opted_out_phones_select())
        )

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


def _clean_text(value: str | None) -> str:
    return " ".join((value or "").split())


def _display_name(name: str | None, given_name: str | None, surname: str | None) -> str:
    """One stored name. Given name and surname win when either was sent; age never becomes a birth date."""
    given = _clean_text(given_name)
    family = _clean_text(surname)
    if given or family:
        if not given:
            raise PatientError("Given name is required.", 422)
        if not any(char.isalpha() for char in given):
            raise PatientError("Enter the patient's given name using letters.", 422)
        display = _clean_text(f"{given} {family}")
    else:
        display = _clean_text(name)
    if not display:
        raise PatientError("Given name is required.", 422)
    if not any(char.isalpha() for char in display):
        raise PatientError("Enter the patient's name using letters.", 422)
    if len(display) > 255:
        raise PatientError("Name is too long.", 422)
    return display


def _name_key(name: str) -> str:
    """Same folding the import uses, so punctuation and spacing cannot create a second person."""
    return name_key(name)


def _same_patient(existing: list[Patient], display: str) -> Patient | None:
    key = _name_key(display)
    return next((item for item in existing if _name_key(item.name) == key), None)


def _raise_phone_conflict(db: Session, phone: str, display: str) -> NoReturn:
    """After a unique-index race, report the row that won. Does not merge or overwrite it."""
    db.rollback()
    existing = patients_on_phone(db, phone)
    same = _same_patient(existing, display)
    if same is not None:
        raise PatientError(
            DUPLICATE_PATIENT_MESSAGE,
            409,
            code="duplicate_patient",
            extra={"patient_id": same.id},
        )
    if existing:
        has_contact = any(item.is_primary_contact for item in existing)
        raise PatientError(
            f"{len(existing)} other patient{'s already use' if len(existing) != 1 else ' already uses'} this phone number. "
            "Confirm that this patient shares it. They will be a household member on that number: "
            "WhatsApp conversations and campaigns stay with the number's WhatsApp contact.",
            409,
            code="shared_phone",
            extra={"patients_on_phone": len(existing), "has_whatsapp_contact": has_contact},
        )
    raise PatientError("This patient could not be saved. Please try again.", 409, code="duplicate_patient")


def _optional_text(value: str | None, *, label: str, limit: int) -> str | None:
    cleaned = _clean_text(value) or None
    if cleaned is not None and len(cleaned) > limit:
        raise PatientError(f"{label} is too long.", 422)
    return cleaned


def create_patient(
    db: Session,
    *,
    name: str | None,
    phone_number: str,
    email: str | None,
    segment_slugs: list[str],
    opt_in: bool,
    consent_source: str | None,
    actor_id: str | None,
    given_name: str | None = None,
    surname: str | None = None,
    age: int | None = None,
    gender: str | None = None,
    address: str | None = None,
    city: str | None = None,
    confirm_shared_phone: bool = False,
) -> Patient:
    """Add one person. The same name on the same phone is refused. A different person needs confirmation.

    Confirmation adds a household member and leaves the number's WhatsApp contact in place.
    Nothing is merged, and WhatsApp consent is written only when opt_in is true.
    """
    display = _display_name(name, given_name, surname)
    phone = normalize_phone(phone_number)
    if gender is not None and gender not in GENDERS:
        raise PatientError("Gender must be female, male, transgender, or other.", 422)
    if age is not None and not 0 <= age <= MAX_AGE:
        raise PatientError(f"Age must be between 0 and {MAX_AGE}.", 422)
    address = (address or "").strip() or None
    if address is not None and len(address) > 1000:
        raise PatientError("Address is too long.", 422)
    city = _optional_text(city, label="City", limit=120)
    source = _clean_text(consent_source) or None
    if opt_in and not source:
        raise PatientError("Record where WhatsApp consent was collected.", 422)

    existing = patients_on_phone(db, phone)
    same = _same_patient(existing, display)
    if same is not None:
        raise PatientError(
            DUPLICATE_PATIENT_MESSAGE,
            409,
            code="duplicate_patient",
            extra={"patient_id": same.id},
        )
    if existing and not confirm_shared_phone:
        has_contact = any(item.is_primary_contact for item in existing)
        raise PatientError(
            f"{len(existing)} other patient{'s already use' if len(existing) != 1 else ' already uses'} this phone number. "
            "Confirm that this patient shares it. They will be a household member on that number: "
            "WhatsApp conversations and campaigns stay with the number's WhatsApp contact.",
            409,
            code="shared_phone",
            extra={"patients_on_phone": len(existing), "has_whatsapp_contact": has_contact},
        )
    if opt_in:
        holders = [
            item
            for item in existing
            if (row := whatsapp_opt_in(item)) is not None and row.opted_out_at is not None
        ]
        if holders:
            raise PatientError(
                f"This phone number opted out on another patient record ({holders[0].name}). "
                "Add this patient without WhatsApp consent, or record a re-subscription on that record first.",
                409,
                code="phone_opted_out_elsewhere",
                extra={"patient_id": holders[0].id},
            )

    patient = Patient(
        name=display,
        phone_number=phone,
        email=email,
        gender=gender,
        age=age,
        age_recorded_on=utcnow().date() if age is not None else None,
        address=address,
        city=city,
        status=PatientStatus.active.value,
        is_primary_contact=not existing,
        source=PatientSource.manual.value,
    )
    db.add(patient)
    try:
        db.flush()
    except IntegrityError:
        _raise_phone_conflict(db, phone, display)
    _set_segments(db, patient, segment_slugs)
    if opt_in and source:
        record_opt_in(db, patient, source, actor_id)
    write_audit(
        db,
        action="patient.created",
        entity_type="patient",
        entity_id=patient.id,
        actor_id=actor_id,
        details={"opt_in": bool(opt_in), "household_member": bool(existing)},
    )
    saved_phone = patient.phone_number
    saved_name = patient.name
    try:
        db.commit()
    except IntegrityError:
        _raise_phone_conflict(db, saved_phone, saved_name)
    db.refresh(patient)
    return patient


def update_patient(
    db: Session,
    patient: Patient,
    changes: dict,
    *,
    actor_id: str | None,
    confirm_shared_phone: bool = False,
    expected_updated_at: datetime | None = None,
) -> Patient:
    """Apply a profile edit. Consent, opt-out history, and import links are never touched here.

    `changes` holds only the fields the caller sent; a None value clears an optional field.
    Moving a patient onto a phone that other patients already use needs confirm_shared_phone,
    and the moved patient joins that phone as a household member, not its WhatsApp contact.
    """
    if expected_updated_at is not None and not _same_instant(patient.updated_at, expected_updated_at):
        raise PatientError(
            "This patient was changed by someone else after you opened the form. Reload and try again.",
            409,
            code="stale",
        )

    changed: list[str] = []
    details: dict = {}

    def assign(attribute: str, value) -> None:
        if getattr(patient, attribute) != value:
            setattr(patient, attribute, value)
            changed.append(attribute)

    if "name" in changes:
        name = (changes["name"] or "").strip()
        if not name:
            raise PatientError("Name is required.", 422)
        others = [item for item in patients_on_phone(db, patient.phone_number) if item.id != patient.id]
        same = _same_patient(others, name)
        if same is not None:
            raise PatientError(
                DUPLICATE_PATIENT_MESSAGE,
                409,
                code="duplicate_patient",
                extra={"patient_id": same.id},
            )
        assign("name", name)
    if "email" in changes:
        assign("email", changes["email"] or None)
    if "gender" in changes:
        gender = changes["gender"] or None
        if gender is not None and gender not in GENDERS:
            raise PatientError("Gender must be female, male, transgender, or other.", 422)
        assign("gender", gender)
    for attribute in ("address", "city"):
        if attribute in changes:
            assign(attribute, (changes[attribute] or "").strip() or None)
    if "date_of_birth" in changes:
        assign("date_of_birth", _valid_date_of_birth(changes["date_of_birth"]))
    if "age" in changes:
        age = changes["age"]
        if age is not None and not 0 <= age <= MAX_AGE:
            raise PatientError(f"Age must be between 0 and {MAX_AGE}.", 422)
        if age != patient.age:
            assign("age", age)
            # Age is a value as of a date; it is never turned into a date of birth.
            patient.age_recorded_on = utcnow().date() if age is not None else None
    if "status" in changes and changes["status"] is not None:
        if changes["status"] not in {item.value for item in PatientStatus}:
            raise PatientError("Status must be active or inactive.", 422)
        previous = patient.status
        assign("status", changes["status"])
        if previous != patient.status:
            details["status"] = {"from": previous, "to": patient.status}
    if "phone_number" in changes:
        _change_phone(db, patient, changes["phone_number"], confirm_shared_phone, changed, details)
    if "segment_slugs" in changes and changes["segment_slugs"] is not None:
        before = sorted(segment.slug for segment in patient.segments)
        after = sorted(set(changes["segment_slugs"]))
        if before != after:
            _set_segments(db, patient, after)
            changed.append("preferences")

    if not changed:
        return patient
    patient.updated_at = utcnow()
    # Field names and non-identifying values only: audit rows must not hold contact details.
    write_audit(
        db,
        action="patient.updated",
        entity_type="patient",
        entity_id=patient.id,
        actor_id=actor_id,
        details={"fields": sorted(changed), **details},
    )
    saved_phone = patient.phone_number
    saved_name = patient.name
    try:
        db.commit()
    except IntegrityError:
        _raise_phone_conflict(db, saved_phone, saved_name)
    db.refresh(patient)
    return patient


def _change_phone(
    db: Session,
    patient: Patient,
    value: str | None,
    confirm_shared_phone: bool,
    changed: list[str],
    details: dict,
) -> None:
    if not value or not str(value).strip():
        raise PatientError("Phone number is required.", 422)
    phone = normalize_phone(str(value))
    if phone == patient.phone_number:
        return
    others = [item for item in patients_on_phone(db, phone) if item.id != patient.id]
    same = _same_patient(others, patient.name)
    if same is not None:
        raise PatientError(
            DUPLICATE_PATIENT_MESSAGE,
            409,
            code="duplicate_patient",
            extra={"patient_id": same.id},
        )
    has_contact = any(item.is_primary_contact for item in others)
    if others and not confirm_shared_phone:
        raise PatientError(
            f"{len(others)} other patient{'s already use' if len(others) != 1 else ' already uses'} this phone number. "
            "Confirm that this patient shares it. They will be a household member on that number: "
            "WhatsApp conversations and campaigns stay with the number's WhatsApp contact.",
            409,
            code="shared_phone",
            extra={"patients_on_phone": len(others), "has_whatsapp_contact": has_contact},
        )
    was_primary = patient.is_primary_contact
    details["phone"] = {"from": _mask(patient.phone_number), "to": _mask(phone)}
    patient.phone_number = phone
    patient.is_primary_contact = not others
    changed.append("phone_number")
    if was_primary != patient.is_primary_contact:
        details["primary_contact"] = {"from": was_primary, "to": patient.is_primary_contact}
    db.flush()


def _valid_date_of_birth(value) -> date | None:
    if value is None:
        return None
    if not isinstance(value, date):
        raise PatientError("Date of birth must be a date.", 422)
    today = utcnow().date()
    if value > today:
        raise PatientError("Date of birth cannot be in the future.", 422)
    if today.year - value.year > MAX_AGE:
        raise PatientError(f"Date of birth cannot be more than {MAX_AGE} years ago.", 422)
    return value


def _mask(phone: str | None) -> str:
    value = phone or ""
    return f"…{value[-4:]}" if len(value) >= 4 else "…"


def _same_instant(left: datetime | None, right: datetime | None) -> bool:
    if left is None or right is None:
        return left is right
    if left.tzinfo is None:
        left = left.replace(tzinfo=UTC)
    if right.tzinfo is None:
        right = right.replace(tzinfo=UTC)
    return left == right


def admin_opt_in(
    db: Session,
    patient: Patient,
    *,
    consent_source: str,
    actor_id: str,
    resubscribe: bool = False,
    evidence: str | None = None,
) -> PatientOptIn:
    """Staff-recorded consent. A STOP is never overridden silently.

    When the patient opted out, the new opt-in must be marked as a re-subscription and say
    how the patient asked for it. When the opt-out sits on another record sharing the phone,
    the re-subscription belongs on that record, because the opt-out covers the whole number.
    """
    holders = [
        item
        for item in patients_on_phone(db, patient.phone_number)
        if item.id != patient.id and (row := whatsapp_opt_in(item)) is not None and row.opted_out_at is not None
    ]
    if holders:
        raise PatientError(
            f"This phone number opted out on another patient record ({holders[0].name}). "
            "Record the patient's re-subscription on that record.",
            409,
            code="phone_opted_out_elsewhere",
            extra={"patient_id": holders[0].id},
        )
    current = whatsapp_opt_in(patient)
    if current is not None and current.opted_out_at is not None:
        cleaned = (evidence or "").strip()
        if not resubscribe or len(cleaned) < 10:
            raise PatientError(
                "This patient opted out. Record a new opt-in only when the patient has asked to receive "
                "WhatsApp messages again, and describe how they asked (for example a signed form or a START reply).",
                409,
                code="resubscribe_required",
            )
        return record_opt_in(
            db,
            patient,
            consent_source,
            actor_id,
            evidence=cleaned,
            resubscribed_from=current.opted_out_at,
        )
    return record_opt_in(db, patient, consent_source, actor_id)


def record_opt_in(
    db: Session,
    patient: Patient,
    consent_source: str,
    actor_id: str | None,
    *,
    evidence: str | None = None,
    resubscribed_from: datetime | None = None,
) -> PatientOptIn:
    row = _opt_in_row(db, patient)
    now = utcnow()
    if resubscribed_from is None and row.opted_out_at is not None:
        resubscribed_from = row.opted_out_at
    row.opted_in = True
    row.consent_source = consent_source
    row.consent_timestamp = now
    row.consent_evidence = evidence
    row.opted_out_at = None
    row.updated_at = now
    record_consent_event(
        db,
        patient.id,
        ConsentEventType.opt_in.value,
        occurred_at=now,
        source=consent_source,
        evidence=evidence,
        actor_id=actor_id,
    )
    details = {"channel": OptInChannel.whatsapp.value, "consent_source": consent_source}
    if resubscribed_from is not None:
        details["resubscribed_after_opt_out_at"] = resubscribed_from.isoformat()
    write_audit(
        db,
        action="patient.opt_in",
        entity_type="patient",
        entity_id=patient.id,
        actor_id=actor_id,
        details=details,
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
