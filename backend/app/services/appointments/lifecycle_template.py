"""Fill Meta UTILITY templates for appointment lifecycle notices.

These templates are not created or submitted by this app. A notice is sent only
when a matching row is already stored as approved. Free-form text is not used,
because a lifecycle notice is not a reply inside the 24-hour service window.

Positional body variables, in order:

booked (the confirmation sent when a visit is created)
  {{1}} patient name
  {{2}} appointment date (Asia/Kolkata)
  {{3}} appointment time (Asia/Kolkata)
  {{4}} clinic / doctor name
  {{5}} instructions and contact, when configured
  {{6}} appointment type, when the approved template includes it

confirmed
  {{1}} patient name
  {{2}} appointment date (Asia/Kolkata)
  {{3}} appointment time (Asia/Kolkata)
  {{4}} clinic / doctor name
  {{5}} appointment type, when the approved template includes it

rescheduled
  {{1}} patient name
  {{2}} previous date (Asia/Kolkata)
  {{3}} previous time (Asia/Kolkata)
  {{4}} new date (Asia/Kolkata)
  {{5}} new time (Asia/Kolkata)
  {{6}} clinic / doctor name

cancelled
  {{1}} patient name
  {{2}} appointment date (Asia/Kolkata)
  {{3}} appointment time (Asia/Kolkata)
  {{4}} clinic / doctor name

A template may use a prefix of those variables. Named variables, or more
variables than the event defines, are refused.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.models.enums import LifecycleEvent
from app.models.whatsapp import WhatsAppTemplate
from app.services.appointments.type_catalog import display_label
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError
from app.services.whatsapp.template_payload import parameter_text, template_body_text

_VARIABLE = re.compile(r"\{\{\s*([^{}]*?)\s*\}\}")
CLINIC_TZ = ZoneInfo("Asia/Kolkata")
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

_VALUE_COUNTS = {
    LifecycleEvent.booked.value: 6,
    LifecycleEvent.confirmed.value: 5,
    LifecycleEvent.rescheduled.value: 6,
    LifecycleEvent.cancelled.value: 4,
}
PUNCTUAL_NOTE = "Please be on time for your appointment."
# Early-arrival wording is replaced in the instructions variable only.
# Template names and {{n}} positions are not changed.
_EARLY_ARRIVAL = re.compile(
    r"\b(?:please\s+|kindly\s+)?(?:arrive|arriving)\b[^.!?\n]{0,80}?\b(?:early|before)\b[^.!?\n]*[.!?]?"
    r"|\b\d+\s+minutes?\s+before\s+(?:your\s+)?appointment\b[.!?]?",
    re.IGNORECASE,
)


def format_clinic_date(value: datetime, clinic_tz: ZoneInfo = CLINIC_TZ) -> str:
    local = _as_clinic_local(value, clinic_tz)
    return f"{local.day} {_MONTHS[local.month - 1]} {local.year}"


def format_clinic_time(value: datetime, clinic_tz: ZoneInfo = CLINIC_TZ) -> str:
    local = _as_clinic_local(value, clinic_tz)
    hour = local.hour % 12 or 12
    suffix = "AM" if local.hour < 12 else "PM"
    return f"{hour}:{local.minute:02d} {suffix}"


def punctual_visit_note(note: str) -> str:
    """Drop requests to arrive early. Other instruction text is kept."""
    cleaned = " ".join((note or "").split())
    if not cleaned or _EARLY_ARRIVAL.search(cleaned) is None:
        return cleaned
    replaced = _EARLY_ARRIVAL.sub(PUNCTUAL_NOTE, cleaned)
    replaced = re.sub(rf"(?:{re.escape(PUNCTUAL_NOTE)}\s*){{2,}}", f"{PUNCTUAL_NOTE} ", replaced)
    return " ".join(replaced.split())


def instructions_text(instructions: str, contact_phone: str) -> str:
    parts: list[str] = []
    note = punctual_visit_note(instructions)
    phone = (contact_phone or "").strip()
    if note:
        parts.append(note)
    if phone:
        parts.append(f"Contact {phone}")
    if not parts:
        return "Contact the clinic if your plans change."
    return " ".join(parts)


def appointment_type_label(value: str, custom_type_name: str = "") -> str:
    return parameter_text(display_label(value, custom_type_name)) or "Appointment"


def event_body_values(
    event: str,
    *,
    patient_name: str,
    clinic_name: str,
    start: datetime | None,
    previous_start: datetime | None = None,
    instructions: str = "",
    contact_phone: str = "",
    appointment_type: str = "",
    custom_type_name: str = "",
    clinic_tz: ZoneInfo = CLINIC_TZ,
) -> list[str]:
    name = parameter_text(patient_name) or "Patient"
    clinic = parameter_text(clinic_name) or "the clinic"
    when = start or previous_start
    if when is None:
        raise MetaAPIError("This appointment notice has no time to send.")
    if event == LifecycleEvent.rescheduled.value:
        if previous_start is None or start is None:
            raise MetaAPIError("A reschedule notice needs both the previous and the new time.")
        values = [
            name,
            format_clinic_date(previous_start, clinic_tz),
            format_clinic_time(previous_start, clinic_tz),
            format_clinic_date(start, clinic_tz),
            format_clinic_time(start, clinic_tz),
            clinic,
        ]
    elif event == LifecycleEvent.booked.value:
        values = [
            name,
            format_clinic_date(when, clinic_tz),
            format_clinic_time(when, clinic_tz),
            clinic,
            parameter_text(instructions_text(instructions, contact_phone)),
            appointment_type_label(appointment_type, custom_type_name),
        ]
    elif event == LifecycleEvent.confirmed.value:
        values = [
            name,
            format_clinic_date(when, clinic_tz),
            format_clinic_time(when, clinic_tz),
            clinic,
            appointment_type_label(appointment_type, custom_type_name),
        ]
    elif event == LifecycleEvent.cancelled.value:
        values = [
            name,
            format_clinic_date(when, clinic_tz),
            format_clinic_time(when, clinic_tz),
            clinic,
        ]
    else:
        raise MetaAPIError("That appointment notice is not a known lifecycle event.")
    return values


def build_lifecycle_components(
    template: WhatsAppTemplate,
    event: str,
    *,
    patient_name: str,
    clinic_name: str,
    start: datetime | None,
    previous_start: datetime | None = None,
    instructions: str = "",
    contact_phone: str = "",
    appointment_type: str = "",
    custom_type_name: str = "",
    clinic_tz: ZoneInfo = CLINIC_TZ,
) -> list[dict[str, Any]]:
    values = _values_for_template(
        template,
        event,
        patient_name=patient_name,
        clinic_name=clinic_name,
        start=start,
        previous_start=previous_start,
        instructions=instructions,
        contact_phone=contact_phone,
        appointment_type=appointment_type,
        custom_type_name=custom_type_name,
        clinic_tz=clinic_tz,
    )
    if not values:
        return []
    return [
        {
            "type": "body",
            "parameters": [{"type": "text", "text": value} for value in values],
        }
    ]


def render_lifecycle_body(
    template: WhatsAppTemplate,
    event: str,
    *,
    patient_name: str,
    clinic_name: str,
    start: datetime | None,
    previous_start: datetime | None = None,
    instructions: str = "",
    contact_phone: str = "",
    appointment_type: str = "",
    custom_type_name: str = "",
    clinic_tz: ZoneInfo = CLINIC_TZ,
) -> str:
    text = template_body_text(template)
    values = _values_for_template(
        template,
        event,
        patient_name=patient_name,
        clinic_name=clinic_name,
        start=start,
        previous_start=previous_start,
        instructions=instructions,
        contact_phone=contact_phone,
        appointment_type=appointment_type,
        custom_type_name=custom_type_name,
        clinic_tz=clinic_tz,
    )

    def substitute(match: re.Match[str]) -> str:
        index = int(match.group(1)) - 1
        return values[index] if 0 <= index < len(values) else match.group(0)

    return _VARIABLE.sub(substitute, text)


def _values_for_template(
    template: WhatsAppTemplate,
    event: str,
    **kwargs: Any,
) -> list[str]:
    values = event_body_values(event, **kwargs)
    limit = _VALUE_COUNTS.get(event, len(values))
    count = _body_variable_count(template_body_text(template), limit, event)
    if event == LifecycleEvent.rescheduled.value and count <= 3:
        # Approved appointment_rescheduled uses {{1}} name, {{2}} new date, {{3}} new time.
        # Templates with more variables still receive the previous time first.
        start = kwargs.get("start")
        clinic_tz = kwargs.get("clinic_tz", CLINIC_TZ)
        if start is None:
            raise MetaAPIError("A reschedule notice needs the new appointment time.")
        return [
            values[0],
            format_clinic_date(start, clinic_tz),
            format_clinic_time(start, clinic_tz),
        ][:count]
    return values[:count]


def _body_variable_count(text: str, limit: int, event: str) -> int:
    names = _VARIABLE.findall(text or "")
    if not names:
        return 0
    if any(not name.isdigit() for name in names):
        raise MetaAPIError(
            f"The appointment {event} template uses named variables, which this app cannot fill. "
            "Use positional variables only. No WhatsApp message was sent."
        )
    count = max(int(name) for name in names)
    if count > limit:
        raise MetaAPIError(
            f"The appointment {event} template has more body variables than this notice can fill. "
            "No WhatsApp message was sent."
        )
    return count


def _as_clinic_local(value: datetime, clinic_tz: ZoneInfo) -> datetime:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        value = value.replace(tzinfo=ZoneInfo("UTC"))
    return value.astimezone(clinic_tz)
