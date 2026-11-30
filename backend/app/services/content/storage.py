"""Local media storage with a narrow interface for later object storage.

Files are not stored in PostgreSQL. Keys are unguessable. A public base URL is
required only when Meta must fetch media for a template header.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings, get_settings

ALLOWED_MEDIA = {
    "image/jpeg": {".jpg", ".jpeg"},
    "image/png": {".png"},
    "video/mp4": {".mp4"},
}


class StorageError(Exception):
    pass


@dataclass(frozen=True)
class StoredObject:
    key: str
    mime_type: str
    original_filename: str


class MediaStorage:
    def save(self, data: bytes, filename: str, mime_type: str) -> StoredObject:
        raise NotImplementedError

    def path_for(self, key: str) -> Path:
        raise NotImplementedError

    def public_url(self, key: str) -> str | None:
        raise NotImplementedError

    def delete(self, key: str) -> None:
        raise NotImplementedError


class LocalMediaStorage(MediaStorage):
    def __init__(self, root: Path, public_base_url: str, max_bytes: int) -> None:
        self.root = root
        self.public_base_url = public_base_url.rstrip("/")
        self.max_bytes = max_bytes
        try:
            self.root.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

    def save(self, data: bytes, filename: str, mime_type: str) -> StoredObject:
        if len(data) > self.max_bytes:
            raise StorageError("File exceeds the 16 MB media limit.")
        extensions = ALLOWED_MEDIA.get(mime_type)
        if not extensions:
            raise StorageError("Upload JPG, PNG, or MP4 files only.")
        suffix = Path(filename).suffix.lower()
        if suffix not in extensions:
            raise StorageError("File extension does not match its type.")
        key = f"{uuid.uuid4().hex}{suffix}"
        target = self.root / key
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        except OSError as exc:
            raise StorageError(
                f"Media storage at {self.root} is not writable. Check the volume mount and its permissions."
            ) from exc
        return StoredObject(key=key, mime_type=mime_type, original_filename=Path(filename).name)

    def check_writable(self) -> None:
        probe = self.root / f".write-check-{uuid.uuid4().hex}"
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            probe.write_bytes(b"")
            probe.unlink()
        except OSError as exc:
            raise StorageError(f"Media storage at {self.root} is not writable: {exc.strerror or exc}") from exc

    def file_count(self) -> int:
        return sum(1 for item in self.root.iterdir() if item.is_file() and not item.name.startswith("."))

    def path_for(self, key: str) -> Path:
        safe = Path(key).name
        path = self.root / safe
        if safe.startswith(".") or not path.is_file():
            raise StorageError("Media file was not found.")
        return path

    def public_url(self, key: str) -> str | None:
        if not self.public_base_url:
            return None
        return f"{self.public_base_url}/media/{Path(key).name}"

    def delete(self, key: str) -> None:
        try:
            path = self.path_for(key)
        except StorageError:
            return
        try:
            path.unlink()
        except OSError as exc:
            raise StorageError(f"Could not remove media file {key}.") from exc


def get_storage(settings: Settings | None = None) -> MediaStorage:
    settings = settings or get_settings()
    if settings.storage_backend == "local":
        return LocalMediaStorage(
            root=Path(settings.storage_local_path),
            public_base_url=settings.storage_public_base_url,
            max_bytes=settings.media_max_bytes,
        )
    raise StorageError(
        f"Storage backend '{settings.storage_backend}' is not implemented. "
        "Use STORAGE_BACKEND=local for now, or add an S3-compatible adapter behind MediaStorage."
    )
