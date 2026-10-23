"""Admin-only historical patient import. Responses carry counts and paged rows, never the whole file."""

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.admin_user import AdminUser
from app.models.patient_import import PatientImportBatch, PatientImportRow
from app.schemas.dto import (
    ImportBatchRead,
    ImportBulkConfirmRequest,
    ImportHouseholdContactRequest,
    ImportHouseholdList,
    ImportCommitRequest,
    ImportConfirmRequest,
    ImportResolutionRequest,
    ImportRowList,
    ImportRowRead,
    ImportValidateRequest,
)
from app.services.patient_import.parsing import MAX_FILE_BYTES, ImportFileError, available_fields
from app.services.patient_import.service import (
    REPORT_KINDS,
    ROW_VIEWS,
    PatientImportError,
    apply_bulk_household_contacts,
    apply_bulk_separate,
    bulk_household_preview,
    bulk_separate_preview,
    confirm_commit,
    consent_import_enabled,
    list_households,
    set_household_contact,
    create_batch,
    discard_batch,
    list_rows,
    purge_staged_values,
    report_csv,
    resolve_row,
    rollback_batch,
    run_commit,
    validate_batch,
)

router = APIRouter()


def _read(batch: PatientImportBatch) -> ImportBatchRead:
    data = ImportBatchRead.model_validate(batch)
    data.target_fields = available_fields(consent_import_enabled())
    return data


def _load(db: Session, batch_id: str) -> PatientImportBatch:
    batch = db.get(PatientImportBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="That import was not found.")
    return batch


def _fail(exc: PatientImportError | ImportFileError) -> HTTPException:
    return HTTPException(status_code=getattr(exc, "status_code", 400), detail=str(exc))


def _row(row: PatientImportRow) -> ImportRowRead:
    data = row.normalized or {}
    preview = None
    if data:
        preview = {
            key: data.get(key) for key in ("name", "phone", "date_of_birth", "gender", "email")
        }
    return ImportRowRead(
        id=row.id,
        row_number=row.row_number,
        classification=row.classification,
        resolution=row.resolution,
        result=row.result,
        consent_action=row.consent_action,
        issues=row.issues or [],
        preview=preview,
    )


@router.get("", response_model=list[ImportBatchRead])
def get_imports(db: Session = Depends(get_db), _: AdminUser = Depends(require_admin)) -> list[ImportBatchRead]:
    rows = db.query(PatientImportBatch).order_by(PatientImportBatch.created_at.desc()).limit(50).all()
    return [_read(row) for row in rows]


@router.post("", response_model=ImportBatchRead, status_code=201)
def upload(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_admin),
) -> ImportBatchRead:
    content = file.file.read(MAX_FILE_BYTES + 1)
    try:
        batch = create_batch(db, file_name=file.filename or "", content=content, actor_id=user.id)
    except (PatientImportError, ImportFileError) as exc:
        raise _fail(exc) from exc
    return _read(batch)


@router.get("/{batch_id}", response_model=ImportBatchRead)
def get_import(batch_id: str, db: Session = Depends(get_db), _: AdminUser = Depends(require_admin)) -> ImportBatchRead:
    return _read(_load(db, batch_id))


@router.post("/{batch_id}/validate", response_model=ImportBatchRead)
def validate(
    batch_id: str,
    body: ImportValidateRequest,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_admin),
) -> ImportBatchRead:
    batch = _load(db, batch_id)
    try:
        batch = validate_batch(
            db,
            batch,
            mapping=body.mapping,
            date_order=body.date_order,
            allow_international=body.allow_international,
            actor_id=user.id,
        )
    except PatientImportError as exc:
        raise _fail(exc) from exc
    return _read(batch)


@router.get("/{batch_id}/rows", response_model=ImportRowList)
def rows(
    batch_id: str,
    classification: str | None = Query(default=None, pattern="^(new|safe_update|conflict|invalid)$"),
    issue: str | None = Query(default=None, max_length=64),
    view: str | None = Query(default=None, pattern=f"^({'|'.join(ROW_VIEWS)})$"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin),
) -> ImportRowList:
    batch = _load(db, batch_id)
    items, total = list_rows(
        db, batch, classification=classification, issue=issue, view=view, limit=limit, offset=offset
    )
    return ImportRowList(items=[_row(item) for item in items], total=total)


@router.get("/{batch_id}/bulk/separate-different-dob")
def preview_bulk_separate(batch_id: str, db: Session = Depends(get_db), _: AdminUser = Depends(require_admin)) -> dict:
    return bulk_separate_preview(db, _load(db, batch_id))


@router.post("/{batch_id}/bulk/separate-different-dob", response_model=ImportBatchRead)
def post_bulk_separate(
    batch_id: str,
    body: ImportBulkConfirmRequest,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_admin),
) -> ImportBatchRead:
    if not body.confirm:
        raise HTTPException(status_code=400, detail="Confirm the previewed number of rows.")
    batch = _load(db, batch_id)
    try:
        apply_bulk_separate(db, batch, expected_rows=body.expected, actor_id=user.id)
    except PatientImportError as exc:
        raise _fail(exc) from exc
    return _read(_load(db, batch_id))


