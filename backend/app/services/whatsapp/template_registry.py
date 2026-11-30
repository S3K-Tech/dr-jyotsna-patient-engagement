"""Resolve the approved Meta template a WhatsApp flow is configured to use.

Meta template names in use by this clinic:

  appointment booked       appointment_booked        UTILITY
  appointment confirmation appointment_confirm       UTILITY
                           or appointment_confirmed  UTILITY
  appointment rescheduled  appointment_rescheduled   UTILITY
  appointment cancelled    appointment_cancelled     UTILITY
  24h and 1h reminders     appointment_reminder      UTILITY
  campaigns                campaign                  MARKETING (chosen per campaign)
  post-visit feedback      appointment_feedback      in review, not configured

A template is used only when a row with that exact name and language was synced
from Meta and is approved. Otherwise the reason is returned for the caller to log
and record. The caller must not send anything, free-form text included, when a
problem is returned.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.models.enums import TemplateStatus
from app.models.whatsapp import WhatsAppTemplate

UTILITY = "UTILITY"
MARKETING = "MARKETING"

_VARIABLE = re.compile(r"\{\{\s*([^{}]*?)\s*\}\}")
_MEDIA_HEADERS = {"IMAGE", "VIDEO", "DOCUMENT", "LOCATION"}
_CAMPAIGN_UNSUPPORTED_HEADERS = {"LOCATION"}
_CAMPAIGN_UNSUPPORTED_BUTTONS = {"COPY_CODE", "OTP", "FLOW", "CATALOG", "MPM"}
_CAMPAIGN_BODY_VARIABLE_LIMIT = 2
# Automated visit notices. Campaigns must not offer these, even if Meta
# categorised one of them as MARKETING. Prefixes also cover window-specific
# names such as appointment_reminder_1h.
_AUTOMATED_TEMPLATE_PREFIXES = (
    "appointment_booked",
    "appointment_confirm",
    "appointment_confirmed",
    "appointment_rescheduled",
    "appointment_cancelled",
    "appointment_reminder",
    "appointment_feedback",
)


@dataclass(frozen=True)
class TemplateLookup:
    template: WhatsAppTemplate | None
    problem: str | None = None


def resolve_template(
    db: Session,
    *,
    purpose: str,
    name: str,
    language: str,
    name_env: str,
    language_env: str,
    category: str | None,
    body_only: bool,
) -> TemplateLookup:
    """Return the approved template, or the reason it cannot be used.

    ``body_only`` refuses headers and buttons that need values, because the
    caller only fills body variables and Meta would reject the send.
    """
    name = (name or "").strip()
    language = (language or "").strip() or "en"
    if not name:
        return _refuse(purpose, f"The {purpose} template is not configured. Set {name_env} to an approved Meta template.")

    rows = db.query(WhatsAppTemplate).filter(WhatsAppTemplate.name == name).all()
    if not rows:
        return _refuse(
            purpose,
            f"The {purpose} template '{name}' ({name_env}) is not approved locally: it has not been synced "
            "from Meta. Sync templates from Meta first.",
        )
    row = next((item for item in rows if item.language == language), None)
    if row is None:
        found = ", ".join(sorted({item.language for item in rows}))
        return _refuse(
            purpose,
            f"The {purpose} template '{name}' ({name_env}) is not approved in language '{language}'. "
            f"Meta has it in: {found}. Set {language_env} to the exact Meta language code.",
        )
    if row.status != TemplateStatus.approved.value:
        return _refuse(
            purpose,
            f"The {purpose} template '{name}' ({name_env}) is not approved. Its Meta status is {row.status}.",
        )
    actual = (row.category or "").strip().upper()
    if category and actual != category:
        return _refuse(
            purpose,
            f"The {purpose} template '{name}' ({name_env}) is a {actual or 'uncategorised'} template. "
            f"The {purpose} needs a {category} template.",
        )
    if body_only:
        extra = unfillable_component(row)
        if extra:
            return _refuse(purpose, f"The {purpose} template '{name}' ({name_env}) has {extra}, which this notice cannot fill.")
    return TemplateLookup(template=row)


def automated_workflow_template(name: str) -> bool:
    """True when this Meta name belongs to an appointment or feedback workflow.

    Canonical names are always reserved. Names configured for those workflows
    are reserved as well, so a renamed reminder template stays out of campaigns.
    """
    normalized = re.sub(r"[\s-]+", "_", (name or "").strip().lower())
    if not normalized:
        return False
    if any(normalized == prefix or normalized.startswith(f"{prefix}_") for prefix in _AUTOMATED_TEMPLATE_PREFIXES):
        return True
    return normalized in _configured_workflow_names()


def campaign_picker_problem(template: WhatsAppTemplate) -> str | None:
    """Why this synced template must not appear in the campaign builder.

    Only approved MARKETING templates that this product can fill are listed.
    UTILITY templates stay hidden even when approved. Appointment, reminder,
    and feedback templates stay with their automated workflows.
    """
    if template.status != TemplateStatus.approved.value:
        return f"status is {template.status}"
    actual = (template.category or "").strip().upper()
    if actual != MARKETING:
        return f"{actual or 'uncategorised'} category"
    if automated_workflow_template(template.name):
        return "reserved for an automated appointment or feedback workflow"
    extra = campaign_unfillable_component(template)
    if extra:
        return extra
    names = _VARIABLE.findall(_campaign_body_text(template))
    if any(not name.isdigit() for name in names):
        return "named body variables"
    if names and max(int(name) for name in names) > _CAMPAIGN_BODY_VARIABLE_LIMIT:
        return "more than two body variables"
    return None


def campaign_unfillable_component(template: WhatsAppTemplate) -> str | None:
    """Components campaigns cannot supply. JPG, PNG, and MP4 headers are allowed.

    Document headers need a file the media library does not store, so they stay out
    of the campaign picker.
    """
    for component in _components(template):
        kind = str(component.get("type") or "").upper()
        if kind == "HEADER":
            header_format = str(component.get("format") or "TEXT").upper()
            if header_format == "DOCUMENT" or header_format in _CAMPAIGN_UNSUPPORTED_HEADERS:
                return f"a {header_format.lower()} header"
            if header_format == "TEXT" and _VARIABLE.search(str(component.get("text") or "")):
                return "a header variable"
        elif kind == "BUTTONS":
            buttons = component.get("buttons") if isinstance(component.get("buttons"), list) else []
            for button in buttons:
                if not isinstance(button, dict):
                    continue
                if _VARIABLE.search(str(button.get("url") or "")):
                    return "a URL button variable"
                if str(button.get("type") or "").upper() in _CAMPAIGN_UNSUPPORTED_BUTTONS:
                    return f"a {str(button.get('type')).lower()} button"
    return None


def _campaign_body_text(template: WhatsAppTemplate) -> str:
    for component in _components(template):
        if str(component.get("type") or "").upper() == "BODY":
            return str(component.get("text") or "")
    return template.body_preview or ""


def unfillable_component(template: WhatsAppTemplate) -> str | None:
    for component in _components(template):
        kind = str(component.get("type") or "").upper()
        if kind == "HEADER":
            header_format = str(component.get("format") or "TEXT").upper()
            if header_format in _MEDIA_HEADERS:
                return f"a {header_format.lower()} header"
            if _VARIABLE.search(str(component.get("text") or "")):
                return "a header variable"
        elif kind == "BUTTONS":
            buttons = component.get("buttons") if isinstance(component.get("buttons"), list) else []
            for button in buttons:
                if not isinstance(button, dict):
                    continue
                if _VARIABLE.search(str(button.get("url") or "")):
                    return "a URL button variable"
                if str(button.get("type") or "").upper() in {"COPY_CODE", "OTP", "FLOW", "CATALOG", "MPM"}:
                    return f"a {str(button.get('type')).lower()} button"
    return None


def _configured_workflow_names() -> set[str]:
    from app.core.config import get_settings

    settings = get_settings()
    configured = (
        settings.whatsapp_appointment_booked_template_name,
        settings.whatsapp_appointment_confirmed_template_name,
        settings.whatsapp_appointment_rescheduled_template_name,
        settings.whatsapp_appointment_cancelled_template_name,
        settings.whatsapp_appointment_reminder_template_name,
        settings.whatsapp_appointment_reminder_24h_template_name,
        settings.whatsapp_appointment_reminder_1h_template_name,
        settings.whatsapp_appointment_feedback_template_name,
    )
    return {re.sub(r"[\s-]+", "_", item.strip().lower()) for item in configured if item and item.strip()}


def _refuse(purpose: str, message: str) -> TemplateLookup:
    return TemplateLookup(template=None, problem=f"{message} No WhatsApp message was sent.")


def _components(template: WhatsAppTemplate) -> list[dict[str, Any]]:
    raw = template.components if isinstance(template.components, list) else []
    return [item for item in raw if isinstance(item, dict)]
