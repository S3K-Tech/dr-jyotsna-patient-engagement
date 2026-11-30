from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import require_any
from app.core.database import get_db
from app.models.admin_user import AdminUser
from app.models.content import Content
from app.schemas.dto import ContentRead, ContentUpdate
from app.services.content.content_service import ContentError, create_content, delete_content, update_content
from app.services.content.storage import StorageError, get_storage

router = APIRouter()


def _read(row: Content) -> ContentRead:
    preview = None
    if row.storage_key:
        preview = f"/media/{row.storage_key}"
    return ContentRead(
        id=row.id,
        title=row.title,
        description=row.description,
        language=row.language,
        category=row.category,
        media_type=row.media_type,
        mime_type=row.mime_type,
        original_filename=row.original_filename,
        preview_url=preview,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.get("", response_model=list[ContentRead])
def get_content(
    media: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_any("chatbot.configure", "campaigns.view", "campaigns.create")),
) -> list[ContentRead]:
    query = db.query(Content).order_by(Content.created_at.desc())
    if media == "image":
        query = query.filter(Content.mime_type.ilike("image/%"))
    elif media == "video":
        query = query.filter(Content.mime_type.ilike("video/%"))
    rows = query.all()
    return [_read(row) for row in rows]


@router.post("", response_model=ContentRead, status_code=201)
async def post_content(
    title: str = Form(),
    description: str = Form(""),
    language: str = Form("en"),
    category: str = Form(...),
    media_type: str = Form("text"),
    file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_any("chatbot.configure", "campaigns.create")),
) -> ContentRead:
    data = await file.read() if file is not None else None
    mime_type = file.content_type if file else None
    if file is not None and mime_type in {None, "", "application/octet-stream"}:
        import mimetypes

        mime_type = mimetypes.guess_type(file.filename or "")[0]
    try:
        row = create_content(
            db,
            get_storage(),
            title=title,
            description=description,
            language=language,
            category=category,
            actor_id=user.id,
            file_bytes=data,
            filename=file.filename if file else None,
            mime_type=mime_type,
            requested_media_type=media_type,
        )
    except ContentError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _read(row)


@router.get("/{content_id}", response_model=ContentRead)
def get_one(
    content_id: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_any("chatbot.configure", "campaigns.view", "campaigns.create")),
) -> ContentRead:
    row = db.get(Content, content_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Content was not found")
    return _read(row)


@router.patch("/{content_id}", response_model=ContentRead)
def patch_content(
    content_id: str,
    body: ContentUpdate,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_any("chatbot.configure", "campaigns.create")),
) -> ContentRead:
    row = db.get(Content, content_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Content was not found")
    try:
        row = update_content(
            db,
            row,
            title=body.title,
            description=body.description,
            language=body.language,
            category=body.category.value if body.category else None,
            actor_id=user.id,
        )
    except ContentError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _read(row)


@router.delete("/{content_id}", status_code=204)
def remove_content(
    content_id: str,
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_any("chatbot.configure", "campaigns.create")),
) -> Response:
    row = db.get(Content, content_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Content was not found")
    try:
        delete_content(db, get_storage(), row, actor_id=user.id)
    except ContentError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return Response(status_code=204)


def media_response(key: str) -> FileResponse:
    try:
        path = get_storage().path_for(key)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path)
