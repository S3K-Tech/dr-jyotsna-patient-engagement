"""Build Cloud API template components from a stored Meta template and clinic content.

Body variables are positional:
  {{1}} = the patient's first name
  {{2}} = the campaign message written by the clinic
"""

from __future__ import annotations

import re
from typing import Any

from app.models.content import Content
from app.models.patient import Patient
from app.models.whatsapp import WhatsAppTemplate
from app.services.content.storage import MediaStorage
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError

MAX_BODY_VARIABLES = 2
_VARIABLE = re.compile(r"\{\{\s*([^{}]*?)\s*\}\}")


def template_body_text(template: WhatsAppTemplate) -> str:
    for item in _components(template):
        if str(item.get("type") or "").upper() == "BODY":
            return str(item.get("text") or "")
    return template.body_preview or ""


def template_header_format(template: WhatsAppTemplate) -> str | None:
    for item in _components(template):
        if str(item.get("type") or "").upper() == "HEADER":
            header_format = str(item.get("format") or "").upper()
            if header_format in {"IMAGE", "VIDEO", "DOCUMENT"}:
                return header_format
    return None


def body_variable_count(text: str) -> int:
    """Return how many positional variables the body uses. Raises for formats this app cannot fill."""
    names = _VARIABLE.findall(text or "")
    if not names:
        return 0
    if any(not name.isdigit() for name in names):
        raise MetaAPIError("This template uses named variables, which campaigns cannot fill yet.")
    count = max(int(name) for name in names)
    if count > MAX_BODY_VARIABLES:
        raise MetaAPIError(
            "This template has more than two variables. Campaigns fill {{1}} with the patient's first name "
            "and {{2}} with the campaign message."
        )
    return count


def first_name(patient_name: str) -> str:
    cleaned = (patient_name or "").strip()
    return cleaned.split()[0] if cleaned else "there"


def parameter_text(value: str) -> str:
    """Meta rejects template parameters containing new lines, tabs, or long runs of spaces."""
    return " ".join((value or "").split())


def body_values(template: WhatsAppTemplate, patient_name: str, message_text: str | None) -> list[str]:
    count = body_variable_count(template_body_text(template))
    values: list[str] = []
    if count >= 1:
        values.append(first_name(patient_name))
    if count >= 2:
        message = parameter_text(message_text or "")
        if not message:
            raise MetaAPIError("This template needs the campaign message, but the campaign has no message text.")
        values.append(message)
    return values


def render_body(template: WhatsAppTemplate, patient_name: str, message_text: str | None) -> str:
    text = template_body_text(template)
    values = body_values(template, patient_name, message_text)

    def substitute(match: re.Match[str]) -> str:
        index = int(match.group(1)) - 1
        return values[index] if 0 <= index < len(values) else match.group(0)

    return _VARIABLE.sub(substitute, text)


def build_template_components(
    template: WhatsAppTemplate,
    patient: Patient,
    content: Content | None,
    storage: MediaStorage,
    message_text: str | None = None,
) -> list[dict[str, Any]]:
    components: list[dict[str, Any]] = []
    for item in _components(template):
        kind = str(item.get("type") or "").upper()
        if kind == "HEADER":
            header = _header_component(item, content, storage)
            if header:
                components.append(header)
        elif kind == "BODY":
            values = body_values(template, patient.name, message_text)
            if values:
                components.append(
                    {
                        "type": "body",
                        "parameters": [{"type": "text", "text": value} for value in values],
                    }
                )
    return components


def _components(template: WhatsAppTemplate) -> list[dict[str, Any]]:
    raw = template.components if isinstance(template.components, list) else []
    return [item for item in raw if isinstance(item, dict)]


def _header_component(
    item: dict[str, Any],
    content: Content | None,
    storage: MediaStorage,
) -> dict[str, Any] | None:
    header_format = str(item.get("format") or "").upper()
    if header_format not in {"IMAGE", "VIDEO", "DOCUMENT"}:
        return None
    if content is None or not content.storage_key:
        raise MetaAPIError(
            "This template expects a media header, but the campaign has no uploaded file "
            "with a public URL Meta can fetch."
        )
    url = storage.public_url(content.storage_key)
    if not url:
        raise MetaAPIError(
            "Set STORAGE_PUBLIC_BASE_URL to a public https address so Meta can fetch campaign media."
        )
    media_type = header_format.lower()
    return {
        "type": "header",
        "parameters": [{"type": media_type, media_type: {"link": url}}],
    }
