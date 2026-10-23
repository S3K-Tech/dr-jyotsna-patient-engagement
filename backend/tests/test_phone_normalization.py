"""Strict phone parsing for admin entry and spreadsheet import. Synthetic numbers only."""

import pytest

from app.services.whatsapp.phone import (
    PhoneNumberError,
    normalize_phone,
    normalize_whatsapp_sender,
    parse_phone,
)


@pytest.mark.parametrize(
    "raw",
    [
        "9876543210",
        "98765 43210",
        "98765-43210",
        "(98765) 43210",
        "+91 98765 43210",
        "+919876543210",
        "919876543210",
        "0091 9876543210",
        "  +91-98765-43210  ",
    ],
)
def test_valid_indian_mobiles(raw):
    parsed = parse_phone(raw, "91")
    assert parsed.e164 == "+919876543210"
    assert parsed.notes == ()


@pytest.mark.parametrize("first", ["6", "7", "8", "9"])
def test_mobile_series(first):
    assert normalize_phone(f"{first}123456789", "91") == f"+91{first}123456789"


@pytest.mark.parametrize("raw", ["09876543210", "+91 09876543210", "+91-0-9876543210"])
def test_trunk_zero_is_removed_and_reported(raw):
    parsed = parse_phone(raw, "91")
    assert parsed.e164 == "+919876543210"
    assert parsed.notes == ("trunk_zero_removed",)


@pytest.mark.parametrize(
    "raw,code",
    [
        ("020-24451234", "landline"),
        ("+91 20 2445 1234", "landline"),
        ("011 23456789", "landline"),
        ("+91 0123456789", "invalid_number"),
        ("", "missing"),
        ("   ", "missing"),
        ("NULL", "missing"),
        ("null", "missing"),
        ("N/A", "missing"),
        (None, "missing"),
        ("9876543210 / 9000012345", "multiple_numbers"),
        ("9876543210, 9000012345", "multiple_numbers"),
        ("9876543210;9000012345", "multiple_numbers"),
        ("9876543210 or 9000012345", "multiple_numbers"),
        ("9.87654E+09", "scientific_notation"),
        ("9.876543210e9", "scientific_notation"),
        ("9876543210.0", "decimal_suffix"),
        ("+919876543210.0", "decimal_suffix"),
        ("12345678", "ambiguous_length"),
        ("987654321", "ambiguous_length"),
        ("98765432101", "ambiguous_length"),
        ("+91 987654321", "invalid_length"),
        ("+91 98765432101", "invalid_length"),
        ("+91 919876543210", "duplicate_country_code"),
        ("+09876543210", "invalid_country_code"),
        ("98765abc10", "malformed"),
        ("+91+9876543210", "malformed"),
        ("ext. 9876543210", "malformed"),
        ("+1234567", "invalid_length"),
        ("+1234567890123456", "invalid_length"),
    ],
)
def test_rejected_values_carry_a_reviewable_code(raw, code):
    with pytest.raises(PhoneNumberError) as excinfo:
        parse_phone(raw, "91")
    assert excinfo.value.code == code


def test_international_numbers_with_plus_are_kept():
    assert normalize_phone("+1 415 555 2671") == "+14155552671"
    assert normalize_phone("+44 7700 900123") == "+447700900123"


def test_whatsapp_sender_ids_are_shape_checked_only():
    assert normalize_whatsapp_sender("14155552671") == "+14155552671"
    assert normalize_whatsapp_sender("912024451234") == "+912024451234"
    with pytest.raises(PhoneNumberError):
        normalize_whatsapp_sender("123")
