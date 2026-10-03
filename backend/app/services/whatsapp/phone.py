"""Phone numbers are stored in E.164 and sent to Meta as digits only."""

import re

from app.core.config import get_settings


class PhoneNumberError(ValueError):
    pass


def normalize_phone(value: str, default_country_code: str | None = None) -> str:
    raw = (value or "").strip()
    if not raw:
        raise PhoneNumberError("Phone number is required.")

    digits = re.sub(r"\D", "", raw)
    if raw.startswith("00"):
        digits = digits[2:]
        e164 = f"+{digits}"
    elif raw.startswith("+"):
        e164 = f"+{digits}"
    elif len(digits) == 10:
        country = default_country_code if default_country_code is not None else get_settings().default_country_code
        country = re.sub(r"\D", "", country)
        e164 = f"+{country}{digits}"
    else:
        e164 = f"+{digits}"

    national_length = len(e164) - 1
    if national_length < 8 or national_length > 15:
        raise PhoneNumberError("Enter a valid phone number with country code.")
    return e164


def to_whatsapp_recipient(e164: str) -> str:
    return e164.lstrip("+")
