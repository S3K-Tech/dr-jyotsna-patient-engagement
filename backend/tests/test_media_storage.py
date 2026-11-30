"""Uploaded media is written to the storage directory and served publicly from /media/<key> for Meta to fetch."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import _check_media_storage
from app.services.content.storage import get_storage

JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00fake-jpeg-bytes"


def _upload(client: TestClient, headers: dict) -> str:
    response = client.post(
        "/api/content",
        headers=headers,
        data={"title": "Juhu opening", "category": "clinic_updates", "media_type": "image"},
        files={"file": ("nose.jpg", JPEG, "image/jpeg")},
    )
    assert response.status_code == 201, response.text
    preview = response.json()["preview_url"]
    assert preview.startswith("/media/")
    return preview.removeprefix("/media/")


def test_uploaded_image_is_saved_and_served_at_its_public_url(client: TestClient, auth_header, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "storage_public_base_url", "https://backend.example.com/")
    key = _upload(client, auth_header)

    assert (Path(settings.storage_local_path) / key).read_bytes() == JPEG
    assert get_storage().public_url(key) == f"https://backend.example.com/media/{key}"

    served = client.get(f"/media/{key}")
    assert served.status_code == 200
    assert served.content == JPEG
    assert served.headers["content-type"] == "image/jpeg"


def test_empty_storage_after_redeploy_is_recreated_and_accepts_new_uploads(
    client: TestClient, auth_header, monkeypatch, tmp_path
):
    fresh = tmp_path / "storage"
    monkeypatch.setattr(get_settings(), "storage_local_path", str(fresh))

    _check_media_storage()
    assert fresh.is_dir()
    assert list(fresh.iterdir()) == []

    assert client.get("/media/79d73c1f254d4f7c9d535eecaf1b606c.jpg").status_code == 404

    key = _upload(client, auth_header)
    assert (fresh / key).read_bytes() == JPEG
    assert client.get(f"/media/{key}").status_code == 200


def test_upload_recreates_storage_directory_removed_at_runtime(client: TestClient, auth_header, monkeypatch, tmp_path):
    root = tmp_path / "storage"
    monkeypatch.setattr(get_settings(), "storage_local_path", str(root))
    get_storage()
    root.rmdir()

    key = _upload(client, auth_header)
    assert (root / key).is_file()


def test_uploaded_media_can_be_deleted_from_library(client: TestClient, auth_header, monkeypatch, tmp_path):
    root = tmp_path / "library"
    monkeypatch.setattr(get_settings(), "storage_local_path", str(root))
    preview = _upload(client, auth_header)
    key = preview
    listed = client.get("/api/content", headers=auth_header)
    assert listed.status_code == 200
    item_id = listed.json()[0]["id"]
    assert (root / key).is_file()

    removed = client.delete(f"/api/content/{item_id}", headers=auth_header)
    assert removed.status_code == 204, removed.text
    assert client.get("/api/content", headers=auth_header).json() == []
    assert not (root / key).exists()
    assert client.get(f"/media/{key}").status_code == 404


def test_media_route_does_not_serve_hidden_or_outside_files(client: TestClient):
    root = Path(get_settings().storage_local_path)
    root.mkdir(parents=True, exist_ok=True)
    (root / ".write-check-leftover").write_bytes(b"x")
    try:
        assert client.get("/media/.write-check-leftover").status_code == 404
        assert client.get("/media/..%2Fconftest.py").status_code == 404
    finally:
        (root / ".write-check-leftover").unlink()