@router.get("/{batch_id}/households", response_model=ImportHouseholdList)
def households(
    batch_id: str,
    undecided: bool = Query(default=False),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin),
) -> ImportHouseholdList:
    items, total = list_households(db, _load(db, batch_id), undecided_only=undecided, limit=limit, offset=offset)
    return ImportHouseholdList(items=items, total=total)


@router.post("/{batch_id}/households/contact", response_model=ImportBatchRead)
def household_contact(
    batch_id: str,
    body: ImportHouseholdContactRequest,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_admin),
) -> ImportBatchRead:
    if (body.row_id is None) == (not body.household_contact):
        raise HTTPException(status_code=400, detail="Choose either a family member or a separate household contact.")
    batch = _load(db, batch_id)
    try:
        set_household_contact(db, batch, phone=body.phone, row_id=body.row_id, actor_id=user.id)
    except PatientImportError as exc:
        raise _fail(exc) from exc
    return _read(_load(db, batch_id))


@router.get("/{batch_id}/bulk/household-contacts")
def preview_bulk_households(batch_id: str, db: Session = Depends(get_db), _: AdminUser = Depends(require_admin)) -> dict:
    return bulk_household_preview(db, _load(db, batch_id))


@router.post("/{batch_id}/bulk/household-contacts", response_model=ImportBatchRead)
def post_bulk_households(
    batch_id: str,
    body: ImportBulkConfirmRequest,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_admin),
) -> ImportBatchRead:
    if not body.confirm:
        raise HTTPException(status_code=400, detail="Confirm the previewed number of phone numbers.")
    batch = _load(db, batch_id)
    try:
        apply_bulk_household_contacts(db, batch, expected_households=body.expected, actor_id=user.id)
    except PatientImportError as exc:
        raise _fail(exc) from exc
    return _read(_load(db, batch_id))


@router.post("/{batch_id}/rows/{row_id}/resolution", response_model=ImportRowRead)
def resolution(
    batch_id: str,
    row_id: str,
    body: ImportResolutionRequest,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_admin),
) -> ImportRowRead:
    batch = _load(db, batch_id)
    try:
        row = resolve_row(db, batch, row_id, body.resolution, user.id)
    except PatientImportError as exc:
        raise _fail(exc) from exc
    return _row(row)


@router.get("/{batch_id}/report.csv")
def report(
    batch_id: str,
    kind: str = Query(default="issues", pattern=f"^({'|'.join(REPORT_KINDS)})$"),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin),
) -> Response:
    batch = _load(db, batch_id)
    if not batch.column_mapping or batch.summary is None:
        raise HTTPException(status_code=409, detail="Validate the import before downloading its report.")
    return Response(
        content=report_csv(db, batch, kind),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="import-{batch.id[:8]}-{kind}.csv"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/{batch_id}/commit", response_model=ImportBatchRead)
def commit(
    batch_id: str,
    body: ImportCommitRequest,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_admin),
) -> ImportBatchRead:
    if not body.confirm:
        raise HTTPException(status_code=400, detail="Confirm the import to commit it.")
    batch = _load(db, batch_id)
    try:
        batch = confirm_commit(
            db,
            batch,
            expected_create=body.expected_create,
            expected_update=body.expected_update,
            actor_id=user.id,
        )
    except PatientImportError as exc:
        raise _fail(exc) from exc
    background.add_task(run_commit, batch.id)
    return _read(batch)


@router.post("/{batch_id}/rollback", response_model=ImportBatchRead)
def rollback(
    batch_id: str,
    body: ImportConfirmRequest,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_admin),
) -> ImportBatchRead:
    if not body.confirm:
        raise HTTPException(status_code=400, detail="Confirm the rollback.")
    try:
        batch = rollback_batch(db, _load(db, batch_id), user.id)
    except PatientImportError as exc:
        raise _fail(exc) from exc
    return _read(batch)


@router.post("/{batch_id}/discard", response_model=ImportBatchRead)
def discard(batch_id: str, db: Session = Depends(get_db), user: AdminUser = Depends(require_admin)) -> ImportBatchRead:
    try:
        batch = discard_batch(db, _load(db, batch_id), user.id)
    except PatientImportError as exc:
        raise _fail(exc) from exc
    return _read(batch)


@router.post("/{batch_id}/purge-staging", response_model=ImportBatchRead)
def purge(batch_id: str, db: Session = Depends(get_db), user: AdminUser = Depends(require_admin)) -> ImportBatchRead:
    try:
        batch = purge_staged_values(db, _load(db, batch_id), user.id)
    except PatientImportError as exc:
        raise _fail(exc) from exc
    return _read(batch)
