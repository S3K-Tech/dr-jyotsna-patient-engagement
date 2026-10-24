"""Read-only WhatsApp consent diagnosis for one patient and everyone sharing their phone.

Usage, from backend/ or the backend container (WORKDIR /app):

    python scripts/diagnose_consent.py --patient-id <uuid>
    python scripts/diagnose_consent.py --name "rachy"

Runs inside a read-only transaction and never writes. Phone numbers are masked to their
last four digits. Prints the consent row, consent history, audit trail, recent outbound
failures, and the eligibility decision of each send path so they can be compared with
what the patient page shows.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import Connection  # noqa: E402

from app.core.config import get_settings  # noqa: E402


def mask(phone: str | None) -> str:
    value = phone or ""
    return f"…{value[-4:]}" if len(value) >= 4 else "…"


def rows(conn: Connection, sql: str, **params) -> list[dict]:
    return [dict(row._mapping) for row in conn.execute(text(sql), params)]


def diagnose(conn: Connection, patient_ids: list[str]) -> list[dict]:
    reports = []
    for patient_id in patient_ids:
        patient = rows(
            conn,
            "SELECT id, name, phone_number, is_primary_contact, status, source, created_at, updated_at "
            "FROM patients WHERE id = :id",
            id=patient_id,
        )[0]
        phone = patient["phone_number"]
        household = rows(
            conn,
            "SELECT p.id, p.name, p.is_primary_contact, p.status, p.source, "
            "o.opted_in, o.consent_source, o.consent_timestamp, o.opted_out_at, o.updated_at AS opt_in_updated_at "
            "FROM patients p LEFT JOIN patient_opt_ins o ON o.patient_id = p.id AND o.channel = 'whatsapp' "
            "WHERE p.phone_number = :phone ORDER BY p.created_at",
            phone=phone,
        )
        household_ids = [item["id"] for item in household]
        events = rows(
            conn,
            "SELECT patient_id, event, occurred_at, source, actor_id, import_batch_id, created_at "
            "FROM patient_consent_events WHERE patient_id = ANY(:ids) ORDER BY created_at",
            ids=household_ids,
        )
        audits = rows(
            conn,
            "SELECT entity_id, action, actor_id, details, created_at FROM audit_logs "
            "WHERE entity_id = ANY(:ids) ORDER BY created_at",
            ids=household_ids,
        )
        failures = rows(
            conn,
            "SELECT id, patient_id, campaign_id, message_type, status, error_code, error_message, created_at, failed_at "
            "FROM messages WHERE patient_id = ANY(:ids) AND direction = 'outbound' "
            "AND (status = 'failed' OR error_message IS NOT NULL) ORDER BY created_at DESC LIMIT 20",
            ids=household_ids,
        )
        reminders = rows(
            conn,
            "SELECT r.id, r.appointment_id, r.window, r.status, r.error_message, r.updated_at "
            "FROM appointment_reminders r JOIN appointments a ON a.id = r.appointment_id "
            "WHERE a.patient_id = ANY(:ids) AND r.status IN ('suppressed', 'failed') ORDER BY r.updated_at DESC LIMIT 20",
            ids=household_ids,
        )
        recipients = rows(
            conn,
            "SELECT campaign_id, patient_id, status, error_message, created_at FROM campaign_recipients "
            "WHERE patient_id = ANY(:ids) AND (status = 'failed' OR error_message IS NOT NULL) "
            "ORDER BY created_at DESC LIMIT 20",
            ids=household_ids,
        )
        self_row = next(item for item in household if item["id"] == patient_id)
        own_active = bool(self_row["opted_in"]) and self_row["opted_out_at"] is None
        phone_opted_out = [item["id"] for item in household if item["opted_out_at"] is not None]
        reminder_reason = None
        if patient["status"] != "active":
            reminder_reason = "Patient is inactive, so reminders are suppressed."
        elif phone_opted_out:
            reminder_reason = "This WhatsApp number has opted out, so reminders are suppressed."
        reports.append(
            {
                "patient": {**patient, "phone_number": mask(phone)},
                "page_shows_opted_in": own_active,
                "decisions": {
                    "campaign_eligible": own_active and patient["status"] == "active" and patient["is_primary_contact"],
                    "reminder_block_reason": reminder_reason,
                    "phone_opt_out_rows_on_other_patients": [item for item in phone_opted_out if item != patient_id],
                },
                "household_on_phone": household,
                "consent_events": events,
                "audit": audits,
                "outbound_failures": failures,
                "reminders_blocked": reminders,
                "campaign_recipient_failures": recipients,
            }
        )
    return reports


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only WhatsApp consent diagnosis.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--patient-id")
    group.add_argument("--name", help="Case-insensitive substring of the patient name.")
    args = parser.parse_args(argv)

    engine = create_engine(get_settings().database_url)
    try:
        with engine.connect() as conn:
            if engine.dialect.name != "postgresql":
                print("This diagnosis expects PostgreSQL.", file=sys.stderr)
                return 1
            conn.execute(text("SET TRANSACTION READ ONLY"))
            if args.patient_id:
                ids = [args.patient_id]
            else:
                ids = [
                    row["id"]
                    for row in rows(conn, "SELECT id FROM patients WHERE name ILIKE :like", like=f"%{args.name}%")
                ]
            if not ids:
                print("No matching patient.", file=sys.stderr)
                return 1
            report = diagnose(conn, ids)
            conn.rollback()
    finally:
        engine.dispose()
    print(json.dumps(report, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
