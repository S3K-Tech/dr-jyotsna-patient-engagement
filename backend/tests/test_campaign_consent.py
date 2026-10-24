from fastapi.testclient import TestClient

from app.services.whatsapp.meta_whatsapp_service import SentMessage


def _login(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/auth/login",
        json={"email": "admin@clinic.test", "password": "local-test-password"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _template(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post(
        "/api/templates",
        headers=headers,
        json={
            "name": "clinic_update",
            "language": "en",
            "category": "MARKETING",
            "status": "approved",
            "meta_template_id": "999",
            "body_preview": "Hello {{1}}",
            "components": None,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _patient(client: TestClient, headers: dict[str, str], name: str, phone: str, opt_in: bool) -> str:
    response = client.post(
        "/api/patients",
        headers=headers,
        json={
            "name": name,
            "phone_number": phone,
            "opt_in": True,
            "consent_source": "In clinic",
            "segment_slugs": ["general_ent"] if opt_in else [],
        },
    )
    assert response.status_code == 201, response.text
    patient_id = response.json()["id"]
    if not opt_in:
        opted_out = client.post(f"/api/patients/{patient_id}/opt-out", headers=headers)
        assert opted_out.status_code == 200, opted_out.text
    return patient_id


def test_campaign_skips_patients_without_opt_in(client: TestClient, monkeypatch):
    sent: list[str] = []

    def fake_send(self, **kwargs):
        sent.append(kwargs["to_e164"])
        return SentMessage(whatsapp_message_id=f"wamid.{kwargs['to_e164']}")

    monkeypatch.setattr(
        "app.services.campaigns.campaign_service.MetaWhatsAppService.send_template",
        fake_send,
    )
    headers = _login(client)
    template_id = _template(client, headers)
    _patient(client, headers, "No Consent", "+14155550100", False)
    opted = _patient(client, headers, "Opted In", "+14155550101", True)
    client.post(f"/api/patients/{opted}/opt-out", headers=headers)
    _patient(client, headers, "Still In", "+14155550102", True)

    created = client.post(
        "/api/campaigns",
        headers=headers,
        json={
            "name": "April education",
            "content_id": None,
            "whatsapp_template_id": template_id,
            "audience_type": "all_opted_in",
        },
    )
    assert created.status_code == 201, created.text
    campaign_id = created.json()["id"]
    sent_response = client.post(f"/api/campaigns/{campaign_id}/send", headers=headers)
    assert sent_response.status_code == 200, sent_response.text

    detail = client.get(f"/api/campaigns/{campaign_id}", headers=headers)
    body = detail.json()
    assert body["total_recipients"] == 1
    assert body["sent"] == 1
    assert sent == ["+14155550102"]


def test_segment_audience_and_opt_out(client: TestClient, monkeypatch):
    monkeypatch.setattr(
        "app.services.campaigns.campaign_service.MetaWhatsAppService.send_template",
        lambda self, **kwargs: SentMessage(whatsapp_message_id="wamid.one"),
    )
    headers = _login(client)
    template_id = _template(client, headers)
    _patient(client, headers, "ENT Person", "+14155550110", True)
    preview = client.get("/api/campaigns/audience-preview?audience_type=general_ent", headers=headers)
    assert preview.json()["eligible_patients"] == 1
    other = client.get("/api/campaigns/audience-preview?audience_type=rhinoplasty_interested", headers=headers)
    assert other.json()["eligible_patients"] == 0


def test_explicit_selection_ignores_topic_preferences(client: TestClient):
    """A chosen recipient does not need an interest or clinic-update preference.

    Opt-out and inactive status still block the campaign. This test never sends.
    """
    from app.core.database import SessionLocal
    from app.models.campaign import Campaign
    from app.services.campaigns.campaign_service import campaign_patients_query

    headers = _login(client)
    template_id = _template(client, headers)
    created_patient = client.post(
        "/api/patients",
        headers=headers,
        json={
            "name": "No Preference",
            "phone_number": "+14155550120",
            "opt_in": True,
            "consent_source": "In clinic",
            "segment_slugs": [],
        },
    )
    assert created_patient.status_code == 201, created_patient.text
    chosen = created_patient.json()["id"]
    chosen_body = client.get(f"/api/patients/{chosen}", headers=headers).json()
    assert chosen_body["segments"] == []
    assert chosen_body["whatsapp_opt_in"] is True

    inactive = _patient(client, headers, "Inactive Person", "+14155550121", True)
    made_inactive = client.patch(f"/api/patients/{inactive}", headers=headers, json={"status": "inactive"})
    assert made_inactive.status_code == 200, made_inactive.text
    opted_out = _patient(client, headers, "Opted Out", "+14155550122", False)

    blocked = client.post(
        "/api/campaigns",
        headers=headers,
        json={
            "name": "Blocked selection",
            "whatsapp_template_id": template_id,
            "audience_type": "all_opted_in",
            "patient_ids": [chosen, inactive, opted_out],
        },
    )
    assert blocked.status_code == 400, blocked.text
    detail = blocked.json()["detail"]
    assert "Inactive Person" in detail
    assert "Inactive" in detail
    assert "Opted Out" in detail
    assert "opted out" in detail.lower()

    created = client.post(
        "/api/campaigns",
        headers=headers,
        json={
            "name": "Chosen patients",
            "whatsapp_template_id": template_id,
            "audience_type": "rhinoplasty_interested",
            "patient_ids": [chosen],
        },
    )
    assert created.status_code == 201, created.text
    campaign_id = created.json()["id"]

    db = SessionLocal()
    try:
        campaign = db.get(Campaign, campaign_id)
        recipients = [row.id for row in campaign_patients_query(db, campaign).all()]
    finally:
        db.close()
    assert recipients == [chosen]
    assert client.get(f"/api/campaigns/{campaign_id}", headers=headers).json()["status"] == "draft"
