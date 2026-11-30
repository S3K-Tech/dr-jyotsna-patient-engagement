"""Fill an approved Meta template for a post-visit feedback request.

The template is not created or submitted by this app. A request is sent only
when a matching row is already stored as approved.

Body variables, in order:
  {{1}} patient first name

URL button:
  {{1}} a private token. The template's own URL supplies the host and path.

Named variables, extra body variables, a media header, or a URL button that
cannot carry the token make the template invalid. WhatsApp is not contacted.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.models.whatsapp import WhatsAppTemplate
from app.services.whatsapp.meta_whatsapp_service import MetaAPIError
from app.services.whatsapp.template_payload import first_name, parameter_text, template_body_text

_VARIABLE = re.compile(r"\{\{\s*([^{}]*?)\s*\}\}")
_MEDIA_HEADERS = {"IMAGE", "VIDEO", "DOCUMENT"}


@dataclass(frozen=True)
class FeedbackTemplatePlan:
    body_parameters: list[str]
    button_index: int | None
    token_parameter: str


def feedback_first_name(patient_name: str) -> str:
    return parameter_text(first_name(patient_name)) or "there"


def render_feedback_body(template: WhatsAppTemplate, patient_name: str) -> str:
    text = template_body_text(template)
    values = _body_values(text, patient_name)

    def substitute(match: re.Match[str]) -> str:
        index = int(match.group(1)) - 1
        return values[index] if 0 <= index < len(values) else match.group(0)

    return _VARIABLE.sub(substitute, text)


def build_feedback_components(
    template: WhatsAppTemplate,
    *,
    patient_name: str,
    token: str,
) -> list[dict[str, Any]]:
    plan = plan_feedback_template(template, patient_name=patient_name, token=token)
    components: list[dict[str, Any]] = []
    if plan.body_parameters:
        components.append(
            {
                "type": "body",
                "parameters": [{"type": "text", "text": value} for value in plan.body_parameters],
            }
        )
    if plan.button_index is not None:
        components.append(
            {
                "type": "button",
                "sub_type": "url",
                "index": str(plan.button_index),
                "parameters": [{"type": "text", "text": plan.token_parameter}],
            }
        )
    return components


def plan_feedback_template(
    template: WhatsAppTemplate,
    *,
    patient_name: str,
    token: str,
) -> FeedbackTemplatePlan:
    _reject_media_header(template)
    body_parameters = _body_values(template_body_text(template), patient_name)
    button_index = _url_button_index(template)
    safe_token = parameter_text(token)
    if not safe_token or safe_token != token:
        raise MetaAPIError(
            "The feedback link token cannot be sent in this template. No WhatsApp message was sent."
        )
    return FeedbackTemplatePlan(
        body_parameters=body_parameters,
        button_index=button_index,
        token_parameter=safe_token,
    )


def _body_values(text: str, patient_name: str) -> list[str]:
    names = _VARIABLE.findall(text or "")
    if not names:
        return []
    if any(not name.isdigit() for name in names):
        raise MetaAPIError(
            "The feedback template uses named variables, which this app cannot fill. "
            "Use a positional {{1}} for the patient's first name. No WhatsApp message was sent."
        )
    count = max(int(name) for name in names)
    if count > 1:
        raise MetaAPIError(
            "The feedback template has more than one body variable. "
            "Only {{1}}, the patient's first name, can be filled. No WhatsApp message was sent."
        )
    if count == 1:
        return [feedback_first_name(patient_name)]
    return []


def _url_button_index(template: WhatsAppTemplate) -> int | None:
    """Index of a URL button that needs the private token.

    The approved appointment_feedback_request template uses a static URL, so it
    is sent with body variables only. A template whose URL is ``{{1}}`` still
    receives the token. Anything else is refused.
    """
    found: list[tuple[int, str]] = []
    for component in _components(template):
        if str(component.get("type") or "").upper() != "BUTTONS":
            continue
        buttons = component.get("buttons") if isinstance(component.get("buttons"), list) else []
        for index, button in enumerate(buttons):
            if not isinstance(button, dict):
                continue
            if str(button.get("type") or "").upper() == "URL":
                found.append((index, str(button.get("url") or "")))
    if not found:
        return None
    if len(found) != 1:
        raise MetaAPIError(
            "The feedback template needs one URL button. No WhatsApp message was sent."
        )
    index, url = found[0]
    names = _VARIABLE.findall(url)
    if not names:
        return None
    if names != ["1"]:
        raise MetaAPIError(
            "The feedback template URL button must use only {{1}} for the private link. "
            "No WhatsApp message was sent."
        )
    return index


def _reject_media_header(template: WhatsAppTemplate) -> None:
    for component in _components(template):
        if str(component.get("type") or "").upper() != "HEADER":
            continue
        if str(component.get("format") or "").upper() in _MEDIA_HEADERS:
            raise MetaAPIError(
                "The feedback template has a media header, which this request cannot fill. "
                "No WhatsApp message was sent."
            )


def _components(template: WhatsAppTemplate) -> list[dict[str, Any]]:
    raw = template.components if isinstance(template.components, list) else []
    return [item for item in raw if isinstance(item, dict)]
