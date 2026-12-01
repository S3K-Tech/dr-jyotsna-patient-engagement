"""Limit outbound WhatsApp in the test clinic to the configured numbers.

An empty WHATSAPP_TEST_RECIPIENTS list does not filter. A non-empty list
suppresses every other patient. The visit is still saved.
"""

from __future__ import annotations

import logging

from app.core.config import Settings
from app.services.whatsapp.phone import PhoneNumberError, normalize_phone

logger = logging.getLogger(__name__)


def test_recipient_block(settings: Settings, phone: str) -> str | None:
    """None when this number may be messaged. A reason when the test list excludes it."""
    raw = (settings.whatsapp_test_recipients or "").strip()
    if not raw:
        return None
    allowed: set[str] = set()
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            allowed.add(normalize_phone(part))
        except PhoneNumberError:
            logger.warning("WHATSAPP_TEST_RECIPIENTS contains a number that could not be read. It was ignored.")
    try:
        patient_phone = normalize_phone(phone)
    except PhoneNumberError:
        return (
            "This patient's number could not be checked against the test recipient list. "
            "No WhatsApp message was sent."
        )
    if patient_phone not in allowed:
        return (
            "WhatsApp messages in this environment are limited to the configured test number. "
            "This patient was not messaged."
        )
    return None
