"""Doctor and receptionist access. No WhatsApp or Meta calls."""

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.permissions import DEFAULT_RECEPTIONIST_PERMISSIONS
from app.core.security import create_access_token, hash_password
from app.models.admin_user import AdminUser


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _doctor(client: TestClient) -> dict[str, str]:
    return _login(client, "admin@clinic.test", "local-test-password")


def _add_user(email: str, role: str, permissions: list[str] | None, *, active: bool = True) -> str:
    with SessionLocal() as db:
        user = AdminUser(
            email=email,
            full_name="Front Desk",
            password_hash=hash_password("receptionist-password"),
            role=role,
            is_active=active,
            permissions=permissions,
        )
        db.add(user)
        db.commit()
        return user.id


def test_login_still_works_and_returns_role_without_a_password(client: TestClient):
    headers = _doctor(client)
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200, me.text
    body = me.json()
    assert body["role"] == "doctor"
    assert body["email"] == "admin@clinic.test"
    assert "password" not in body
    assert "password_hash" not in body
    assert "patients.view" in body["permissions"]
    assert "campaigns.send" in body["permissions"]


def test_unauthenticated_requests_are_rejected(client: TestClient):
    assert client.get("/api/patients").status_code == 401
    assert client.get("/api/staff").status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_doctor_can_open_every_module_and_is_not_limited_by_permission_storage(client: TestClient):
    headers = _doctor(client)
    with SessionLocal() as db:
        doctor = db.query(AdminUser).filter(AdminUser.email == "admin@clinic.test").one()
        doctor.permissions = []
        db.commit()
    for path in (
        "/api/analytics/overview",
        "/api/patients",
        "/api/appointments",
        "/api/consultation-requests",
        "/api/conversations",
        "/api/campaigns",
        "/api/feedback",
        "/api/faqs",
        "/api/content",
        "/api/templates",
        "/api/staff",
        "/api/patient-imports",
    ):
        response = client.get(path, headers=headers)
        assert response.status_code == 200, path


