from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_permission
from app.core.database import get_db
from app.models.admin_user import AdminUser
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.patient import Patient
from app.schemas.dto import (
    OptInRead,
    OptInRequest,
    PatientCreate,
    PatientFilterOptions,
    PatientList,
    PatientLookup,
    PatientRead,
    PatientUpdate,
    SendBlockRead,
    SendEligibilityRead,
)
from app.services.patients.patient_service import (
    PatientError,
    SendEligibility,
    admin_opt_in,
    create_patient,
    designate_primary_contact,
    list_patients,
    lookup_same_patient,
    opted_out_phones,
    patient_filter_options,
    record_opt_out,
    send_eligibility,
    update_patient,
    whatsapp_opt_in,
)
from app.services.whatsapp.phone import PhoneNumberError

router = APIRouter()


def _eligibility_read(decision: SendEligibility) -> SendEligibilityRead:
    return SendEligibilityRead(
        consent_state=decision.consent_state,
        phone_opted_out=decision.phone_opted_out,
        opted_out_on_other_record=decision.opted_out_on_other_record,
        campaigns_allowed=decision.campaigns_allowed,
        campaign_blocks=[SendBlockRead(code=item.code, message=item.message) for item in decision.campaign_blocks],
        reminders_allowed=decision.reminders_allowed,
        reminder_blocks=[SendBlockRead(code=item.code, message=item.message) for item in decision.reminder_blocks],
        replies_allowed=decision.replies_allowed,
        reply_blocks=[SendBlockRead(code=item.code, message=item.message) for item in decision.reply_blocks],
    )


def _error(exc: PatientError | PhoneNumberError) -> HTTPException:
    if isinstance(exc, PhoneNumberError):
        return HTTPException(status_code=422, detail=str(exc))
    if exc.code:
        return HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": str(exc), **exc.extra},
        )
    return HTTPException(status_code=exc.status_code, detail=str(exc))


def _read(db: Session, patient: Patient, *, phone_opted_out: bool | None = None) -> PatientRead:
    consent = whatsapp_opt_in(patient)
    decision = send_eligibility(db, patient, phone_opted_out=phone_opted_out)
    return PatientRead(
        id=patient.id,
        name=patient.name,
        phone_number=patient.phone_number,
        email=patient.email,
        status=patient.status,
        created_at=patient.created_at,
        updated_at=patient.updated_at,
        last_interaction_at=patient.last_interaction_at,
        whatsapp_opt_in=decision.consent_state == "opted_in",
        send_eligibility=_eligibility_read(decision),
        is_primary_contact=patient.is_primary_contact,
        date_of_birth=patient.date_of_birth,
        gender=patient.gender,
        age=patient.age,
        age_recorded_on=patient.age_recorded_on,
        address=patient.address,
        city=patient.city,
        source=patient.source,
        review_reason=patient.review_reason,
        segments=[segment.slug for segment in patient.segments],
        consent=None
        if consent is None
        else OptInRead(
            channel=consent.channel,
            opted_in=consent.opted_in,
            consent_source=consent.consent_source,
            consent_timestamp=consent.consent_timestamp,
            opted_out_at=consent.opted_out_at,
        ),
    )


def _load(db: Session, patient_id: str) -> Patient:
    patient = (
        db.query(Patient)
        .options(joinedload(Patient.opt_ins), joinedload(Patient.segments))
        .filter(Patient.id == patient_id)
        .one_or_none()
    )
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient was not found")
    return patient


@router.get("", response_model=PatientList)
def get_patients(
    search: str | None = None,
    status: str | None = None,
    opt_in: str | None = Query(default=None, pattern="^(opted_in|opted_out|missing)$"),
    segment: str | None = None,
    gender: str | None = Query(default=None, pattern="^(male|female|transgender|other|unknown)$"),
    city: str | None = Query(default=None, max_length=120),
    age_min: int | None = Query(default=None, ge=0, le=130),
    age_max: int | None = Query(default=None, ge=0, le=130),
    age_unknown: bool = False,
    campaign_eligible: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("patients.view")),
) -> PatientList:
    if age_min is not None and age_max is not None and age_min > age_max:
        raise HTTPException(status_code=422, detail="Minimum age cannot be greater than maximum age.")
    if age_unknown and (age_min is not None or age_max is not None):
        raise HTTPException(status_code=422, detail="Choose an age range or 'age not recorded', not both.")
    rows, total = list_patients(
        db,
        search=search,
        status=status,
        opt_in=opt_in,
        segment=segment,
        gender=gender,
        city=city,
        age_min=age_min,
        age_max=age_max,
        age_unknown=age_unknown,
        campaign_eligible=campaign_eligible,
        limit=limit,
        offset=offset,
    )
    blocked = opted_out_phones(db, [row.phone_number for row in rows])
    return PatientList(
        items=[_read(db, row, phone_opted_out=row.phone_number in blocked) for row in rows],
        total=total,
    )


