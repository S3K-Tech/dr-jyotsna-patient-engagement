"""Phone numbers are stored in E.164 and sent to Meta as digits only.

Indian numbers (+91) must be 10-digit mobiles starting with 6-9. Values that would
need a guess to repair (scientific notation, a trailing .0, several numbers in one
cell, a doubled country code) are rejected with a reviewable error code.
"""

import re
from dataclasses import dataclass

from app.core.config import get_settings

INDIA = "91"
NULL_TOKENS = {"", "null", "none", "n/a", "#n/a", "nil", "nan"}

_SCIENTIFIC = re.compile(r"^[+-]?\d+(\.\d+)?[eE][+-]?\d+$")
_DECIMAL = re.compile(r"^\+?\d+\.\d+$")
_SEPARATORS = re.compile(r"[/,;|&\n\r]|\bor\b|\band\b", re.IGNORECASE)
_ALLOWED = re.compile(r"^\+?[\d\s\-()]+$")


class PhoneNumberError(ValueError):
    def __init__(self, message: str, code: str = "invalid") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ParsedPhone:
    e164: str
    notes: tuple[str, ...] = ()


def parse_phone(value: str | None, default_country_code: str | None = None) -> ParsedPhone:
    raw = (value or "").strip()
    if raw.lower() in NULL_TOKENS:
        raise PhoneNumberError("Phone number is required.", "missing")

    compact = re.sub(r"\s", "", raw)
    if _SCIENTIFIC.match(compact):
        raise PhoneNumberError(
            "Phone number is in scientific notation, so digits were lost in a spreadsheet. "
            "Re-export the column as text.",
            "scientific_notation",
        )
    if _DECIMAL.match(compact):
        raise PhoneNumberError(
            "Phone number has a decimal part (for example a trailing .0). Re-export the column as text.",
            "decimal_suffix",
        )
    if _SEPARATORS.search(raw):
        raise PhoneNumberError("The cell contains more than one phone number.", "multiple_numbers")
    if not _ALLOWED.match(raw) or raw.count("+") > 1:
        raise PhoneNumberError("Phone number contains characters that are not part of a number.", "malformed")

    digits = re.sub(r"\D", "", raw)
    if default_country_code is None:
        default_country_code = get_settings().default_country_code
    country = re.sub(r"\D", "", default_country_code)
    notes: list[str] = []

    if raw.startswith("+"):
        full = digits
    elif digits.startswith("00"):
        full = digits[2:]
    elif len(digits) == 10:
        full = country + digits
    elif len(digits) == 11 and digits.startswith("0"):
        full = country + digits[1:]
        notes.append("trunk_zero_removed")
    elif len(digits) == len(country) + 10 and digits.startswith(country):
        full = digits
    else:
        raise PhoneNumberError(
            "Phone number length is ambiguous without a country code. Add the country code with a leading +.",
            "ambiguous_length",
        )

    if not full or full.startswith("0"):
        raise PhoneNumberError("Country code cannot start with 0.", "invalid_country_code")

    if full.startswith(INDIA):
        national = full[len(INDIA):]
        if len(national) == 11 and national.startswith("0"):
            national = national[1:]
            notes.append("trunk_zero_removed")
        if len(national) == 12 and national.startswith(INDIA):
            raise PhoneNumberError("Country code 91 appears twice.", "duplicate_country_code")
        if len(national) != 10:
            raise PhoneNumberError("Indian mobile numbers have 10 digits after +91.", "invalid_length")
        if national[0] in "12345":
            raise PhoneNumberError(
                "This looks like an Indian landline, which cannot receive the clinic's WhatsApp messages.",
                "landline",
            )
        if national[0] not in "6789":
            raise PhoneNumberError("Indian mobile numbers start with 6, 7, 8 or 9.", "invalid_number")
        full = INDIA + national
    elif not 8 <= len(full) <= 15:
        raise PhoneNumberError("Enter a valid phone number with country code.", "invalid_length")

    return ParsedPhone(e164=f"+{full}", notes=tuple(notes))


def normalize_phone(value: str, default_country_code: str | None = None) -> str:
    return parse_phone(value, default_country_code).e164


def normalize_whatsapp_sender(wa_id: str) -> str:
    """Meta's wa_id is already canonical digits; only shape-check it."""
    digits = re.sub(r"\D", "", wa_id or "")
    if not 8 <= len(digits) <= 15 or digits.startswith("0"):
        raise PhoneNumberError("WhatsApp sender id is not a valid number.", "invalid_sender")
    return f"+{digits}"


def is_indian(e164: str) -> bool:
    return e164.startswith(f"+{INDIA}")


def to_whatsapp_recipient(e164: str) -> str:
    return e164.lstrip("+")