def test_doctor_creates_a_receptionist_and_permission_changes_apply_immediately(client: TestClient):
    headers = _doctor(client)
    created = client.post(
        "/api/staff",
        headers=headers,
        json={
            "email": "desk@clinic.test",
            "full_name": "Asha Desk",
            "password": "receptionist-password",
            "permissions": ["patients.view"],
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["role"] == "receptionist"
    assert body["permissions"] == ["patients.view"]
    assert "password" not in body
    staff_id = body["id"]

    desk = _login(client, "desk@clinic.test", "receptionist-password")
    assert client.get("/api/patients", headers=desk).status_code == 200
    assert client.get("/api/campaigns", headers=desk).status_code == 403
    assert client.post("/api/patients", headers=desk, json={"name": "X", "phone_number": "9000000001"}).status_code == 403
    assert client.get("/api/staff", headers=desk).status_code == 403
    assert client.patch(f"/api/staff/{staff_id}", headers=desk, json={"permissions": ["patients.view", "campaigns.view"]}).status_code == 403

    granted = client.patch(
        f"/api/staff/{staff_id}",
        headers=headers,
        json={"permissions": ["patients.view", "campaigns.view"]},
    )
    assert granted.status_code == 200, granted.text
    assert client.get("/api/campaigns", headers=desk).status_code == 200

    revoked = client.patch(f"/api/staff/{staff_id}", headers=headers, json={"permissions": ["patients.view"]})
    assert revoked.status_code == 200, revoked.text
    assert client.get("/api/campaigns", headers=desk).status_code == 403


def test_receptionist_cannot_change_role_or_the_doctor(client: TestClient):
    headers = _doctor(client)
    doctor_id = client.get("/api/auth/me", headers=headers).json()["id"]
    created = client.post(
        "/api/staff",
        headers=headers,
        json={
            "email": "desk2@clinic.test",
            "full_name": "Nita Desk",
            "password": "receptionist-password",
            "permissions": ["patients.view"],
        },
    )
    assert created.status_code == 201, created.text
    staff_id = created.json()["id"]
    desk = _login(client, "desk2@clinic.test", "receptionist-password")

    assert client.patch(f"/api/staff/{staff_id}", headers=desk, json={"role": "doctor"}).status_code == 403
    assert client.patch(f"/api/staff/{doctor_id}", headers=desk, json={"full_name": "Taken"}).status_code == 403
    promoted = client.patch(f"/api/staff/{staff_id}", headers=headers, json={"role": "doctor"})
    assert promoted.status_code == 403
    assert client.get("/api/auth/me", headers=desk).json()["role"] == "receptionist"

    unknown = client.post(
        "/api/staff",
        headers=headers,
        json={
            "email": "desk3@clinic.test",
            "full_name": "Other",
            "password": "receptionist-password",
            "permissions": ["patients.view", "staff.manage"],
        },
    )
    assert unknown.status_code == 400


def test_deactivated_receptionist_loses_the_existing_session(client: TestClient):
    headers = _doctor(client)
    created = client.post(
        "/api/staff",
        headers=headers,
        json={
            "email": "desk4@clinic.test",
            "full_name": "Inactive Desk",
            "password": "receptionist-password",
            "permissions": ["patients.view"],
        },
    )
    staff_id = created.json()["id"]
    desk = _login(client, "desk4@clinic.test", "receptionist-password")
    assert client.get("/api/patients", headers=desk).status_code == 200
    turned_off = client.patch(f"/api/staff/{staff_id}", headers=headers, json={"is_active": False})
    assert turned_off.status_code == 200, turned_off.text
    assert client.get("/api/patients", headers=desk).status_code == 401
    refused = client.post("/api/auth/login", json={"email": "desk4@clinic.test", "password": "receptionist-password"})
    assert refused.status_code == 401


def test_database_role_is_authoritative_over_the_token(client: TestClient):
    user_id = _add_user("legacy-admin@clinic.test", "admin", [])
    token = create_access_token(user_id, "doctor")
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/staff", headers=headers).status_code == 200
    with SessionLocal() as db:
        user = db.get(AdminUser, user_id)
        user.role = "receptionist"
        user.permissions = []
        db.commit()
    assert client.get("/api/staff", headers=headers).status_code == 403
    assert client.get("/api/patients", headers=headers).status_code == 403


def test_legacy_staff_keeps_front_desk_defaults_and_cannot_edit_patients(client: TestClient, auth_header):
    _add_user("legacy-staff@clinic.test", "staff", None)
    desk = _login(client, "legacy-staff@clinic.test", "receptionist-password")
    me = client.get("/api/auth/me", headers=desk)
    assert me.json()["role"] == "receptionist"
    assert me.json()["permissions"] == list(DEFAULT_RECEPTIONIST_PERMISSIONS)
    created = client.post(
        "/api/patients",
        headers=auth_header,
        json={"name": "Protected", "phone_number": "9000000888"},
    )
    assert created.status_code == 201, created.text
    patient_id = created.json()["id"]
    assert client.get(f"/api/patients/{patient_id}", headers=desk).status_code == 200
    assert client.patch(f"/api/patients/{patient_id}", headers=desk, json={"name": "Changed"}).status_code == 403
    assert client.get("/api/patient-imports", headers=desk).status_code == 403


def test_doctor_can_search_staff_and_defaults_are_explicit(client: TestClient):
    headers = _doctor(client)
    client.post(
        "/api/staff",
        headers=headers,
        json={"email": "asha@clinic.test", "full_name": "Asha Desk", "password": "receptionist-password"},
    )
    client.post(
        "/api/staff",
        headers=headers,
        json={
            "email": "nita@clinic.test",
            "full_name": "Nita Desk",
            "password": "receptionist-password",
            "is_active": False,
            "permissions": [],
        },
    )
    found = client.get("/api/staff?search=asha", headers=headers)
    assert found.status_code == 200, found.text
    assert [item["email"] for item in found.json()["items"]] == ["asha@clinic.test"]
    assert "patients.edit" not in found.json()["items"][0]["permissions"]
    assert "patients.view" in found.json()["items"][0]["permissions"]
    inactive = client.get("/api/staff?status=inactive", headers=headers)
    assert [item["email"] for item in inactive.json()["items"]] == ["nita@clinic.test"]
    catalog = client.get("/api/staff/permission-catalog", headers=headers)
    keys = [item["key"] for group in catalog.json()["groups"] for item in group["permissions"]]
    assert "staff.manage" not in keys
    assert "patients.view" in keys
