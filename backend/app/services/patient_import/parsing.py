"""Read CSV/XLSX uploads as text and normalise individual cells. No database access.

Nothing here guesses: ambiguous dates, numbers that a spreadsheet has already mangled,
and unknown codes come back as issues for a person to review.
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from pathlib import PurePath
from zoneinfo import ZoneInfo

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_ROWS = 50_000
MAX_COLUMNS = 100
NULL_TOKENS = {"", "null", "none", "n/a", "#n/a", "nil", "nan"}
CLINIC_TZ = ZoneInfo("Asia/Kolkata")
EARLIEST_BIRTH = date(1900, 1, 1)
EARLIEST_CONSENT = date(2009, 1, 1)
DATE_ORDERS = {"auto", "dmy", "mdy"}

TARGET_FIELDS: dict[str, str] = {
    "full_name": "Full name",
    "given_name": "First name",
    "surname": "Surname",
    "phone": "Phone number",
    "email": "Email",
    "date_of_birth": "Date of birth",
    "age": "Age (years)",
    "gender": "Gender",
    "address": "Address",
    "city": "City",
    "consent_status": "WhatsApp consent status",
    "consent_date": "WhatsApp consent date",
    "consent_source": "WhatsApp consent source",
    "consent_evidence": "WhatsApp consent evidence",
}

CONSENT_FIELDS = frozenset({"consent_status", "consent_date", "consent_source", "consent_evidence"})
AGE_HEADERS = frozenset({"age", "ageyears", "ageinyears", "patientage"})
MAX_AGE = 130
MAX_CITY_LENGTH = 120

# Address is mappable but never suggested: it is not needed for WhatsApp engagement.
_SYNONYMS: dict[str, set[str]] = {
    "phone": {"phone", "phone1", "mobile", "mobileno", "mobilenumber", "phonenumber", "contactno", "whatsappnumber"},
    "given_name": {"givenname", "firstname", "fname"},
    "surname": {"surname", "lastname", "lname", "familyname"},
    "full_name": {"name", "fullname", "patientname"},
    "email": {"email", "emailaddress", "emailid"},
    "date_of_birth": {"birthdate", "dob", "dateofbirth"},
    "age": AGE_HEADERS,
    "gender": {"gender", "sex"},
    "city": {"city", "town"},
    "consent_status": {"whatsappconsent", "consent", "consentstatus", "optin", "whatsappoptin"},
    "consent_date": {"consentdate", "optindate", "consenttimestamp", "consentdatetime"},
    "consent_source": {"consentsource", "optinsource"},
    "consent_evidence": {"consentevidence", "consentreference", "consentform", "evidence"},
}

_GENDERS = {
    "m": "male",
    "male": "male",
    "f": "female",
    "female": "female",
    "t": "transgender",
    "tg": "transgender",
    "transgender": "transgender",
    "o": "other",
    "other": "other",
}
_CONSENT_YES = {"yes", "y", "true", "1", "opted_in", "opted in", "opt-in", "opt in", "consented", "agreed"}
_CONSENT_NO = {"no", "n", "false", "0", "opted_out", "opted out", "opt-out", "opt out", "withdrawn", "stop"}
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_ISO = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T](\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?)?$")
_SLASHED = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})$")
_SERIAL = re.compile(r"^\d{4,6}(\.\d+)?$")


class ImportFileError(Exception):
    pass


@dataclass
class ParsedTable:
    file_format: str
    headers: list[str]
    rows: list[list[str]]
    extra_cells: set[int] = field(default_factory=set)


@dataclass
class Issue:
    code: str
    field: str
    message: str
    severity: str  # error | warning | consent

    def as_dict(self) -> dict:
        return {"code": self.code, "field": self.field, "message": self.message, "severity": self.severity}


def safe_file_name(name: str | None) -> str:
    base = PurePath(name or "upload").name
    return re.sub(r"[^\w.\- ]", "_", base)[:255] or "upload"


def read_table(file_name: str, content: bytes) -> ParsedTable:
    if not content:
        raise ImportFileError("The file is empty.")
    if len(content) > MAX_FILE_BYTES:
        raise ImportFileError("The file is larger than 20 MB. Split it into smaller files.")
    suffix = PurePath(file_name or "").suffix.lower()
    if suffix == ".csv":
        table = _read_csv(content)
    elif suffix == ".xlsx":
        if not content.startswith(b"PK\x03\x04"):
            raise ImportFileError("This is not a valid .xlsx file.")
        table = _read_xlsx(content)
    else:
        raise ImportFileError("Upload a .csv or .xlsx file. Older .xls files must be re-saved as .xlsx.")
    if not table.rows:
        raise ImportFileError("The file has a header row but no patient rows.")
    if len(table.rows) > MAX_ROWS:
        raise ImportFileError(f"The file has more than {MAX_ROWS} rows. Split it into smaller files.")
    return table


def _read_csv(content: bytes) -> ParsedTable:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ImportFileError(
            "The file is not UTF-8 text. In Excel, save it as 'CSV UTF-8 (Comma delimited)'."
        ) from exc
    if "\x00" in text:
        raise ImportFileError("The file contains binary data and is not a CSV.")
    try:
        dialect = csv.Sniffer().sniff(text[:20000], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    records = [row for row in csv.reader(io.StringIO(text, newline=""), dialect)]
    return _table("csv", records)


def _read_xlsx(content: bytes) -> ParsedTable:
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises several unrelated types for damaged files
        raise ImportFileError("The .xlsx file could not be read. Re-save it in Excel and try again.") from exc
    try:
        sheet = workbook.worksheets[0]
        records: list[list[str]] = []
        for values in sheet.iter_rows(values_only=True):
            records.append([_cell_text(value) for value in values[:MAX_COLUMNS + 1]])
            if len(records) > MAX_ROWS + 1:
                break
    finally:
        workbook.close()
    return _table("xlsx", records)


def _cell_text(value) -> str:
    """Spreadsheet cells as text. Floats keep their decimal part so a damaged phone is visible."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, datetime):
        if value.time() == time(0, 0):
            return value.date().isoformat()
        return value.isoformat(sep=" ")
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, float):
        return repr(value)
    return str(value)


