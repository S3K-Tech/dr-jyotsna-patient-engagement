"""The consent shown on the patient page and the send decision come from the same rule.

Covers the reported contradiction (opted in, inactive, blocked with a consent-sounding error),
STOP followed by a valid re-subscription, and opt-outs recorded on another record of a shared phone.
"""

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.models.audit import AuditLog
from app.models.enums import AudienceType
from app.models.patient import Patient, PatientConsentEvent
from app.services.patients.patient_service import (
    eligible_patients_query,
    reminder_block_reason,
    reply_block_reason,
)
from tests.test_faq_flow import _payload, _record_sends, _signed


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
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _patient(
    client: TestClient,
    headers: dict[str, str],
    name: str,
    phone: str,
    *,
    opted_in: bool = False,
) -> str:
    """Create a patient. Consent is stored only when opted_in is explicitly true."""
    body: dict[str, object] = {"name": name, "phone_number": phone}
    if opted_in:
        body["opt_in"] = True
        body["consent_source"] = "Front desk"
    response = client.post("/api/patients", headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _household_member(phone: str, name: str) -> str:
    with SessionLocal() as db:
        member = Patient(name=name, phone_number=phone, is_primary_contact=False, source="import")
        db.add(member)
        db.commit()
        return member.id


def _campaign(client: TestClient, headers: dict[str, str], template_id: str, patient_ids: list[str]):
    return client.post(
        "/api/campaigns",
        headers=headers,
        json={
            "name": "Check",
            "campaign_type": "clinic_update",
            "whatsapp_template_id": template_id,
            "patient_ids": patient_ids,
        },
    )


def _assert_display_matches_sending(client: TestClient, headers: dict[str, str], patient_id: str) -> dict:
    """The page's consent/eligibility must equal what the campaign and reminder paths decide."""
    shown = client.get(f"/api/patients/{patient_id}", headers=headers).json()
    eligibility = shown["send_eligibility"]
    with SessionLocal() as db:
        patient = db.get(Patient, patient_id)
        in_campaign_query = (
            eligible_patients_query(db, AudienceType.all_opted_in.value).filter(Patient.id == patient_id).count() == 1
        )
        reminder_reason = reminder_block_reason(db, patient)
        reply_reason = reply_block_reason(db, patient)
    assert eligibility["campaigns_allowed"] is in_campaign_query
    assert eligibility["reminders_allowed"] is (reminder_reason is None)
    assert eligibility["replies_allowed"] is (reply_reason is None)
    if reminder_reason:
        assert eligibility["reminder_blocks"][0]["message"] == reminder_reason
    if reply_reason:
        assert eligibility["reply_blocks"][0]["message"] == reply_reason
    assert shown["whatsapp_opt_in"] is (eligibility["consent_state"] == "opted_in")
    listed = client.get("/api/patients?campaign_eligible=true&limit=200", headers=headers).json()["items"]
    assert (patient_id in {item["id"] for item in listed}) is in_campaign_query
    return shown


def test_inactive_opted_in_patient_is_blocked_for_inactivity_not_consent(client: TestClient, auth_header):
    template_id = _template(client, auth_header)
    patient_id = _patient(client, auth_header, "Rachy (TEST)", "9000000701", opted_in=True)
    assert client.patch(f"/api/patients/{patient_id}", headers=auth_header, json={"status": "inactive"}).status_code == 200

    shown = _assert_display_matches_sending(client, auth_header, patient_id)
    eligibility = shown["send_eligibility"]
    assert eligibility["consent_state"] == "opted_in"
    assert shown["consent"]["opted_out_at"] is None
    assert [block["code"] for block in eligibility["campaign_blocks"]] == ["inactive"]
    assert [block["code"] for block in eligibility["reminder_blocks"]] == ["inactive"]

    refused = _campaign(client, auth_header, template_id, [patient_id])
    assert refused.status_code == 400
    detail = refused.json()["detail"]
    assert "Rachy (TEST): Patient status is Inactive" in detail
    assert "opted out" not in detail.lower()

    assert client.patch(f"/api/patients/{patient_id}", headers=auth_header, json={"status": "active"}).status_code == 200
    shown = _assert_display_matches_sending(client, auth_header, patient_id)
    assert shown["send_eligibility"]["campaigns_allowed"] is True
    assert _campaign(client, auth_header, template_id, [patient_id]).status_code == 201


def test_stop_then_start_resubscribes_and_display_follows(client: TestClient, auth_header, monkeypatch):
    template_id = _template(client, auth_header)
    sent = _record_sends(monkeypatch)
    patient_id = _patient(client, auth_header, "Stop Then Start", "+14155550701", opted_in=True)

    stop = _payload("14155550701", "wamid.in.stop.701", "STOP")
    assert client.post("/api/webhooks/whatsapp", content=stop, headers=_signed(stop)).status_code == 200
    shown = _assert_display_matches_sending(client, auth_header, patient_id)
    assert shown["send_eligibility"]["consent_state"] == "opted_out"
    assert shown["send_eligibility"]["campaigns_allowed"] is False
    assert shown["send_eligibility"]["reminders_allowed"] is False
    assert _campaign(client, auth_header, template_id, [patient_id]).status_code == 400

    start = _payload("14155550701", "wamid.in.start.701", "START")
    assert client.post("/api/webhooks/whatsapp", content=start, headers=_signed(start)).status_code == 200
    shown = _assert_display_matches_sending(client, auth_header, patient_id)
    assert shown["send_eligibility"]["consent_state"] == "opted_in"
    assert shown["send_eligibility"]["campaigns_allowed"] is True
    assert shown["consent"]["consent_source"] == "whatsapp_keyword"
    assert _campaign(client, auth_header, template_id, [patient_id]).status_code == 201
    # Only the operational STOP/START confirmations went out; no campaign or reminder was sent.
    assert len(sent) == 2

    with SessionLocal() as db:
        events = (
            db.query(PatientConsentEvent)
            .filter(PatientConsentEvent.patient_id == patient_id)
            .order_by(PatientConsentEvent.created_at.asc())
            .all()
        )
        assert [event.event for event in events] == ["opt_in", "opt_out", "opt_in"]
        audits = (
            db.query(AuditLog)
            .filter(AuditLog.entity_id == patient_id, AuditLog.action == "patient.opt_in")
            .order_by(AuditLog.created_at.asc())
            .all()
        )
        assert "resubscribed_after_opt_out_at" in audits[-1].details


def test_staff_cannot_silently_override_a_stop(client: TestClient, auth_header, monkeypatch):
    _record_sends(monkeypatch)
    patient_id = _patient(client, auth_header, "Opted Out Patient", "+14155550702")
    stop = _payload("14155550702", "wamid.in.stop.702", "STOP")
    assert client.post("/api/webhooks/whatsapp", content=stop, headers=_signed(stop)).status_code == 200

    plain = client.post(f"/api/patients/{patient_id}/opt-in", headers=auth_header, json={"consent_source": "Front desk"})
    assert plain.status_code == 409
    assert plain.json()["detail"]["code"] == "resubscribe_required"
    vague = client.post(
        f"/api/patients/{patient_id}/opt-in",
        headers=auth_header,
        json={"consent_source": "Front desk", "resubscribe": True, "evidence": "ok"},
    )
    assert vague.status_code == 409
    shown = _assert_display_matches_sending(client, auth_header, patient_id)
    assert shown["send_eligibility"]["consent_state"] == "opted_out"

    accepted = client.post(
        f"/api/patients/{patient_id}/opt-in",
        headers=auth_header,
        json={
            "consent_source": "Front desk",
            "resubscribe": True,
            "evidence": "Patient signed the WhatsApp consent form again at reception.",
        },
    )
    assert accepted.status_code == 200, accepted.text
    shown = _assert_display_matches_sending(client, auth_header, patient_id)
    assert shown["send_eligibility"]["consent_state"] == "opted_in"
    with SessionLocal() as db:
        latest = (
            db.query(PatientConsentEvent)
            .filter(PatientConsentEvent.patient_id == patient_id)
            .order_by(PatientConsentEvent.created_at.desc())
            .first()
        )
        assert latest.event == "opt_in"
        assert "signed the WhatsApp consent form" in latest.evidence
        # The STOP stays in history.
        assert (
            db.query(PatientConsentEvent)
            .filter(PatientConsentEvent.patient_id == patient_id, PatientConsentEvent.event == "opt_out")
            .count()
            == 1
        )


def test_opt_out_on_another_record_of_the_phone_is_shown_and_enforced(client: TestClient, auth_header):
    template_id = _template(client, auth_header)
    phone = "+919000000703"
    primary_id = _patient(client, auth_header, "Phone Owner", phone)
    member_id = _household_member(phone, "Family Member")
    granted = client.post(f"/api/patients/{member_id}/opt-in", headers=auth_header, json={"consent_source": "Front desk"})
    assert granted.status_code == 200
    assert granted.json()["send_eligibility"]["consent_state"] == "opted_in"

    assert client.post(f"/api/patients/{primary_id}/opt-out", headers=auth_header).status_code == 200

    member = _assert_display_matches_sending(client, auth_header, member_id)
    assert member["consent"]["opted_out_at"] is None
    assert member["send_eligibility"]["consent_state"] == "opted_out"
    assert member["send_eligibility"]["opted_out_on_other_record"] is True
    assert member["whatsapp_opt_in"] is False
    assert member["send_eligibility"]["reminders_allowed"] is False

    opted_out = client.get("/api/patients?opt_in=opted_out", headers=auth_header).json()["items"]
    opted_in = client.get("/api/patients?opt_in=opted_in", headers=auth_header).json()["items"]
    assert member_id in {item["id"] for item in opted_out}
    assert member_id not in {item["id"] for item in opted_in}

    elsewhere = client.post(f"/api/patients/{member_id}/opt-in", headers=auth_header, json={"consent_source": "Front desk"})
    assert elsewhere.status_code == 409
    assert elsewhere.json()["detail"]["code"] == "phone_opted_out_elsewhere"
    assert elsewhere.json()["detail"]["patient_id"] == primary_id
    assert _campaign(client, auth_header, template_id, [primary_id]).status_code == 400


def test_opt_out_on_a_household_member_also_stops_campaigns_to_the_contact(client: TestClient, auth_header):
    phone = "+919000000704"
    primary_id = _patient(client, auth_header, "Contact", phone)
    member_id = _household_member(phone, "Member Who Opted Out")
    assert client.post(f"/api/patients/{member_id}/opt-out", headers=auth_header).status_code == 200

    primary = _assert_display_matches_sending(client, auth_header, primary_id)
    assert primary["send_eligibility"]["consent_state"] == "opted_out"
    assert primary["send_eligibility"]["campaigns_allowed"] is False
    assert [block["code"] for block in primary["send_eligibility"]["campaign_blocks"]] == ["phone_opted_out"]
