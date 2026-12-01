"""Meta WhatsApp Cloud API client.

All Graph API calls live here. Route handlers and campaign code call this service.
Access tokens are read from the environment and are never logged.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.services.whatsapp.phone import to_whatsapp_recipient

_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class MetaAPIError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: int | None = None,
        retryable: bool = False,
        ambiguous: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.retryable = retryable
        self.ambiguous = ambiguous


class MetaConfigurationError(MetaAPIError):
    def __init__(self, message: str) -> None:
        super().__init__(message, retryable=False)


@dataclass(frozen=True)
class SentMessage:
    whatsapp_message_id: str
    # Meta's send response. "accepted" means the request was taken, not that a phone received it.
    # "held_for_quality_assessment" means WhatsApp has not released the message.
    message_status: str = "accepted"


class MetaWhatsAppService:
    def __init__(self, settings: Settings | None = None, client: httpx.Client | None = None) -> None:
        self.settings = settings or get_settings()
        self._client = client

    def send_template(
        self,
        *,
        to_e164: str,
        template_name: str,
        language_code: str,
        components: list[dict[str, Any]] | None = None,
    ) -> SentMessage:
        template: dict[str, Any] = {
            "name": template_name,
            "language": {"code": language_code},
        }
        if components:
            template["components"] = components
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to_whatsapp_recipient(to_e164),
            "type": "template",
            "template": template,
        }
        return self._send(payload)

    def send_text(self, *, to_e164: str, body: str) -> SentMessage:
        text = body.strip()
        if not text:
            raise MetaAPIError("Cannot send an empty WhatsApp message.")
        if len(text) > 4096:
            raise MetaAPIError("WhatsApp text messages must be 4096 characters or fewer.")
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to_whatsapp_recipient(to_e164),
            "type": "text",
            "text": {"preview_url": False, "body": text},
        }
        return self._send(payload)

    def send_interactive(
        self,
        *,
        to_e164: str,
        body: str,
        kind: str,
        sections: list[dict[str, Any]],
        list_button: str = "Choose",
    ) -> SentMessage:
        text = body.strip()
        if not text:
            raise MetaAPIError("Cannot send an empty WhatsApp message.")
        text = text[:1024]
        rows = _interactive_rows(sections)
        if not rows:
            raise MetaAPIError("WhatsApp interactive messages need at least one option.")
        if kind == "buttons" and len(rows) <= 3 and all(len(row["title"]) <= 20 for row in rows):
            payload = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": to_whatsapp_recipient(to_e164),
                "type": "interactive",
                "interactive": {
                    "type": "button",
                    "body": {"text": text},
                    "action": {
                        "buttons": [
                            {"type": "reply", "reply": {"id": row["id"][:256], "title": row["title"][:20]}}
                            for row in rows[:3]
                        ]
                    },
                },
            }
            return self._send(payload)
        button_label = (list_button or "Choose").strip()[:20] or "Choose"
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to_whatsapp_recipient(to_e164),
            "type": "interactive",
            "interactive": {
                "type": "list",
                "body": {"text": text},
                "action": {
                    "button": button_label,
                    "sections": _list_sections(sections),
                },
            },
        }
        return self._send(payload)

    def list_message_templates(self) -> list[dict[str, Any]]:
        waba = self.settings.whatsapp_business_account_id.strip()
        if not waba:
            raise MetaConfigurationError(
                "WHATSAPP_BUSINESS_ACCOUNT_ID is required to list message templates."
            )
        self._require_credentials()
        templates: list[dict[str, Any]] = []
        url = f"{self._base}/{waba}/message_templates"
        params: dict[str, Any] | None = {"limit": 100}
        while url:
            body = self._request("GET", url, params=params)
            templates.extend(body.get("data") or [])
            url = (body.get("paging") or {}).get("next")
            params = None
        return templates

    def _send(self, payload: dict[str, Any]) -> SentMessage:
        phone_number_id = self.settings.whatsapp_phone_number_id.strip()
        self._require_credentials()
        url = f"{self._base}/{phone_number_id}/messages"
        body = self._request("POST", url, json_body=payload)
        messages = body.get("messages") or []
        if not messages or not messages[0].get("id"):
            raise MetaAPIError("WhatsApp Cloud API did not return a message id.")
        message_status = str(messages[0].get("message_status") or "accepted").strip().lower() or "accepted"
        return SentMessage(whatsapp_message_id=messages[0]["id"], message_status=message_status)

    @property
    def _base(self) -> str:
        version = self.settings.whatsapp_api_version.strip()
        return f"{self.settings.whatsapp_graph_base_url.rstrip('/')}/{version}"

    def _require_credentials(self) -> None:
        if not self.settings.whatsapp_phone_number_id.strip() or not self.settings.whatsapp_access_token.strip():
            raise MetaConfigurationError(
                "WhatsApp Cloud API credentials are missing. "
                "Set WHATSAPP_PHONE_NUMBER_ID and WHATSAPP_ACCESS_TOKEN on the backend."
            )

    def _request(
        self,
        method: str,
        url: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self.settings.whatsapp_access_token}"}
        attempts = max(1, self.settings.whatsapp_max_retries)
        last_error: MetaAPIError | None = None
        for attempt in range(attempts):
            try:
                response = self._http(method, url, headers=headers, json_body=json_body, params=params)
            except httpx.TimeoutException as exc:
                raise MetaAPIError(
                    "WhatsApp request timed out before a message id was confirmed. "
                    "It was not retried, so a patient is not sent a duplicate.",
                    ambiguous=True,
                ) from exc
            except httpx.TransportError as exc:
                last_error = MetaAPIError(
                    "Could not reach the WhatsApp Cloud API.",
                    retryable=True,
                )
                if attempt + 1 >= attempts:
                    raise last_error from exc
                time.sleep(self._backoff(attempt, None))
                continue

            if response.status_code < 400:
                data = response.json()
                if not isinstance(data, dict):
                    raise MetaAPIError("Unexpected WhatsApp Cloud API response.")
                return data

            error = _parse_error(response)
            last_error = error
            if error.retryable and attempt + 1 < attempts:
                time.sleep(self._backoff(attempt, response))
                continue
            raise error

        raise last_error or MetaAPIError("WhatsApp request failed.")

    def _http(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str],
        json_body: dict[str, Any] | None,
        params: dict[str, Any] | None,
    ) -> httpx.Response:
        if self._client is not None:
            return self._client.request(method, url, headers=headers, json=json_body, params=params)
        with httpx.Client(timeout=httpx.Timeout(20.0, connect=10.0)) as client:
            return client.request(method, url, headers=headers, json=json_body, params=params)

    @staticmethod
    def _backoff(attempt: int, response: httpx.Response | None) -> float:
        if response is not None:
            retry_after = response.headers.get("retry-after")
            if retry_after and retry_after.isdigit():
                return min(float(retry_after), 30.0)
        return min(2**attempt, 8)


def _parse_error(response: httpx.Response) -> MetaAPIError:
    message = f"WhatsApp Cloud API request failed ({response.status_code})."
    error_code = None
    try:
        body = response.json()
    except ValueError:
        body = None
    if isinstance(body, dict):
        error = body.get("error") or {}
        if isinstance(error, dict):
            message = str(error.get("message") or message)[:500]
            error_code = error.get("code")
            if isinstance(error_code, str) and error_code.isdigit():
                error_code = int(error_code)
    return MetaAPIError(
        message,
        status_code=response.status_code,
        error_code=error_code if isinstance(error_code, int) else None,
        retryable=response.status_code in _RETRYABLE_STATUS,
    )


def _interactive_rows(sections: list[dict[str, Any]]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for section in sections:
        for row in section.get("rows") or []:
            title = " ".join(str(row.get("title") or "").split())
            row_id = str(row.get("id") or "").strip()
            if not title or not row_id:
                continue
            rows.append({"id": row_id[:200], "title": title[:24]})
            if len(rows) >= 10:
                return rows
    return rows


def _list_sections(sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    built: list[dict[str, Any]] = []
    remaining = 10
    used_titles: set[str] = set()
    used_ids: set[str] = set()
    for section in sections:
        rows: list[dict[str, str]] = []
        for row in section.get("rows") or []:
            if remaining <= 0:
                break
            title = " ".join(str(row.get("title") or "").split())[:24]
            row_id = str(row.get("id") or "").strip()[:200]
            if not title or not row_id or row_id in used_ids:
                continue
            title = _unique_title(title, used_titles)
            item: dict[str, str] = {"id": row_id, "title": title}
            description = " ".join(str(row.get("description") or "").split())[:72]
            if description:
                item["description"] = description
            rows.append(item)
            used_ids.add(row_id)
            remaining -= 1
        if not rows:
            continue
        title = " ".join(str(section.get("title") or "Options").split())[:24] or "Options"
        built.append({"title": title, "rows": rows})
        if remaining <= 0:
            break
    if not built:
        raise MetaAPIError("WhatsApp interactive messages need at least one option.")
    return built


def _unique_title(title: str, used: set[str]) -> str:
    candidate = title[:24] or "Option"
    index = 2
    while candidate in used:
        suffix = f" {index}"
        candidate = f"{title[: max(1, 24 - len(suffix))].rstrip()}{suffix}"
        index += 1
    used.add(candidate)
    return candidate
