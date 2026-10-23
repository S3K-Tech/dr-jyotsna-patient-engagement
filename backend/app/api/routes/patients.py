from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_admin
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
    PatientRead,
    PatientUpdate,
)
from app.services.patients.patient_service import (
    PatientError,
    create_patient,
    designate_primary_contact,
    list_patients,
    patient_filter_options,
    record_opt_in,
    record_opt_out,
    update_patient,
    whatsapp_opt_in,
)
from app.services.whatsapp.phone import PhoneNumberError

router = APIRouter()


def _read(patient: Patient) -> PatientRead:
    consent = whatsapp_opt_in(patient)
    return PatientRead(
        id=patient.id,
        name=patient.name,
        phone_number=patient.phone_number,
        email=patient.email,
        status=patient.status,
        created_at=patient.created_at,
        updated_at=patient.updated_at,
        last_interaction_at=patient.last_interaction_at,
        whatsapp_opt_in=bool(consent and consent.opted_in and consent.opted_out_at is None),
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
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_user),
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
        limit=limit,
        offset=offset,
    )
    return PatientList(items=[_read(row) for row in rows], total=total)


@router.get("/filter-options", response_model=PatientFilterOptions)
def get_filter_options(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_user),
) -> PatientFilterOptions:
    return PatientFilterOptions(**patient_filter_options(db))


@router.post("", response_model=PatientRead, status_code=201)
def post_patient(
    body: PatientCreate,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(get_current_user),
) -> PatientRead:
    try:
        patient = create_patient(
            db,
            name=body.name,
            phone_number=body.phone_number,
            email=body.email,
            segment_slugs=body.segment_slugs,
            opt_in=body.opt_in,
            consent_source=body.consent_source,
            actor_id=user.id,
        )
    except (PatientError, PhoneNumberError) as exc:
        status = getattr(exc, "status_code", 400)
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    return _read(_load(db, patient.id))


@router.get("/{patient_id}", response_model=PatientRead)
def get_patient(
    patient_id: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_user),
) -> PatientRead:
    return _read(_load(db, patient_id))


@router.patch("/{patient_id}", response_model=PatientRead)
def patch_patient(
    patient_id: str,
    body: PatientUpdate,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(get_current_user),
) -> PatientRead:
    patient = _load(db, patient_id)
    try:
        update_patient(
            db,
            patient,
            name=body.name,
            email=body.email,
            status=body.status,
            segment_slugs=body.segment_slugs,
            actor_id=user.id,
        )
    except PatientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _read(_load(db, patient.id))


@router.post("/{patient_id}/opt-in", response_model=PatientRead)
def post_opt_in(
    patient_id: str,
    body: OptInRequest,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(get_current_user),
) -> PatientRead:
    patient = _load(db, patient_id)
    record_opt_in(db, patient, body.consent_source.strip(), user.id)
    db.commit()
    return _read(_load(db, patient.id))


@router.post("/{patient_id}/opt-out", response_model=PatientRead)
def post_opt_out(
    patient_id: str,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(get_current_user),
) -> PatientRead:
    patient = _load(db, patient_id)
    record_opt_out(db, patient, user.id, "admin")
    db.commit()
    return _read(_load(db, patient.id))


@router.post("/{patient_id}/primary-contact", response_model=PatientRead)
def post_primary_contact(
    patient_id: str,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_admin),
) -> PatientRead:
    patient = _load(db, patient_id)
    try:
        designate_primary_contact(db, patient, user.id)
    except PatientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _read(_load(db, patient.id))


@router.get("/{patient_id}/history")
def history(
    patient_id: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_user),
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
