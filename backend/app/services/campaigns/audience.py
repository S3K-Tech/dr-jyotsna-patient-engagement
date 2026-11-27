"""Server-side campaign audience selection.

The browser sends filters and a selection mode. It does not download every patient
in order to select them. Preview counts and the recipient snapshot use this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.appointment import Appointment
from app.models.base import utcnow
from app.models.enums import AppointmentStatus, AudienceType, OptInChannel, PatientStatus
from app.models.patient import Patient, PatientOptIn, PatientSegment, PatientSegmentMembership
from app.services.patients.patient_service import opted_out_phones
from app.services.whatsapp.phone import PhoneNumberError, parse_phone

UPCOMING_STATUSES = (
    AppointmentStatus.scheduled.value,
    AppointmentStatus.confirmed.value,
    AppointmentStatus.rescheduled.value,
)
SEGMENT_SLUGS = {item.value for item in AudienceType if item != AudienceType.all_opted_in}


class AudienceError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class AudienceFilters:
    search: str = ""
    opted_in_only: bool = True
    active_only: bool = True
    segment: str | None = None
    registered_from: date | None = None
    registered_to: date | None = None
    last_visit_from: date | None = None
    last_visit_to: date | None = None
    appointment: str | None = None


@dataclass(frozen=True)
class AudienceSpec:
    mode: str
    patient_ids: tuple[str, ...] = ()
    excluded_patient_ids: tuple[str, ...] = ()
    filters: AudienceFilters = AudienceFilters()


@dataclass(frozen=True)
class Member:
    id: str
    name: str
    phone: str
    status: str
    is_primary: bool
    opted_in: bool
    opted_out: bool


@dataclass(frozen=True)
class AudienceEvaluation:
    matching: int
    eligible_ids: tuple[str, ...]
    opted_out: int
    no_opt_in: int
    inactive: int
    not_primary: int
    invalid_phone: int
    duplicate_phone: int
    items: tuple[dict, ...]
    total: int


def parse_audience_spec(payload: dict) -> AudienceSpec:
    if not isinstance(payload, dict):
        raise AudienceError("Audience selection is missing.")
    mode = str(payload.get("mode") or "").strip()
    if mode not in {"manual", "matching"}:
        raise AudienceError("Choose patients yourself, or select everyone who matches the filters.")
    filters = _parse_filters(payload.get("filters") or {})
    return AudienceSpec(
        mode=mode,
        patient_ids=_id_list(payload.get("patient_ids")),
        excluded_patient_ids=_id_list(payload.get("excluded_patient_ids")),
        filters=filters,
    )


def spec_to_json(spec: AudienceSpec) -> dict:
    filters = spec.filters
    return {
        "mode": spec.mode,
        "patient_ids": list(spec.patient_ids),
        "excluded_patient_ids": list(spec.excluded_patient_ids),
        "filters": {
            "search": filters.search,
            "opted_in_only": filters.opted_in_only,
            "active_only": filters.active_only,
            "segment": filters.segment,
            "registered_from": _date_out(filters.registered_from),
            "registered_to": _date_out(filters.registered_to),
            "last_visit_from": _date_out(filters.last_visit_from),
            "last_visit_to": _date_out(filters.last_visit_to),
            "appointment": filters.appointment,
        },
    }


def stored_spec(raw: dict | None) -> AudienceSpec | None:
    if not raw:
        return None
    return parse_audience_spec(raw)


def evaluate_audience(db: Session, spec: AudienceSpec, *, limit: int = 25, offset: int = 0) -> AudienceEvaluation:
    structural_ids = _structural_ids(db, spec.filters)
    extra_ids = spec.patient_ids if spec.mode == "manual" else ()
    members = _load_members(db, structural_ids, extra_ids)
    by_id = {member.id: member for member in members}
    # Extra manual ids are loaded so a selection survives a later search. They are not part of
    # the filter population that exclusion counts describe.
    structural = [by_id[item] for item in structural_ids if item in by_id]
    matching = [member for member in structural if _passes_toggles(member, spec.filters)]
    selected = _selected_members(spec, matching, by_id)
    reasons = _reasons(selected)
    eligible_ids = tuple(member.id for member in selected if reasons[member.id] is None)

    exclusion_base = structural
    exclusion_reasons = _reasons(exclusion_base)
    counts = _count_reasons(exclusion_reasons)

    ordered = sorted(matching, key=lambda member: (member.name.casefold(), member.id))
    page = ordered[offset:offset + limit] if limit else []
    eligible_set = set(eligible_ids)
    items = tuple(
        {
            "id": member.id,
            "name": member.name,
            "phone_number": member.phone,
            "eligible": member.id in eligible_set,
            "selected": member.id in eligible_set,
            "exclusion": _exclusion_text(exclusion_reasons.get(member.id)),
        }
        for member in page
    )
    return AudienceEvaluation(
        matching=len(matching),
        eligible_ids=eligible_ids,
        opted_out=counts["opted_out"],
        no_opt_in=counts["no_opt_in"],
        inactive=counts["inactive"],
        not_primary=counts["not_primary"],
        invalid_phone=counts["invalid_phone"],
        duplicate_phone=counts["duplicate_phone"],
        items=items,
        total=len(ordered),
    )


def evaluate_members(members: list[Member], spec: AudienceSpec) -> AudienceEvaluation:
    """Classify an in-memory list. Filters other than consent and status are already applied."""
    matching = [member for member in members if _passes_toggles(member, spec.filters)]
    by_id = {member.id: member for member in members}
    selected = _selected_members(spec, matching, by_id)
    reasons = _reasons(selected)
    eligible_ids = tuple(member.id for member in selected if reasons[member.id] is None)
    counts = _count_reasons(_reasons(members))
    return AudienceEvaluation(
        matching=len(matching),
        eligible_ids=eligible_ids,
        opted_out=counts["opted_out"],
        no_opt_in=counts["no_opt_in"],
        inactive=counts["inactive"],
        not_primary=counts["not_primary"],
        invalid_phone=counts["invalid_phone"],
        duplicate_phone=counts["duplicate_phone"],
        items=(),
        total=len(matching),
    )


def preview_payload(evaluation: AudienceEvaluation, *, limit: int, offset: int) -> dict:
    return {
        "matching": evaluation.matching,
        "eligible": len(evaluation.eligible_ids),
        "opted_out": evaluation.opted_out,
        "no_opt_in": evaluation.no_opt_in,
        "inactive": evaluation.inactive,
        "not_primary": evaluation.not_primary,
        "invalid_phone": evaluation.invalid_phone,
        "duplicate_phone": evaluation.duplicate_phone,
        "cost": cost_estimate(len(evaluation.eligible_ids)),
        "items": list(evaluation.items),
        "total": evaluation.total,
        "limit": limit,
        "offset": offset,
    }


def cost_estimate(recipients: int) -> dict:
    """Estimate from configured unit price only. This never calls a billing API."""
    settings = get_settings()
    raw_price = str(getattr(settings, "whatsapp_campaign_unit_price", "") or "").strip()
    currency = str(getattr(settings, "whatsapp_campaign_currency", "") or "").strip().upper()
    unavailable = {
        "available": False,
        "currency": None,
        "unit_price": None,
        "recipients": recipients,
        "total": None,
        "reason": "WhatsApp pricing is not configured.",
    }
    if not raw_price or not currency:
        return unavailable
    try:
        price = Decimal(raw_price)
    except InvalidOperation:
        unavailable["reason"] = "WhatsApp pricing is not a valid amount."
        return unavailable
    if price < 0:
        unavailable["reason"] = "WhatsApp pricing is not a valid amount."
        return unavailable
    total = (price * recipients).quantize(Decimal("0.01"))
    return {
        "available": True,
        "currency": currency,
        "unit_price": format(price.quantize(Decimal("0.01")), "f"),
        "recipients": recipients,
        "total": format(total, "f"),
        "reason": None,
    }


def _selected_members(spec: AudienceSpec, matching: list[Member], by_id: dict[str, Member]) -> list[Member]:
    if spec.mode == "manual":
        chosen = []
        seen: set[str] = set()
        for patient_id in spec.patient_ids:
            if patient_id in seen or patient_id not in by_id:
                continue
            seen.add(patient_id)
            chosen.append(by_id[patient_id])
        return chosen
    excluded = set(spec.excluded_patient_ids)
    return [member for member in matching if member.id not in excluded]


def _reasons(members: list[Member]) -> dict[str, str | None]:
    ordered = sorted(members, key=lambda member: member.id)
    seen_phones: set[str] = set()
    reasons: dict[str, str | None] = {}
    for member in ordered:
        reason = _send_block(member)
        if reason is None:
            try:
                canonical = parse_phone(member.phone).e164
            except PhoneNumberError:
                reason = "invalid_phone"
            else:
                if canonical in seen_phones:
                    reason = "duplicate_phone"
                else:
                    seen_phones.add(canonical)
        reasons[member.id] = reason
    return reasons


def _send_block(member: Member) -> str | None:
    if not member.is_primary:
        return "not_primary"
    if member.status != PatientStatus.active.value:
        return "inactive"
    if member.opted_out:
        return "opted_out"
    if not member.opted_in:
        return "no_opt_in"
    try:
        parse_phone(member.phone)
    except PhoneNumberError:
        return "invalid_phone"
    return None


def _count_reasons(reasons: dict[str, str | None]) -> dict[str, int]:
    counts = {
        "opted_out": 0,
        "no_opt_in": 0,
        "inactive": 0,
        "not_primary": 0,
        "invalid_phone": 0,
        "duplicate_phone": 0,
    }
    for reason in reasons.values():
        if reason in counts:
            counts[reason] += 1
    return counts


def _exclusion_text(reason: str | None) -> str | None:
    labels = {
        "opted_out": "Opted out",
        "no_opt_in": "No WhatsApp opt-in",
        "inactive": "Inactive",
        "not_primary": "Not the WhatsApp contact",
        "invalid_phone": "Invalid or missing phone",
        "duplicate_phone": "Duplicate phone",
    }
    if reason is None:
        return None
    return labels.get(reason, reason)


def _passes_toggles(member: Member, filters: AudienceFilters) -> bool:
    if filters.active_only and member.status != PatientStatus.active.value:
        return False
    if filters.opted_in_only and not member.opted_in:
        return False
    return True


def _structural_ids(db: Session, filters: AudienceFilters) -> list[str]:
    rows = _structural_query(db, filters).with_entities(Patient.id).distinct().all()
    return [row[0] for row in rows]


def _load_members(db: Session, structural_ids: list[str], extra_ids: tuple[str, ...]) -> list[Member]:
    ids = list(dict.fromkeys([*structural_ids, *extra_ids]))
    if not ids:
        return []
    rows = (
        db.query(Patient.id, Patient.name, Patient.phone_number, Patient.status, Patient.is_primary_contact)
        .filter(Patient.id.in_(ids))
        .all()
    )
    opt_rows = (
        db.query(PatientOptIn)
        .filter(
            PatientOptIn.patient_id.in_(ids),
            PatientOptIn.channel == OptInChannel.whatsapp.value,
        )
        .all()
    )
    opt_by_patient = {row.patient_id: row for row in opt_rows}
    phones = opted_out_phones(db, [row.phone_number for row in rows])
    members: list[Member] = []
    for row in rows:
        opt = opt_by_patient.get(row.id)
        own_out = bool(opt and opt.opted_out_at is not None)
        own_in = bool(opt and opt.opted_in and opt.opted_out_at is None)
        phone_out = own_out or row.phone_number in phones
        members.append(
            Member(
                id=row.id,
                name=row.name,
                phone=row.phone_number,
                status=row.status,
                is_primary=bool(row.is_primary_contact),
                opted_in=own_in and not phone_out,
                opted_out=phone_out,
            )
        )
    return members


def _structural_query(db: Session, filters: AudienceFilters):
    query = db.query(Patient)
    search = filters.search.strip()
    if search:
        like = f"%{search}%"
        query = query.filter(or_(Patient.name.ilike(like), Patient.phone_number.ilike(like)))
    if filters.segment:
        query = (
            query.join(PatientSegmentMembership, PatientSegmentMembership.patient_id == Patient.id)
            .join(PatientSegment, PatientSegment.id == PatientSegmentMembership.segment_id)
            .filter(PatientSegment.slug == filters.segment)
        )
    if filters.registered_from is not None:
        query = query.filter(Patient.created_at >= _day_start(filters.registered_from))
    if filters.registered_to is not None:
        query = query.filter(Patient.created_at < _day_end(filters.registered_to))
    if filters.last_visit_from is not None or filters.last_visit_to is not None:
        last_visit = (
            db.query(
                Appointment.patient_id.label("patient_id"),
                func.max(Appointment.start_time).label("last_visit_at"),
            )
            .filter(Appointment.status == AppointmentStatus.completed.value)
            .group_by(Appointment.patient_id)
            .subquery()
        )
        query = query.join(last_visit, last_visit.c.patient_id == Patient.id)
        if filters.last_visit_from is not None:
            query = query.filter(last_visit.c.last_visit_at >= _day_start(filters.last_visit_from))
        if filters.last_visit_to is not None:
            query = query.filter(last_visit.c.last_visit_at < _day_end(filters.last_visit_to))
    upcoming = select(Appointment.patient_id).where(
        Appointment.status.in_(UPCOMING_STATUSES),
        Appointment.start_time > utcnow(),
    )
    if filters.appointment == "upcoming":
        query = query.filter(Patient.id.in_(upcoming))
    elif filters.appointment == "none":
        query = query.filter(~Patient.id.in_(upcoming))
    return query


def _parse_filters(raw: object) -> AudienceFilters:
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise AudienceError("Audience filters are invalid.")
    segment = raw.get("segment")
    segment_slug = str(segment).strip() if segment else ""
    if segment_slug and segment_slug not in SEGMENT_SLUGS:
        raise AudienceError("That patient interest is not available.")
    appointment = raw.get("appointment")
    appointment_value = str(appointment).strip() if appointment else ""
    if appointment_value and appointment_value not in {"upcoming", "none"}:
        raise AudienceError("Appointment filter must be upcoming visits or no upcoming visit.")
    registered_from = _parse_date(raw.get("registered_from"), "Registered from")
    registered_to = _parse_date(raw.get("registered_to"), "Registered to")
    last_visit_from = _parse_date(raw.get("last_visit_from"), "Last visit from")
    last_visit_to = _parse_date(raw.get("last_visit_to"), "Last visit to")
    if registered_from and registered_to and registered_from > registered_to:
        raise AudienceError("Registered from cannot be after registered to.")
    if last_visit_from and last_visit_to and last_visit_from > last_visit_to:
        raise AudienceError("Last visit from cannot be after last visit to.")
    search = raw.get("search") or ""
    if not isinstance(search, str):
        raise AudienceError("Search must be text.")
    return AudienceFilters(
        search=search.strip()[:120],
        opted_in_only=bool(raw.get("opted_in_only", True)),
        active_only=bool(raw.get("active_only", True)),
        segment=segment_slug or None,
        registered_from=registered_from,
        registered_to=registered_to,
        last_visit_from=last_visit_from,
        last_visit_to=last_visit_to,
        appointment=appointment_value or None,
    )


def _parse_date(value: object, label: str) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError as exc:
            raise AudienceError(f"{label} must be a date.") from exc
    raise AudienceError(f"{label} must be a date.")


def _date_out(value: date | None) -> str | None:
    return value.isoformat() if value else None


def _id_list(value: object) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise AudienceError("Patient selection must be a list.")
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in value:
        patient_id = str(item).strip()
        if not patient_id or patient_id in seen:
            continue
        seen.add(patient_id)
        cleaned.append(patient_id)
    return tuple(cleaned)


def _day_start(value: date) -> datetime:
    return datetime(value.year, value.month, value.day, tzinfo=UTC)


def _day_end(value: date) -> datetime:
    return _day_start(value) + timedelta(days=1)