def _table(file_format: str, records: list[list[str]]) -> ParsedTable:
    while records and not any(cell.strip() for cell in records[0]):
        records.pop(0)
    if not records:
        raise ImportFileError("The file is empty.")
    raw_headers = records[0]
    while raw_headers and not raw_headers[-1].strip():
        raw_headers = raw_headers[:-1]
    headers = [clean_text(cell) or "" for cell in raw_headers]
    if not headers:
        raise ImportFileError("The first row must contain column names.")
    if len(headers) > MAX_COLUMNS:
        raise ImportFileError(f"The file has more than {MAX_COLUMNS} columns.")
    if any(not header for header in headers):
        raise ImportFileError("Every column in the first row needs a name.")
    lowered = [header.lower() for header in headers]
    if len(set(lowered)) != len(lowered):
        raise ImportFileError("Two columns have the same name. Rename one of them.")
    rows: list[list[str]] = []
    extra: set[int] = set()
    width = len(headers)
    for record in records[1:]:
        if not any(cell.strip() for cell in record):
            continue
        if len(record) > width and any(cell.strip() for cell in record[width:]):
            extra.add(len(rows))
        rows.append((list(record) + [""] * width)[:width])
    return ParsedTable(file_format=file_format, headers=headers, rows=rows, extra_cells=extra)


def available_fields(consent_enabled: bool) -> dict[str, str]:
    if consent_enabled:
        return dict(TARGET_FIELDS)
    return {key: label for key, label in TARGET_FIELDS.items() if key not in CONSENT_FIELDS}


def header_key(header: str) -> str:
    return re.sub(r"[^a-z0-9]", "", header.lower())


def suggest_mapping(headers: list[str], consent_enabled: bool = False) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for header in headers:
        key = header_key(header)
        for target, names in _SYNONYMS.items():
            if target in CONSENT_FIELDS and not consent_enabled:
                continue
            if key in names and target not in mapping:
                mapping[target] = header
                break
    if "given_name" in mapping and "full_name" in mapping:
        mapping.pop("full_name")
    return mapping


