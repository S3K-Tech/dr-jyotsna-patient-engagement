import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The client fixture drops every table, so an override must name a throwaway test database.
_override = os.environ.get("TEST_DATABASE_URL", "")
if _override and "test" not in _override.rsplit("/", 1)[-1]:
    raise RuntimeError("TEST_DATABASE_URL must point at a database whose name contains 'test'.")
os.environ["DATABASE_URL"] = _override or f"sqlite+pysqlite:///{ROOT / 'test_suite.db'}"
os.environ["JWT_SECRET"] = "test-secret-key-which-is-at-least-32-chars"
os.environ["WHATSAPP_APP_SECRET"] = "test-app-secret"
os.environ["WHATSAPP_WEBHOOK_VERIFY_TOKEN"] = "test-verify-token"
os.environ["WHATSAPP_PHONE_NUMBER_ID"] = "123456789"
os.environ["WHATSAPP_ACCESS_TOKEN"] = "test-whatsapp-token"
os.environ["WHATSAPP_BUSINESS_ACCOUNT_ID"] = "waba-test"
os.environ["ENVIRONMENT"] = "local"
os.environ["CAMPAIGN_WORKER_ENABLED"] = "false"
os.environ["ADMIN_EMAIL"] = "admin@clinic.test"
os.environ["ADMIN_PASSWORD"] = "local-test-password"
os.environ["ADMIN_NAME"] = "Test Admin"
os.environ["STORAGE_LOCAL_PATH"] = str(ROOT / "test_storage")
os.environ["WHATSAPP_SEND_DELAY_MS"] = "0"
os.environ["WHATSAPP_LIFECYCLE_DELIVERY"] = "dry_run"
os.environ["CORS_ORIGINS"] = "http://localhost:5173"

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.database import engine
from app.main import app
from app.models import Base


@pytest.fixture(autouse=True)
def no_real_network(monkeypatch):
    """Fail any test that would open a real HTTP connection, such as a call to the WhatsApp Cloud API.

    In-process TestClient traffic and httpx.MockTransport are unaffected.
    """

    def refuse(self, request):
        raise AssertionError(f"Test attempted a real network request to {request.url.host}.")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", refuse)


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as test_client:
        yield test_client
    Base.metadata.drop_all(engine)


@pytest.fixture()
def auth_header(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/auth/login",
        json={"email": "admin@clinic.test", "password": "local-test-password"},
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