@router.get("/filter-options", response_model=PatientFilterOptions)
def get_filter_options(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("patients.view")),
) -> PatientFilterOptions:
    return PatientFilterOptions(**patient_filter_options(db))


@router.get("/lookup", response_model=PatientLookup)
def lookup_patient(
    phone_number: str = Query(min_length=8, max_length=32),
    name: str = Query(min_length=1, max_length=255),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("patients.view")),
) -> PatientLookup:
    try:
        phone, match, existing = lookup_same_patient(db, phone_number, name)
    except (PatientError, PhoneNumberError) as exc:
        raise _error(exc) from exc
    return PatientLookup(
        phone_number=phone,
        patient_id=match.id if match is not None else None,
        name=match.name if match is not None else None,
        others_on_phone=len(existing),
    )


@router.post("", response_model=PatientRead, status_code=201)
def post_patient(
    body: PatientCreate,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("patients.create")),
) -> PatientRead:
    try:
        patient = create_patient(
            db,
            name=body.name,
            given_name=body.given_name,
            surname=body.surname,
            phone_number=body.phone_number,
            email=body.email,
            age=body.age,
            gender=body.gender,
            address=body.address,
            city=body.city,
            segment_slugs=body.segment_slugs,
            opt_in=body.opt_in,
            consent_source=body.consent_source,
            confirm_shared_phone=body.confirm_shared_phone,
            actor_id=user.id,
        )
    except (PatientError, PhoneNumberError) as exc:
        db.rollback()
        raise _error(exc) from exc
    return _read(db, _load(db, patient.id))


@router.get("/{patient_id}", response_model=PatientRead)
def get_patient(
    patient_id: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("patients.view")),
) -> PatientRead:
    return _read(db, _load(db, patient_id))


@router.patch("/{patient_id}", response_model=PatientRead)
def patch_patient(
    patient_id: str,
    body: PatientUpdate,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("patients.edit")),
) -> PatientRead:
    patient = _load(db, patient_id)
    changes = body.model_dump(exclude_unset=True, exclude={"confirm_shared_phone", "expected_updated_at"})
    try:
        update_patient(
            db,
            patient,
            changes,
            actor_id=user.id,
            confirm_shared_phone=body.confirm_shared_phone,
            expected_updated_at=body.expected_updated_at,
        )
    except (PatientError, PhoneNumberError) as exc:
        db.rollback()
        raise _error(exc) from exc
    return _read(db, _load(db, patient.id))


@router.post("/{patient_id}/opt-in", response_model=PatientRead)
def post_opt_in(
    patient_id: str,
    body: OptInRequest,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("patients.edit")),
) -> PatientRead:
    patient = _load(db, patient_id)
    try:
        admin_opt_in(
            db,
            patient,
            consent_source=body.consent_source.strip(),
            actor_id=user.id,
            resubscribe=body.resubscribe,
            evidence=body.evidence,
        )
    except PatientError as exc:
        db.rollback()
        raise _error(exc) from exc
    db.commit()
    return _read(db, _load(db, patient.id))


@router.post("/{patient_id}/opt-out", response_model=PatientRead)
def post_opt_out(
    patient_id: str,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("patients.edit")),
) -> PatientRead:
    patient = _load(db, patient_id)
    record_opt_out(db, patient, user.id, "admin")
    db.commit()
    return _read(db, _load(db, patient.id))


@router.post("/{patient_id}/primary-contact", response_model=PatientRead)
def post_primary_contact(
    patient_id: str,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_permission("patients.edit")),
) -> PatientRead:
    patient = _load(db, patient_id)
    try:
        designate_primary_contact(db, patient, user.id)
    except PatientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _read(db, _load(db, patient.id))


@router.get("/{patient_id}/history")
def history(
    patient_id: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("patients.view")),
) -> dict:
    patient = _load(db, patient_id)
    messages = (
        db.query(Message)
        .filter(Message.patient_id == patient.id)
        .order_by(Message.created_at.desc())
        .limit(100)
        .all()
    )
    conversation = db.query(Conversation).filter(Conversation.patient_id == patient.id).one_or_none()
    thread = []
    if conversation is not None:
        thread = sorted(conversation.messages, key=lambda item: item.created_at, reverse=True)[:100]
    return {
        "messages": [
            {
                "id": item.id,
                "direction": item.direction,
                "message_type": item.message_type,
                "content": item.content,
                "status": item.status,
                "whatsapp_message_id": item.whatsapp_message_id,
                "campaign_id": item.campaign_id,
                "created_at": item.created_at,
                "error_message": item.error_message,
            }
            for item in messages
        ],
        "conversation": [
            {
                "id": item.id,
                "sender": item.sender,
                "content": item.content,
                "ai_generated": item.ai_generated,
                "created_at": item.created_at,
            }
            for item in thread
        ],
    }
