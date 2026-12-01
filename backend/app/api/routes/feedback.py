from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models.admin_user import AdminUser
from app.models.appointment_feedback import AppointmentFeedback
from app.schemas.dto import FeedbackList, FeedbackRead, FeedbackSubmit, FeedbackSummaryRead
from app.services.appointments.feedback_page import render_feedback_message, render_feedback_page
from app.services.appointments.feedback_service import (
    ALREADY,
    RECEIVED,
    FeedbackError,
    delivery_status,
    feedback_page_state,
    list_feedback,
    submit_feedback,
)

router = APIRouter()
public_router = APIRouter()


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        return value.replace(tzinfo=UTC)
    return value


def _read(row: AppointmentFeedback) -> FeedbackRead:
    patient = row.patient
    appointment = row.appointment
    return FeedbackRead(
        id=row.id,
        appointment_id=row.appointment_id,
        patient_id=row.patient_id,
        patient_name=patient.name if patient is not None else "",
        patient_phone=patient.phone_number if patient is not None else "",
        appointment_type=appointment.appointment_type if appointment is not None else "",
        custom_type_name=(appointment.custom_type_name or "") if appointment is not None else "",
        appointment_start=_utc(appointment.start_time) if appointment is not None else _utc(row.created_at),
        rating=row.rating,
        comments=row.comments,
        request_status=row.status,
        delivery_status=delivery_status(row),
        sent_at=_utc(row.sent_at),
        submitted_at=_utc(row.submitted_at),
        scheduled_for=_utc(row.scheduled_for),
        error_message=row.error_message,
        created_at=_utc(row.created_at),
    )


def _html(status_code: int, body: str) -> HTMLResponse:
    return HTMLResponse(
        content=body,
        status_code=status_code,
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Robots-Tag": "noindex",
        },
    )


@router.get("", response_model=FeedbackList)
def get_feedback(
    rating: int | None = Query(default=None, ge=1, le=5),
    date_from: date | None = None,
    date_to: date | None = None,
    unanswered: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("feedback.view")),
) -> FeedbackList:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(status_code=422, detail="The start date must be on or before the end date.")
    rows, total, summary = list_feedback(
        db,
        rating=rating,
        date_from=date_from,
        date_to=date_to,
        unanswered=unanswered,
        limit=limit,
        offset=offset,
    )
    return FeedbackList(
        items=[_read(row) for row in rows],
        total=total,
        summary=FeedbackSummaryRead(**summary),
    )


@router.post("/{token}")
def submit_feedback_json(
    token: str,
    body: FeedbackSubmit,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    try:
        message = submit_feedback(db, token, body.rating, body.comments)
    except FeedbackError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return {"message": message}


@public_router.get("/{token}")
def feedback_form(token: str, db: Session = Depends(get_db)) -> HTMLResponse:
    status_code, kind, error = feedback_page_state(db, token)
    if kind == "form":
        return _html(status_code, render_feedback_page())
    if kind == "thanks":
        return _html(status_code, render_feedback_message(title="Thank you", body=RECEIVED))
    return _html(status_code, render_feedback_message(title="Feedback", body=error or ALREADY))


@public_router.post("/{token}")
async def feedback_form_submit(token: str, request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    form = await request.form()
    try:
        submit_feedback(db, token, form.get("rating"), form.get("comments"))
    except FeedbackError as exc:
        if exc.status_code == 409:
            return _html(exc.status_code, render_feedback_message(title="Thank you", body=str(exc)))
        if exc.status_code == 422:
            return _html(exc.status_code, render_feedback_page(error=str(exc)))
        return _html(exc.status_code, render_feedback_message(title="Feedback", body=str(exc)))
    return _html(200, render_feedback_message(title="Thank you", body=RECEIVED))