def validate_mapping(mapping: dict[str, str], headers: list[str], consent_enabled: bool = False) -> list[str]:
    problems: list[str] = []
    unknown_targets = [target for target in mapping if target not in TARGET_FIELDS]
    if unknown_targets:
        problems.append(f"Unknown fields: {', '.join(sorted(unknown_targets))}.")
    if not consent_enabled and CONSENT_FIELDS & set(mapping):
        problems.append(
            "Consent columns cannot be imported with patient records. Import patients without consent; "
            "consent evidence is imported separately once its source has been verified."
        )
    missing = [source for source in mapping.values() if source not in headers]
    if missing:
        problems.append("Some mapped columns are not in the file.")
    used = list(mapping.values())
    if len(used) != len(set(used)):
        problems.append("Each column can be mapped to only one field.")
    birth_column = mapping.get("date_of_birth")
    if birth_column and header_key(birth_column) in AGE_HEADERS:
        problems.append(
            f"'{birth_column}' holds an age, not a date of birth. Map it to Age (years); "
            "a date of birth is never worked out from an age."
        )
    if "phone" not in mapping:
        problems.append("Map the phone number column.")
    if "full_name" not in mapping and "given_name" not in mapping:
        problems.append("Map either a full name column or a first name column.")
    if "full_name" in mapping and ("given_name" in mapping or "surname" in mapping):
        problems.append("Map either a full name column or first name and surname columns, not both.")
    consent_details = {"consent_date", "consent_source", "consent_evidence"} & set(mapping)
    if consent_details and "consent_status" not in mapping:
        problems.append("Consent details were mapped without a consent status column.")
    return problems


def clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    text = unicodedata.normalize("NFC", str(value))
    text = " ".join(text.split())
    if text.lower() in NULL_TOKENS:
        return None
    return text


def name_key(name: str) -> str:
    folded = unicodedata.normalize("NFKC", name).casefold()
    folded = re.sub(r"[^\w\s]", " ", folded)
    return " ".join(folded.split())


def build_name(full: str | None, given: str | None, surname: str | None) -> tuple[str | None, list[Issue]]:
    issues: list[Issue] = []
    name = full if full is not None else " ".join(part for part in (given, surname) if part)
    if not name or not any(char.isalpha() for char in name):
        issues.append(Issue("name_missing", "name", "Patient name is missing.", "error"))
        return None, issues
    if len(name) > 255:
        issues.append(Issue("name_too_long", "name", "Patient name is longer than 255 characters.", "error"))
        return None, issues
    if not all(_plain_name_char(char) for char in name):
        issues.append(
            Issue(
                "name_unusual_characters",
                "name",
                "Name contains digits, brackets or other symbols. It was kept exactly as written; please review.",
                "warning",
            )
        )
    return name, issues


def _plain_name_char(char: str) -> bool:
    return char in " .'-" or unicodedata.category(char)[0] in {"L", "M"}


def parse_date(value: str, order: str, *, field_name: str) -> tuple[date | None, time | None, Issue | None]:
    text = value.strip()
    match = _ISO.match(text)
    if match:
        year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
        clock = None
        if match.group(4) is not None:
            clock = time(int(match.group(4)), int(match.group(5)), int(match.group(6) or 0))
        return _build_date(year, month, day, clock, field_name)
    match = _SLASHED.match(text)
    if match:
        first, second, year_text = int(match.group(1)), int(match.group(2)), match.group(3)
        if len(year_text) != 4:
            return None, None, Issue(
                "ambiguous_date", field_name, "The year has two digits, so the century is unknown.", "warning"
            )
        year = int(year_text)
        if order == "dmy":
            day, month = first, second
        elif order == "mdy":
            month, day = first, second
        elif first == second or (first > 12 >= second):
            day, month = first, second
        elif second > 12 >= first:
            month, day = first, second
        else:
            return None, None, Issue(
                "ambiguous_date",
                field_name,
                "Day and month could be either way round. Choose the file's date order and validate again.",
                "warning",
            )
        return _build_date(year, month, day, None, field_name)
    if _SERIAL.match(text):
        return None, None, Issue(
            "spreadsheet_serial_date",
            field_name,
            "This looks like a spreadsheet date number. Re-export the column as a date.",
            "warning",
        )
    return None, None, Issue("invalid_date", field_name, "This is not a recognisable date.", "warning")


def _build_date(year: int, month: int, day: int, clock: time | None, field_name: str):
    try:
        return date(year, month, day), clock, None
    except ValueError:
        return None, None, Issue("invalid_date", field_name, "This date does not exist.", "warning")


