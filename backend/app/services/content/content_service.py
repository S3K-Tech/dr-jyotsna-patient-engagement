from sqlalchemy.orm import Session

from app.models.base import utcnow
from app.models.campaign import Campaign
from app.models.content import Content
from app.models.enums import ContentCategory, MediaType
from app.services.audit import write_audit
from app.services.content.storage import MediaStorage, StorageError


class ContentError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def create_content(
    db: Session,
    storage: MediaStorage,
    *,
    title: str,
    description: str,
    language: str,
    category: str,
    actor_id: str,
    file_bytes: bytes | None = None,
    filename: str | None = None,
    mime_type: str | None = None,
    requested_media_type: str | None = None,
) -> Content:
    _validate_category(category)
    media_type = MediaType.text.value
    storage_key = None
    stored_mime = None
    original_name = None
    if file_bytes:
        if not filename or not mime_type:
            raise ContentError("A file upload needs a filename and type.")
        try:
            stored = storage.save(file_bytes, filename, mime_type)
        except StorageError as exc:
            raise ContentError(str(exc)) from exc
        storage_key = stored.key
        stored_mime = stored.mime_type
        original_name = stored.original_filename
        if mime_type == "video/mp4":
            media_type = MediaType.video.value
        elif requested_media_type == MediaType.flyer.value:
            media_type = MediaType.flyer.value
        else:
            media_type = MediaType.image.value
    row = Content(
        title=title.strip(),
        description=description.strip(),
        language=language.strip() or "en",
        category=category,
        media_type=media_type,
        storage_key=storage_key,
        mime_type=stored_mime,
        original_filename=original_name,
        created_by=actor_id,
    )
    db.add(row)
    db.flush()
    write_audit(db, action="content.created", entity_type="content", entity_id=row.id, actor_id=actor_id)
    db.commit()
    db.refresh(row)
    return row


def update_content(
    db: Session,
    row: Content,
    *,
    title: str | None,
    description: str | None,
    language: str | None,
    category: str | None,
    actor_id: str,
) -> Content:
    if title is not None:
        row.title = title.strip()
    if description is not None:
        row.description = description
    if language is not None:
        row.language = language.strip()
    if category is not None:
        _validate_category(category)
        row.category = category
    row.updated_at = utcnow()
    write_audit(db, action="content.updated", entity_type="content", entity_id=row.id, actor_id=actor_id)
    db.commit()
    db.refresh(row)
    return row


def delete_content(db: Session, storage: MediaStorage, row: Content, *, actor_id: str) -> None:
    in_use = db.query(Campaign.id).filter(Campaign.content_id == row.id).count()
    if in_use:
        raise ContentError("This media is used by a campaign and cannot be deleted.", 409)
    key = row.storage_key
    write_audit(db, action="content.deleted", entity_type="content", entity_id=row.id, actor_id=actor_id)
    db.delete(row)
    db.commit()
    if key:
        try:
            storage.delete(key)
        except StorageError:
            pass


def _validate_category(category: str) -> None:
    if category not in {item.value for item in ContentCategory}:
        raise ContentError("Unknown content category.")
