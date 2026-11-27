from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models.admin_user import AdminUser
from app.models.faq import Faq
from app.schemas.dto import (
    FaqPreview,
    FaqPreviewMessage,
    FaqRead,
    FaqReorder,
    FaqTestRequest,
    FaqTestResult,
    FaqUpdate,
    FaqWrite,
)
from app.services.faq.faq_service import FaqError, create_faq, delete_faq, get_faq, list_faqs, reorder_faqs, update_faq
from app.services.faq.flow import OutPart, patient_ready, plan_turn, preview_faq, welcome_parts
from app.services.faq.matching import answer_status, formatted_answer, is_patient_ready

router = APIRouter()


def _preview(parts: list[OutPart]) -> FaqPreview:
    return FaqPreview(
        messages=[
            FaqPreviewMessage(
                body=part.body,
                options=[row.title for section in part.sections for row in section.rows],
            )
            for part in parts
        ]
    )


def _read(row: Faq) -> FaqRead:
    return FaqRead(
        id=row.id,
        slug=row.slug,
        category=row.category,
        question=row.question,
        short_label=row.short_label or "",
        summary=row.summary or "",
        read_more=row.read_more or "",
        answer=formatted_answer(row),
        verification_required=bool(row.verification_required),
        verification_resolved=bool(row.verification_resolved),
        keywords=list(row.keywords or []),
        display_order=row.display_order,
        active=row.active,
        follow_up_slugs=list(row.follow_up_slugs or []),
        needs_review=row.needs_review,
        answer_status=answer_status(row),
        shown_to_patients=is_patient_ready(row),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.get("", response_model=list[FaqRead])
def get_faqs(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("faqs.view")),
) -> list[FaqRead]:
    return [_read(row) for row in list_faqs(db)]


@router.post("", response_model=FaqRead, status_code=201)
def post_faq(
    body: FaqWrite,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("faqs.manage")),
) -> FaqRead:
    try:
        faq = create_faq(db, body.model_dump())
    except FaqError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _read(faq)


@router.post("/reorder", response_model=list[FaqRead])
def post_reorder(
    body: FaqReorder,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("faqs.manage")),
) -> list[FaqRead]:
    try:
        rows = reorder_faqs(db, body.ids)
    except FaqError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return [_read(row) for row in rows]


@router.post("/test", response_model=FaqTestResult)
def test_question(
    body: FaqTestRequest,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("faqs.view")),
) -> FaqTestResult:
    """Run the matcher against saved FAQs. Does not message the patient or store the question."""
    faqs = list_faqs(db)
    plan = plan_turn(body.text, None, faqs)
    matched = next((row for row in faqs if row.slug == plan.matched_slug), None) if plan.matched_slug else None
    preview = _preview(plan.parts)
    return FaqTestResult(
        match_kind=plan.match_kind,
        match_reason=plan.match_reason,
        faq_slug=plan.matched_slug,
        faq_question=matched.question if matched else None,
        would_send=plan.answer_intended,
        messages=preview.messages,
    )


@router.get("/welcome-preview", response_model=FaqPreview)
def welcome_preview(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("faqs.view")),
) -> FaqPreview:
    return _preview(welcome_parts(patient_ready(list_faqs(db))))


@router.get("/{faq_id}", response_model=FaqRead)
def get_one(
    faq_id: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("faqs.view")),
) -> FaqRead:
    faq = get_faq(db, faq_id)
    if faq is None:
        raise HTTPException(status_code=404, detail="That question was not found")
    return _read(faq)


@router.get("/{faq_id}/preview", response_model=FaqPreview)
def preview(
    faq_id: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("faqs.view")),
) -> FaqPreview:
    faq = get_faq(db, faq_id)
    if faq is None:
        raise HTTPException(status_code=404, detail="That question was not found")
    return _preview(preview_faq(faq, list_faqs(db)))


@router.patch("/{faq_id}", response_model=FaqRead)
def patch_faq(
    faq_id: str,
    body: FaqUpdate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("faqs.manage")),
) -> FaqRead:
    faq = get_faq(db, faq_id)
    if faq is None:
        raise HTTPException(status_code=404, detail="That question was not found")
    try:
        updated = update_faq(db, faq, body.model_dump(exclude_unset=True))
    except FaqError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _read(updated)


@router.delete("/{faq_id}", status_code=204)
def remove_faq(
    faq_id: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_permission("faqs.manage")),
) -> Response:
    faq = get_faq(db, faq_id)
    if faq is None:
        raise HTTPException(status_code=404, detail="That question was not found")
    delete_faq(db, faq)
    return Response(status_code=204)
