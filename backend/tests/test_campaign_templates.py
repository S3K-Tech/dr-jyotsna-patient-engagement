"""Campaign -> selected template -> template variables -> worker -> Meta API payload."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.services.whatsapp.meta_whatsapp_service import SentMessage
from app.workers.campaign_worker import process_due_campaigns

EDU_BODY = (
    "Hi {{1}},\n\n"
    "Here’s an educational update from Dr. Jyotsna Jagtap ENT Hospital & Rhinoplasty Center.\n\n"
    "{{2}}\n\n"
    "We’re sharing this with you to help you learn more about your ENT and rhinoplasty care."
)

REMOTE_TEMPLATES = [
    {
        "id": "meta-edu",
        "name": "clinic_educational_update",
        "language": "en",
        "category": "MARKETING",
        "status": "APPROVED",
        "components": [{"type": "BODY", "text": EDU_BODY}],
    },
    {
        "id": "meta-img",
        "name": "clinic_update_with_image",
        "language": "en",
        "category": "MARKETING",
        "status": "APPROVED",
        "components": [{"type": "HEADER", "format": "IMAGE"}, {"type": "BODY", "text": "Hello {{1}}, {{2}}"}],
    },
    {
        "id": "meta-video",
        "name": "clinic_update_with_video",
        "language": "en",
        "category": "MARKETING",
        "status": "APPROVED",
        "components": [{"type": "HEADER", "format": "VIDEO"}, {"type": "BODY", "text": "Hello {{1}}, {{2}}"}],
    },
    {
        "id": "meta-doc",
        "name": "clinic_update_with_document",
        "language": "en",
        "category": "MARKETING",
        "status": "APPROVED",
        "components": [{"type": "HEADER", "format": "DOCUMENT"}, {"type": "BODY", "text": "Hello {{1}}"}],
    },
    {
        "id": "meta-promo",
        "name": "clinic_promotion",
        "language": "en",
        "category": "MARKETING",
        "status": "APPROVED",
        "components": [{"type": "BODY", "text": "Hi {{1}}, our ENT awareness week starts soon."}],
    },
    {
        "id": "meta-campaign",
        "name": "campaign",
        "language": "en",
        "category": "MARKETING",
        "status": "APPROVED",
        "components": [
            {"type": "HEADER", "format": "IMAGE"},
            {"type": "BODY", "text": "Hi {{1}}, {{2}}"},
        ],
    },
    {
        "id": "meta-reminder",
        "name": "appointment_reminder",
        "language": "en",
        "category": "UTILITY",
        "status": "APPROVED",
        "components": [{"type": "BODY", "text": "Hello {{1}}, reminder for {{2}}."}],
    },
    {
        "id": "meta-booked",
        "name": "appointment_booked",
        "language": "en",
        "category": "UTILITY",
        "status": "APPROVED",
        "components": [{"type": "BODY", "text": "Hello {{1}}, your appointment is booked."}],
    },
    {
        "id": "meta-confirmed",
        "name": "appointment_confirmed",
        "language": "en",
        "category": "UTILITY",
        "status": "APPROVED",
        "components": [{"type": "BODY", "text": "Hello {{1}}, your appointment is confirmed."}],
    },
    {
        "id": "meta-rescheduled",
        "name": "appointment_rescheduled",
        "language": "en",
        "category": "UTILITY",
        "status": "APPROVED",
        "components": [{"type": "BODY", "text": "Hello {{1}}, your appointment was rescheduled."}],
    },
    {
        "id": "meta-cancelled",
        "name": "appointment_cancelled",
        "language": "en",
        "category": "UTILITY",
        "status": "APPROVED",
        "components": [{"type": "BODY", "text": "Hello {{1}}, your appointment was cancelled."}],
    },
    {
        "id": "meta-feedback",
        "name": "appointment_feedback",
        "language": "en",
        "category": "UTILITY",
        "status": "APPROVED",
        "components": [{"type": "BODY", "text": "Hi {{1}}, how was your visit?"}],
    },
    {
        "id": "meta-feedback-mislabeled",
        "name": "appointment_feedback_request",
        "language": "en",
        "category": "MARKETING",
        "status": "APPROVED",
        "components": [{"type": "BODY", "text": "Hi {{1}}, how was your visit?"}],
    },
    {
        "id": "meta-utility-offer",
        "name": "seasonal_utility_offer",
        "language": "en",
        "category": "UTILITY",
        "status": "APPROVED",
        "components": [{"type": "BODY", "text": "Hi {{1}}, a utility notice."}],
    },
    {
        "id": "meta-pending",
        "name": "clinic_pending_promo",
        "language": "en",
        "category": "MARKETING",
        "status": "PENDING",
        "components": [{"type": "BODY", "text": "Pending copy {{1}}"}],
    },
    {
        "id": "meta-rejected",
        "name": "clinic_rejected_promo",
        "language": "en",
        "category": "MARKETING",
        "status": "REJECTED",
        "components": [{"type": "BODY", "text": "Rejected copy {{1}}"}],
    },
    {
        "id": "meta-catalog",
        "name": "sample_catalog_offer",
        "language": "en",
        "category": "MARKETING",
        "status": "APPROVED",
        "components": [
            {"type": "HEADER", "format": "IMAGE"},
            {"type": "BODY", "text": "Browse this week's offers."},
            {"type": "BUTTONS", "buttons": [{"type": "CATALOG", "text": "View catalog"}]},
        ],
    },
]


@pytest.fixture()
def meta(monkeypatch):
    payloads: list[dict] = []

    def fake_send(self, payload):
        payloads.append(payload)
        return SentMessage(whatsapp_message_id=f"wamid.campaign.{len(payloads)}")

    monkeypatch.setattr(
        "app.services.campaigns.campaign_service.MetaWhatsAppService.list_message_templates",
        lambda self: REMOTE_TEMPLATES,
    )
    monkeypatch.setattr("app.services.whatsapp.meta_whatsapp_service.MetaWhatsAppService._send", fake_send)
    return payloads


def _templates(client: TestClient, headers: dict) -> dict[str, dict]:
    synced = client.post("/api/templates/sync", headers=headers)
    assert synced.status_code == 200, synced.text
    return {item["name"]: item for item in synced.json()}


def _patient(client: TestClient, headers: dict, name: str, phone: str, opt_in: bool = True) -> str:
    response = client.post(
        "/api/patients",
        headers=headers,
        json={
            "name": name,
            "phone_number": phone,
            "opt_in": True,
            "consent_source": "In clinic",
        },
    )
    assert response.status_code == 201, response.text
    patient_id = response.json()["id"]
    if not opt_in:
        opted_out = client.post(f"/api/patients/{patient_id}/opt-out", headers=headers)
        assert opted_out.status_code == 200, opted_out.text
    return patient_id


def _image(client: TestClient, headers: dict) -> str:
    response = client.post(
        "/api/content",
        headers=headers,
        data={"title": "Flyer", "category": "clinic_updates", "media_type": "image"},
        files={"file": ("flyer.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_educational_template_variables_reach_meta_payload(client: TestClient, auth_header, meta):
    templates = _templates(client, auth_header)
    rachel = _patient(client, auth_header, "Rachel Fernandes", "+14155550201")
    _patient(client, auth_header, "Not Selected", "+14155550202")

    created = client.post(
        "/api/campaigns",
        headers=auth_header,
        json={
            "name": "Rhinoplasty education",
            "campaign_type": "educational",
            "message_text": "5 things to know\nbefore rhinoplasty",
            "whatsapp_template_id": templates["clinic_educational_update"]["id"],
            "patient_ids": [rachel],
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["campaign_type"] == "educational"
    campaign_id = created.json()["id"]

    sent = client.post(f"/api/campaigns/{campaign_id}/send", headers=auth_header)
    assert sent.status_code == 200, sent.text

    assert len(meta) == 1
    payload = meta[0]
    assert payload["to"] == "14155550201"
    assert payload["type"] == "template"
    assert payload["template"]["name"] == "clinic_educational_update"
    assert payload["template"]["language"] == {"code": "en"}
    assert payload["template"]["components"] == [
        {
            "type": "body",
            "parameters": [
                {"type": "text", "text": "Rachel"},
                {"type": "text", "text": "5 things to know before rhinoplasty"},
            ],
        }
    ]

    detail = client.get(f"/api/campaigns/{campaign_id}", headers=auth_header).json()
    assert detail["total_recipients"] == 1
    assert detail["sent"] == 1
    assert detail["delivered"] == 0
    assert detail["awaiting_delivery"] == 1
    assert detail["read"] == 0
    assert detail["failed"] == 0
    assert detail["unknown"] == 0
    recipient = detail["recipients"][0]
    assert recipient["status"] == "sent"
    assert recipient["status_label"] == "Sent · awaiting delivery confirmation"
    assert recipient["has_whatsapp_message_id"] is True
    assert recipient["delivered_at"] is None

    conversations = client.get("/api/conversations", headers=auth_header).json()["items"]
    thread = client.get(f"/api/conversations/{conversations[0]['id']}", headers=auth_header).json()
    text = thread["messages"][0]["content"]
    assert text.startswith("Hi Rachel,")
    assert "5 things to know before rhinoplasty" in text
    assert "{{" not in text


def test_clinic_update_with_image_header_uses_media_and_message(client: TestClient, auth_header, meta, monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_public_base_url", "https://media.example.com")
    templates = _templates(client, auth_header)
    patient = _patient(client, auth_header, "Asha Rao", "+14155550211")
    template_id = templates["clinic_update_with_image"]["id"]

    missing_media = client.post(
        "/api/campaigns",
        headers=auth_header,
        json={
            "name": "Holiday hours",
            "campaign_type": "clinic_update",
            "message_text": "We are closed on Monday.",
            "whatsapp_template_id": template_id,
            "patient_ids": [patient],
        },
    )
    assert missing_media.status_code == 400
    assert "image" in missing_media.json()["detail"]

    content_id = _image(client, auth_header)
    created = client.post(
        "/api/campaigns",
        headers=auth_header,
        json={
            "name": "Holiday hours",
            "campaign_type": "clinic_update",
            "message_text": "We are closed on Monday.",
            "content_id": content_id,
            "whatsapp_template_id": template_id,
            "patient_ids": [patient],
        },
    )
    assert created.status_code == 201, created.text
    sent = client.post(f"/api/campaigns/{created.json()['id']}/send", headers=auth_header)
    assert sent.status_code == 200, sent.text

    components = meta[0]["template"]["components"]
    header = components[0]
    assert header["type"] == "header"
    assert header["parameters"][0]["type"] == "image"
    assert header["parameters"][0]["image"]["link"].startswith("https://media.example.com/media/")
    assert components[1]["parameters"] == [
        {"type": "text", "text": "Asha"},
        {"type": "text", "text": "We are closed on Monday."},
    ]


def test_scheduled_marketing_campaign_is_sent_by_worker_to_selected_patients_only(
    client: TestClient, auth_header, meta
):
    templates = _templates(client, auth_header)
    chosen = _patient(client, auth_header, "Chosen One", "+14155550221")
    _patient(client, auth_header, "Other Patient", "+14155550222")
    created = client.post(
        "/api/campaigns",
        headers=auth_header,
        json={
            "name": "Awareness week",
            "campaign_type": "marketing",
            "whatsapp_template_id": templates["clinic_promotion"]["id"],
            "patient_ids": [chosen],
        },
    )
    assert created.status_code == 201, created.text
    campaign_id = created.json()["id"]

    from datetime import UTC, datetime, timedelta

    from app.core.database import SessionLocal
    from app.models.campaign import Campaign

    scheduled = client.post(
        f"/api/campaigns/{campaign_id}/schedule",
        headers=auth_header,
        json={"scheduled_at": (datetime.now(UTC) + timedelta(minutes=5)).isoformat()},
    )
    assert scheduled.status_code == 200, scheduled.text
    db = SessionLocal()
    try:
        row = db.get(Campaign, campaign_id)
        row.scheduled_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    finally:
        db.close()

    process_due_campaigns()

    assert [payload["to"] for payload in meta] == ["14155550221"]
    assert meta[0]["template"]["components"] == [
        {"type": "body", "parameters": [{"type": "text", "text": "Chosen"}]}
    ]
    detail = client.get(f"/api/campaigns/{campaign_id}", headers=auth_header).json()
    assert detail["status"] == "sent"
    assert detail["total_recipients"] == 1


def test_campaign_template_list_hides_unusable_formats(client: TestClient, auth_header, meta):
    synced = client.get("/api/templates", headers=auth_header)
    assert synced.status_code == 200
    all_names = {item["name"] for item in synced.json()}
    assert "appointment_reminder" not in all_names

    client.post("/api/templates/sync", headers=auth_header)
    stored = {item["name"] for item in client.get("/api/templates", headers=auth_header).json()}
    assert "appointment_reminder" in stored
    assert "clinic_pending_promo" in stored
    assert "sample_catalog_offer" in stored

    campaign = {item["name"] for item in client.get("/api/templates?purpose=campaign", headers=auth_header).json()}
    assert "campaign" in campaign
    campaign_row = next(item for item in client.get("/api/templates?purpose=campaign", headers=auth_header).json() if item["name"] == "campaign")
    assert campaign_row["category"] == "MARKETING"
    assert campaign_row["status"] == "approved"
    assert campaign_row["header_type"] == "image"
    assert campaign == {
        "clinic_educational_update",
        "clinic_update_with_image",
        "clinic_update_with_video",
        "clinic_promotion",
        "campaign",
    }
    assert "clinic_update_with_document" in stored
    assert "clinic_update_with_document" not in campaign
    for workflow_name in (
        "appointment_booked",
        "appointment_confirmed",
        "appointment_rescheduled",
        "appointment_cancelled",
        "appointment_reminder",
        "appointment_feedback",
        "appointment_feedback_request",
    ):
        assert workflow_name in stored
        assert workflow_name not in campaign
    patient = _patient(client, auth_header, "Feedback Patient", "+14155550301")
    mislabeled = next(item for item in client.get("/api/templates", headers=auth_header).json() if item["name"] == "appointment_feedback_request")
    refused = client.post(
        "/api/campaigns",
        headers=auth_header,
        json={
            "name": "Should not send",
            "campaign_type": "marketing",
            "message_text": "Hello",
            "whatsapp_template_id": mislabeled["id"],
            "patient_ids": [patient],
        },
    )
    assert refused.status_code == 400
    assert "reserved" in refused.json()["detail"]
    assert "seasonal_utility_offer" in stored
    assert "seasonal_utility_offer" not in campaign
    assert "clinic_pending_promo" not in campaign
    assert "clinic_rejected_promo" not in campaign
    assert "sample_catalog_offer" not in campaign


def test_campaign_validation(client: TestClient, auth_header, meta):
    templates = _templates(client, auth_header)
    opted = _patient(client, auth_header, "Opted", "+14155550231")
    not_opted = _patient(client, auth_header, "Not Opted", "+14155550232", opt_in=False)
    edu = templates["clinic_educational_update"]["id"]

    reminder = client.post(
        "/api/campaigns",
        headers=auth_header,
        json={"name": "Reminder", "campaign_type": "appointment_reminder", "whatsapp_template_id": edu, "patient_ids": [opted]},
    )
    assert reminder.status_code == 422

    no_message = client.post(
        "/api/campaigns",
        headers=auth_header,
        json={"name": "Edu", "campaign_type": "educational", "whatsapp_template_id": edu, "patient_ids": [opted]},
    )
    assert no_message.status_code == 400
    assert "message text" in no_message.json()["detail"]

    without_consent = client.post(
        "/api/campaigns",
        headers=auth_header,
        json={
            "name": "Edu",
            "campaign_type": "educational",
            "message_text": "Topic",
            "whatsapp_template_id": edu,
            "patient_ids": [opted, not_opted],
        },
    )
    assert without_consent.status_code == 400
    assert "Not Opted: This patient opted out" in without_consent.json()["detail"]
    assert meta == []


def _status_webhook(client: TestClient, wamid: str, status: str, errors: list[dict] | None = None):
    import hashlib
    import hmac
    import json

    entry = {"id": wamid, "status": status, "timestamp": "1791360262", "recipient_id": "14155550241"}
    if errors:
        entry["errors"] = errors
    payload = {
        "object": "whatsapp_business_account",
        "entry": [{"changes": [{"field": "messages", "value": {"statuses": [entry]}}]}],
    }
    raw = json.dumps(payload).encode()
    digest = hmac.new(b"test-app-secret", raw, hashlib.sha256).hexdigest()
    response = client.post(
        "/api/webhooks/whatsapp",
        content=raw,
        headers={"X-Hub-Signature-256": f"sha256={digest}", "Content-Type": "application/json"},
    )
    assert response.status_code == 200, response.text


MEDIA_404 = [
    {
        "code": 131053,
        "title": "Media upload error",
        "message": "Media upload error",
        "error_data": {"details": "Downloading media from weblink failed with http code 404, status message Not Found"},
    }
]


def _send_promotion(client: TestClient, headers: dict, patient_ids: list[str]) -> str:
    templates = _templates(client, headers)
    created = client.post(
        "/api/campaigns",
        headers=headers,
        json={
            "name": "New opening in Juhu",
            "campaign_type": "marketing",
            "whatsapp_template_id": templates["clinic_promotion"]["id"],
            "patient_ids": patient_ids,
        },
    )
    assert created.status_code == 201, created.text
    campaign_id = created.json()["id"]
    sent = client.post(f"/api/campaigns/{campaign_id}/send", headers=headers)
    assert sent.status_code == 200, sent.text
    return campaign_id


def _recipient(campaign_id: str, patient_id: str):
    from app.core.database import SessionLocal
    from app.models.campaign import CampaignRecipient

    db = SessionLocal()
    try:
        return (
            db.query(CampaignRecipient)
            .filter(CampaignRecipient.campaign_id == campaign_id, CampaignRecipient.patient_id == patient_id)
            .one()
        )
    finally:
        db.close()


def test_failed_webhook_after_meta_accepted_marks_recipient_and_campaign_failed(
    client: TestClient, auth_header, meta
):
    patient = _patient(client, auth_header, "Rachy", "+14155550241")
    campaign_id = _send_promotion(client, auth_header, [patient])

    before = client.get(f"/api/campaigns/{campaign_id}", headers=auth_header).json()
    assert before["status"] == "sent"
    assert before["sent"] == 1
    assert before["failure_reason"] is None

    _status_webhook(client, "wamid.campaign.1", "failed", MEDIA_404)

    after = client.get(f"/api/campaigns/{campaign_id}", headers=auth_header).json()
    assert after["status"] == "failed"
    assert after["sent"] == 0
    assert after["failed"] == 1
    assert "131053" in after["failure_reason"]
    assert "http code 404" in after["failure_reason"]

    recipient = _recipient(campaign_id, patient)
    assert recipient.status == "failed"
    assert recipient.failed_at is not None
    assert recipient.error_message == (
        "Media upload error (131053): Downloading media from weblink failed with http code 404, "
        "status message Not Found"
    )


def test_partial_webhook_failure_keeps_campaign_sent_with_failed_count(client: TestClient, auth_header, meta):
    first = _patient(client, auth_header, "First", "+14155550251")
    second = _patient(client, auth_header, "Second", "+14155550252")
    campaign_id = _send_promotion(client, auth_header, [first, second])
    wamids = {payload["to"]: f"wamid.campaign.{index}" for index, payload in enumerate(meta, start=1)}

    _status_webhook(client, wamids["14155550251"], "delivered")
    _status_webhook(client, wamids["14155550252"], "failed", MEDIA_404)

    detail = client.get(f"/api/campaigns/{campaign_id}", headers=auth_header).json()
    assert detail["status"] == "sent"
    assert detail["delivered"] == 1
    assert detail["failed"] == 1
    assert detail["failure_reason"] == "1 of 2 recipients failed."
    assert detail["awaiting_delivery"] == 0
    assert detail["sent"] == 1


def test_delivery_webhook_before_message_id_is_stored_still_updates_the_recipient(
    client: TestClient, auth_header, meta
):
    _status_webhook(client, "wamid.campaign.1", "delivered")
    patient = _patient(client, auth_header, "Early", "+14155550261")
    campaign_id = _send_promotion(client, auth_header, [patient])
    detail = client.get(f"/api/campaigns/{campaign_id}", headers=auth_header).json()
    assert detail["delivered"] == 1
    assert detail["awaiting_delivery"] == 0
    assert detail["recipients"][0]["status"] == "delivered"
    assert detail["recipients"][0]["delivered_at"] is not None
    assert detail["recipients"][0]["has_whatsapp_message_id"] is True
    assert meta[0]["to"] == "14155550261"


def test_quality_hold_is_not_shown_as_sent_or_delivered(client: TestClient, auth_header, meta, monkeypatch):
    def hold(self, payload):
        meta.append(payload)
        return SentMessage(whatsapp_message_id="wamid.held.1", message_status="held_for_quality_assessment")

    monkeypatch.setattr("app.services.whatsapp.meta_whatsapp_service.MetaWhatsAppService._send", hold)
    patient = _patient(client, auth_header, "Held", "+14155550271")
    campaign_id = _send_promotion(client, auth_header, [patient])
    detail = client.get(f"/api/campaigns/{campaign_id}", headers=auth_header).json()
    assert detail["sent"] == 0
    assert detail["delivered"] == 0
    assert detail["awaiting_delivery"] == 0
    assert detail["unknown"] == 1
    assert detail["failed"] == 0
    recipient = detail["recipients"][0]
    assert recipient["status"] == "uncertain"
    assert recipient["has_whatsapp_message_id"] is True
    assert recipient["delivered_at"] is None
    assert "quality review" in recipient["error_message"]


def test_video_header_sends_mp4_and_rejects_other_video_types(client: TestClient, auth_header, meta, monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_public_base_url", "https://media.example.com")
    templates = _templates(client, auth_header)
    patient = _patient(client, auth_header, "Video Patient", "+14155550281")
    uploaded = client.post(
        "/api/content",
        headers=auth_header,
        data={"title": "Clip", "category": "clinic_updates", "media_type": "video"},
        files={"file": ("clip.mp4", b"\x00\x00\x00\x18ftypmp42", "video/mp4")},
    )
    assert uploaded.status_code == 201, uploaded.text
    content_id = uploaded.json()["id"]
    created = client.post(
        "/api/campaigns",
        headers=auth_header,
        json={
            "name": "Video tips",
            "campaign_type": "educational",
            "message_text": "Watch this short clip.",
            "content_id": content_id,
            "whatsapp_template_id": templates["clinic_update_with_video"]["id"],
            "patient_ids": [patient],
        },
    )
    assert created.status_code == 201, created.text
    sent = client.post(f"/api/campaigns/{created.json()['id']}/send", headers=auth_header)
    assert sent.status_code == 200, sent.text
    header = meta[0]["template"]["components"][0]
    assert header["parameters"][0]["type"] == "video"
    assert header["parameters"][0]["video"]["link"].startswith("https://media.example.com/media/")
    assert header["parameters"][0]["video"]["link"].endswith(".mp4")

    from app.core.database import SessionLocal
    from app.models.content import Content

    db = SessionLocal()
    try:
        row = db.get(Content, content_id)
        row.mime_type = "video/webm"
        db.commit()
    finally:
        db.close()
    refused = client.post(
        "/api/campaigns",
        headers=auth_header,
        json={
            "name": "Wrong video",
            "campaign_type": "educational",
            "message_text": "This should not send.",
            "content_id": content_id,
            "whatsapp_template_id": templates["clinic_update_with_video"]["id"],
            "patient_ids": [patient],
        },
    )
    assert refused.status_code == 400
    assert "MP4" in refused.json()["detail"]
    assert len(meta) == 1
