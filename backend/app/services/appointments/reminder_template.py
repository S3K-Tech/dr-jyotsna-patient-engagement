"""Fill Meta UTILITY appointment-reminder templates.

Positional body variables (recommended template):
  {{1}} = patient first name
  {{2}} = doctor / clinic name
  {{3}} = appointment date (clinic timezone)
  {{4}} = appointment time (clinic timezone)
  {{5}} = appointment type label (optional; omit from the Meta template if unused)

Templates with 1–5 positional body variables are supported. Named variables are not.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.models.appointment import Appointment
from app.models.enums import AppointmentType
from app.models.patient import Patient
from app.models.whatsapp import WhatsAppTemplate
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError
from app.services.whatsapp.template_payload import first_name, parameter_text, template_body_text

_VARIABLE = re.compile(r"\{\{\s*([^{}]*?)\s*\}\}")
MAX_BODY_VARIABLES = 5
CLINIC_TZ = ZoneInfo("Asia/Kolkata")
TYPE_LABELS = {
    AppointmentType.ent_consultation.value: "ENT consultation",
    AppointmentType.rhinoplasty_consultation.value: "Rhinoplasty consultation",
    AppointmentType.follow_up.value: "Follow-up",
    AppointmentType.other.value: "Other",
}


def reminder_body_values(
    template: WhatsAppTemplate,
    *,
    patient: Patient,
    appointment: Appointment,
    clinic_name: str,
    clinic_tz: ZoneInfo = CLINIC_TZ,
    window: str | None = None,
) -> list[str]:
    count = _body_variable_count(template_body_text(template))
    start = _as_clinic_local(appointment.start_time, clinic_tz)
    name = first_name(patient.name)
    clinic = parameter_text(clinic_name)
    visit_date = start.strftime("%d %b %Y")
    visit_time = start.strftime("%I:%M %p").lstrip("0")
    kind = parameter_text(TYPE_LABELS.get(appointment.appointment_type, appointment.appointment_type))
    # Approved window templates are shorter than the generic five-variable reminder.
    # appointment_reminder_1h: {{1}} name, {{2}} time.
    # appointment_reminder_24h: {{1}} name, {{2}} date, {{3}} time.
    if window == "1h" and count <= 2:
        values = [name, visit_time]
    elif window == "24h" and count <= 3:
        values = [name, visit_date, visit_time]
    else:
        values = [name, clinic, visit_date, visit_time, kind]
    return [parameter_text(value) for value in values[:count]]


def build_reminder_components(
    template: WhatsAppTemplate,
    *,
    patient: Patient,
    appointment: Appointment,
    clinic_name: str,
    clinic_tz: ZoneInfo = CLINIC_TZ,
    window: str | None = None,
) -> list[dict[str, Any]]:
    values = reminder_body_values(
        template,
        patient=patient,
        appointment=appointment,
        clinic_name=clinic_name,
        clinic_tz=clinic_tz,
        window=window,
    )
    if not values:
        return []
    return [
        {
            "type": "body",
            "parameters": [{"type": "text", "text": value} for value in values],
        }
    ]


def render_reminder_body(
    template: WhatsAppTemplate,
    *,
    patient: Patient,
    appointment: Appointment,
    clinic_name: str,
    clinic_tz: ZoneInfo = CLINIC_TZ,
    window: str | None = None,
) -> str:
    text = template_body_text(template)
    values = reminder_body_values(
        template,
        patient=patient,
        appointment=appointment,
        clinic_name=clinic_name,
        clinic_tz=clinic_tz,
        window=window,
    )

    def substitute(match: re.Match[str]) -> str:
        index = int(match.group(1)) - 1
        return values[index] if 0 <= index < len(values) else match.group(0)

    return _VARIABLE.sub(substitute, text)


def _body_variable_count(text: str) -> int:
    names = _VARIABLE.findall(text or "")
    if not names:
        return 0
    if any(not name.isdigit() for name in names):
        raise MetaAPIError(
            "The appointment reminder template uses named variables, which this app cannot fill yet. "
            "Use positional {{1}}…{{5}} variables."
        )
    count = max(int(name) for name in names)
    if count > MAX_BODY_VARIABLES:
        raise MetaAPIError(
            "The appointment reminder template has more than five body variables. "
            "Use {{1}} name, {{2}} clinic, {{3}} date, {{4}} time, and optional {{5}} type."
        )
    return count


def _as_clinic_local(value: datetime, clinic_tz: ZoneInfo) -> datetime:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        value = value.replace(tzinfo=ZoneInfo("UTC"))
    return value.astimezone(clinic_tz)
