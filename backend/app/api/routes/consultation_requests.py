from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.admin_user import AdminUser
from app.models.consultation_request import ConsultationRequest
from app.schemas.dto import (
    ConsultationRequestCreate,
    ConsultationRequestList,
    ConsultationRequestRead,
    ConsultationRequestUpdate,
)
from app.services.consultations.consultation_service import (
    ConsultationError,
    create_consultation_request,
    get_consultation_request,
    list_consultation_requests,
    update_consultation_request,
)
from app.services.whatsapp.phone import PhoneNumberError

router = APIRouter()


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        return value.replace(tzinfo=UTC)
    return value


def _read(row: ConsultationRequest) -> ConsultationRequestRead:
    return ConsultationRequestRead(
        id=row.id,
        patient_id=row.patient_id,
        name=row.name,
        phone_number=row.phone_number,
        email=row.email,
        service=row.service,
        concern=row.concern,
        preferred_timing=row.preferred_timing or "",
        source=row.source,
        status=row.status,
        conversation_id=row.conversation_id,
        appointment_id=row.appointment_id,
        notes=row.notes or "",
        created_at=_utc(row.created_at),
        updated_at=_utc(row.updated_at),
    )


def _error(exc: ConsultationError | PhoneNumberError) -> HTTPException:
    status = exc.status_code if isinstance(exc, ConsultationError) else 422
    return HTTPException(status_code=status, detail=str(exc))


def _load(db: Session, request_id: str) -> ConsultationRequest:
    row = get_consultation_request(db, request_id)
    if row is None:
        raise HTTPException(status_code=404, detail="That consultation request was not found.")
    return row


@router.get("", response_model=ConsultationRequestList)
def get_consultation_requests(
    status: str | None = Query(default=None, pattern="^(new|contacted|scheduled|declined|withdrawn)$"),
    source: str | None = Query(default=None, pattern="^(staff|whatsapp|website)$"),
    patient_id: str | None = None,
    search: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_user),
) -> ConsultationRequestList:
    rows, total = list_consultation_requests(
        db,
        status=status,
        source=source,
        patient_id=patient_id,
        search=search,
        limit=limit,
        offset=offset,
    )
    return ConsultationRequestList(items=[_read(row) for row in rows], total=total)


@router.post("", response_model=ConsultationRequestRead, status_code=201)
def post_consultation_request(
    body: ConsultationRequestCreate,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(get_current_user),
) -> ConsultationRequestRead:
    try:
        row = create_consultation_request(
            db,
            patient_id=body.patient_id,
            name=body.name,
            phone_number=body.phone_number,
            email=body.email,
            service=body.service.value if body.service is not None else None,
            concern=body.concern,
            preferred_timing=body.preferred_timing,
            source=body.source.value,
            status=body.status.value,
            conversation_id=body.conversation_id,
            appointment_id=body.appointment_id,
            notes=body.notes,
            actor_id=user.id,
        )
    except (ConsultationError, PhoneNumberError) as exc:
        db.rollback()
        raise _error(exc) from exc
    return _read(row)


@router.get("/{request_id}", response_model=ConsultationRequestRead)
def get_one(
    request_id: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_user),
) -> ConsultationRequestRead:
    return _read(_load(db, request_id))


@router.patch("/{request_id}", response_model=ConsultationRequestRead)
def patch_consultation_request(
    request_id: str,
    body: ConsultationRequestUpdate,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(get_current_user),
) -> ConsultationRequestRead:
    row = _load(db, request_id)
    try:
        updated = update_consultation_request(db, row, body.model_dump(exclude_unset=True), user.id)
    except (ConsultationError, PhoneNumberError) as exc:
        db.rollback()
        raise _error(exc) from exc
    return _read(updated)