def parse_birth_date(value: str | None, order: str) -> tuple[date | None, Issue | None]:
    if value is None:
        return None, None
    parsed, _clock, issue = parse_date(value, order, field_name="date_of_birth")
    if issue:
        return None, issue
    if parsed < EARLIEST_BIRTH or parsed > datetime.now(CLINIC_TZ).date():
        return None, Issue(
            "date_out_of_range", "date_of_birth", "Date of birth is in the future or before 1900.", "warning"
        )
    return parsed, None


def parse_gender(value: str | None) -> tuple[str | None, Issue | None]:
    if value is None:
        return None, None
    mapped = _GENDERS.get(value.strip().lower())
    if mapped is None:
        return None, Issue("unknown_gender", "gender", "Gender value is not recognised and was left blank.", "warning")
    return mapped, None


def parse_email(value: str | None) -> tuple[str | None, Issue | None]:
    if value is None:
        return None, None
    cleaned = value.strip().lower()
    if len(cleaned) > 255 or not _EMAIL.match(cleaned):
        return None, Issue("invalid_email", "email", "Email address is not valid and was left blank.", "warning")
    return cleaned, None


def parse_age(value: str | None) -> tuple[int | None, Issue | None]:
    """Whole years only. Decimals, ranges and words are left blank for review rather than rounded."""
    if value is None:
        return None, None
    text = value.strip()
    if not re.fullmatch(r"\d{1,3}", text):
        return None, Issue("invalid_age", "age", "Age is not a whole number of years and was left blank.", "warning")
    years = int(text)
    if years > MAX_AGE:
        return None, Issue("age_out_of_range", "age", f"Age is above {MAX_AGE} and was left blank.", "warning")
    return years, None


def parse_city(value: str | None) -> tuple[str | None, Issue | None]:
    if value is None:
        return None, None
    if len(value) > MAX_CITY_LENGTH:
        return None, Issue("city_too_long", "city", "City is too long and was left blank.", "warning")
    return value, None


def parse_address(value: str | None) -> tuple[str | None, Issue | None]:
    if value is None:
        return None, None
    if len(value) > 1000:
        return None, Issue("address_too_long", "address", "Address is too long and was left blank.", "warning")
    return value, None


def parse_consent(
    status: str | None,
    when: str | None,
    source: str | None,
    evidence: str | None,
    order: str,
    *,
    mapped: bool,
) -> tuple[dict, list[Issue]]:
    """Decide what the source says about WhatsApp consent. Anything unclear needs review."""
    review = {"action": "review", "occurred_at": None, "source": None, "evidence": None}
    if not mapped:
        return review, [
            Issue("consent_not_in_file", "consent", "The file has no consent information. Consent needs review.", "consent")
        ]
    if status is None:
        return review, [Issue("consent_missing", "consent", "No consent recorded for this row.", "consent")]
    lowered = status.strip().lower()
    if lowered in _CONSENT_YES:
        action = "grant"
    elif lowered in _CONSENT_NO:
        action = "withdraw"
    else:
        return review, [Issue("consent_unrecognised", "consent", "Consent status is not recognised.", "consent")]

    occurred: str | None = None
    if when is not None:
        day, clock, issue = parse_date(when, order, field_name="consent_date")
        if issue:
            return review, [Issue(issue.code, "consent_date", issue.message + " Consent needs review.", "consent")]
        if day < EARLIEST_CONSENT or day > datetime.now(CLINIC_TZ).date():
            return review, [
                Issue("consent_date_out_of_range", "consent_date", "Consent date is not plausible.", "consent")
            ]
        local = datetime.combine(day, clock or time(0, 0), tzinfo=CLINIC_TZ)
        occurred = local.astimezone(UTC).isoformat()

    if action == "grant" and not (source or evidence):
        return review, [
            Issue(
                "consent_evidence_missing",
                "consent",
                "Consent is marked yes but there is no source or evidence. Consent needs review.",
                "consent",
            )
        ]
    if source is not None and len(source) > 120:
        return review, [Issue("consent_source_too_long", "consent_source", "Consent source is too long.", "consent")]
    issues: list[Issue] = []
    if action == "grant" and occurred is None:
        issues.append(
            Issue(
                "consent_date_unknown",
                "consent_date",
                "Consent has evidence but no date; it is stored without a date, never the import date.",
                "warning",
            )
        )
    return {"action": action, "occurred_at": occurred, "source": source, "evidence": evidence}, issues
