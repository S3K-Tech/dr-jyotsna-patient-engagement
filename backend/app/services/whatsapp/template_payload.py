"""Build Cloud API template components from a stored Meta template and clinic content."""

from __future__ import annotations

import re
from typing import Any

from app.models.content import Content
from app.models.patient import Patient
from app.models.whatsapp import WhatsAppTemplate
from app.services.content.storage import MediaStorage
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError


def build_template_components(
    template: WhatsAppTemplate,
    patient: Patient,
    content: Content | None,
    storage: MediaStorage,
) -> list[dict[str, Any]]:
    raw_components = template.components if isinstance(template.components, list) else []
    components: list[dict[str, Any]] = []

    for item in raw_components:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("type") or "").upper()
        if kind == "HEADER":
            header = _header_component(item, content, storage)
            if header:
                components.append(header)
        elif kind == "BODY":
            body = _body_component(item, patient)
            if body:
                components.append(body)
    return components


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


def _body_component(item: dict[str, Any], patient: Patient) -> dict[str, Any] | None:
    text = str(item.get("text") or "")
    indexes = [int(value) for value in re.findall(r"\{\{(\d+)\}\}", text)]
    count = max(indexes) if indexes else 0
    if count == 0:
        return None
    if count > 1:
        raise MetaAPIError(
            "This template has more than one body variable. "
            "The first release fills only {{1}} with the patient's first name."
        )
    first_name = patient.name.strip().split()[0] if patient.name.strip() else "there"
    return {
        "type": "body",
        "parameters": [{"type": "text", "text": first_name}],
    }
