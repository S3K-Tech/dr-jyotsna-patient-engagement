"""Read-only schema and data check before (and after) the patient import migration.

Usage, from backend/ on the host, or from the backend container (WORKDIR /app).
PYTHONPATH is not required:

    python scripts/check_import_readiness.py [--save baseline.json] [--compare baseline.json]
    python scripts/check_import_readiness.py --save baseline.json --overwrite

    docker compose exec backend python scripts/check_import_readiness.py --save baseline.json

The import migration is e2d7b4c9a610. A database at that revision or any later descendant,
including f8c2a91d4e77 and d5e1a7c3b920, counts as migrated.

Runs inside a read-only transaction and prints aggregate counts only: no names, phone
numbers, or credentials. --save writes those aggregates to a new file. It never writes to
the database, and it refuses to replace an existing baseline unless --overwrite is given.
Exits with status 1 if something would block the migration.
"""

import argparse
import json
import os
import sys
from pathlib import Path

# Run as a file, Python puts scripts/ on the path rather than backend/, so `app` would not import.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alembic.config import Config  # noqa: E402
from alembic.script import ScriptDirectory  # noqa: E402
from alembic.script.revision import RevisionError  # noqa: E402
from sqlalchemy import create_engine, inspect, text  # noqa: E402
from sqlalchemy.engine import Connection, Engine  # noqa: E402

from app.core.config import get_settings  # noqa: E402

BACKEND_ROOT = Path(__file__).resolve().parents[1]
IMPORT_MIGRATION = "e2d7b4c9a610"
PREVIOUS = "a1b2c3d4e5f6"
ADDED_PATIENT_COLUMNS = {
    "is_primary_contact",
    "date_of_birth",
    "gender",
    "address",
    "source",
    "review_reason",
    "import_batch_id",
}
ADDED_TABLES = {"patient_import_batches", "patient_import_rows", "patient_consent_events"}
BASELINE_COUNTS = (
    "patients",
    "patients_inactive",
    "whatsapp_opted_in",
    "whatsapp_opted_out",
    "conversations",
    "messages",
    "campaigns",
    "campaign_recipients",
    "appointments",
    "reminders_scheduled",
    "reminders_sent",
)
COUNT_QUERIES = (
    ("patients", "patients", "SELECT count(*) FROM patients"),
    ("patients", "patients_inactive", "SELECT count(*) FROM patients WHERE status <> 'active'"),
    (
        "patient_opt_ins",
        "whatsapp_opted_in",
        "SELECT count(*) FROM patient_opt_ins WHERE channel = 'whatsapp' AND opted_in AND opted_out_at IS NULL",
    ),
    (
        "patient_opt_ins",
        "whatsapp_opted_out",
        "SELECT count(*) FROM patient_opt_ins WHERE channel = 'whatsapp' AND opted_out_at IS NOT NULL",
    ),
    ("conversations", "conversations", "SELECT count(*) FROM conversations"),
    ("messages", "messages", "SELECT count(*) FROM messages"),
    ("campaigns", "campaigns", "SELECT count(*) FROM campaigns"),
    ("campaign_recipients", "campaign_recipients", "SELECT count(*) FROM campaign_recipients"),
    ("appointments", "appointments", "SELECT count(*) FROM appointments"),
    (
        "appointment_reminders",
        "reminders_scheduled",
        "SELECT count(*) FROM appointment_reminders WHERE status = 'scheduled'",
    ),
    (
        "appointment_reminders",
        "reminders_sent",
        "SELECT count(*) FROM appointment_reminders WHERE status = 'sent'",
    ),
)
REPORT_KEYS = (
    "dialect",
    "alembic_version",
    "code_heads",
    "import_migration_applied",
    "migration_columns_present",
    "migration_tables_present",
    "missing_schema_objects",
    "phone_index_unique",
    "primary_phone_index_present",
    "duplicate_phone_groups",
    "phones_not_e164",
    "counts",
    "changed_since_baseline",
    "blockers",
)
FORBIDDEN_FIELDS = {"name", "phone_number", "email", "address", "raw", "date_of_birth"}


def scalar(conn: Connection, sql: str) -> int:
    return int(conn.execute(text(sql)).scalar() or 0)


def alembic_scripts() -> ScriptDirectory:
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    return ScriptDirectory.from_config(config)


def revision_includes(scripts: ScriptDirectory, revision: str, target: str) -> bool:
    """True when `revision` is `target` or a later descendant of it.

    Walks Alembic's revision graph from `revision` back to the base. The database
    version does not have to equal `target`.
    """

    if not revision or not target:
        return False
    try:
        # iterate_revisions is lazy: an unknown revision raises while it is consumed.
        # A blank version id raises AssertionError inside Alembic instead of RevisionError.
        return any(item.revision == target for item in scripts.iterate_revisions(revision, "base"))
    except (RevisionError, AssertionError):
        return False


def migration_applied(scripts: ScriptDirectory, versions: list[str]) -> bool:
    return any(revision_includes(scripts, version, IMPORT_MIGRATION) for version in versions)


def begin_read_only(conn: Connection, dialect: str) -> None:
    """Reject writes on this connection. PostgreSQL keeps the transaction read-only;
    SQLite rejects every modification for the rest of the connection.
    """

    if dialect == "postgresql":
        conn.execute(text("SET TRANSACTION READ ONLY"))
    elif dialect == "sqlite":
        conn.execute(text("PRAGMA query_only = ON"))


def _is_e164(phone: str | None) -> bool:
    value = phone or ""
    if not value.startswith("+"):
        return False
    digits = value[1:]
    return digits.isdigit() and 8 <= len(digits) <= 15


def _looks_like_phone(value: str) -> bool:
    return _is_e164(value)


def _reject_patient_data(payload: object) -> None:
    if isinstance(payload, dict):
        leaked = FORBIDDEN_FIELDS & set(payload)
        if leaked:
            raise RuntimeError(f"Refusing to write patient fields: {sorted(leaked)}")
        for value in payload.values():
            _reject_patient_data(value)
    elif isinstance(payload, list):
        for item in payload:
            _reject_patient_data(item)
    elif isinstance(payload, str) and _looks_like_phone(payload):
        raise RuntimeError("Refusing to write a phone number into the readiness report.")


def public_report(report: dict) -> dict:
    payload = {key: report[key] for key in REPORT_KEYS if key in report}
    _reject_patient_data(payload)
    return payload


def changed_counts(before: dict, after: dict) -> dict:
    return {
        key: {"before": before.get(key), "after": after.get(key)}
        for key in BASELINE_COUNTS
        if before.get(key) != after.get(key)
    }


def write_baseline(path: Path, report: dict, *, overwrite: bool) -> None:
    """Write aggregate counts to a new file. Never opens the database.

    Without overwrite, an existing file is left untouched. With overwrite, the
    replacement is written beside the file and swapped into place.
    """

    payload = public_report(report)
    encoded = json.dumps(payload, indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        raise FileExistsError(path)
    if overwrite and path.exists():
        temporary = path.with_name(f".{path.name}.tmp")
        temporary.write_text(encoded, encoding="utf-8")
        os.replace(temporary, path)
        return
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(encoded)
    except Exception:
        path.unlink(missing_ok=True)
        raise


def _count_if_present(conn: Connection, tables: set[str], table: str, sql: str) -> int | None:
    if table not in tables:
        return None
    return scalar(conn, sql)


def evaluate(engine: Engine, scripts: ScriptDirectory | None = None) -> dict:
    """Read the schema and aggregate counts. Does not commit and does not write rows."""

    scripts = scripts or alembic_scripts()
    report: dict = {"dialect": engine.dialect.name}
    blockers: list[str] = []
    with engine.connect() as conn:
        begin_read_only(conn, engine.dialect.name)
        try:
            inspector = inspect(conn)
            tables = set(inspector.get_table_names())
            if "alembic_version" in tables:
                versions = [
                    str(value) for value in conn.execute(text("SELECT version_num FROM alembic_version")).scalars()
                ]
            else:
                versions = []
            heads = [str(head) for head in scripts.get_heads()]
            migrated = migration_applied(scripts, versions)
            report["alembic_version"] = versions
            report["code_heads"] = heads
            report["import_migration_applied"] = migrated
            if not migrated and PREVIOUS not in versions:
                shown = versions or "no revision"
                blockers.append(f"Database is at {shown}, expected {PREVIOUS} before this migration.")

            if "patients" not in tables:
                columns: set[str] = set()
                indexes: dict = {}
                blockers.append("patients table is missing.")
            else:
                columns = {column["name"] for column in inspector.get_columns("patients")}
                indexes = {index["name"]: index for index in inspector.get_indexes("patients")}

            present = sorted(ADDED_PATIENT_COLUMNS & columns)
            present_tables = sorted(ADDED_TABLES & tables)
            report["migration_columns_present"] = present
            report["migration_tables_present"] = present_tables
            missing: list[str] = []
            if migrated:
                missing.extend(f"column patients.{name}" for name in sorted(ADDED_PATIENT_COLUMNS - columns))
                missing.extend(f"table {name}" for name in sorted(ADDED_TABLES - tables))
                if "uq_patients_primary_phone" not in indexes:
                    missing.append("index uq_patients_primary_phone")
                if missing:
                    blockers.append(
                        "Import migration is recorded but schema objects are missing: " + "; ".join(missing) + "."
                    )
            elif present or present_tables:
                blockers.append("Some columns or tables from this migration already exist: the schema has drifted.")
            report["missing_schema_objects"] = missing

            phone_index = indexes.get("ix_patients_phone_number")
            report["phone_index_unique"] = bool(phone_index and phone_index.get("unique"))
            report["primary_phone_index_present"] = "uq_patients_primary_phone" in indexes
            if not migrated and "patients" in tables and not report["phone_index_unique"]:
                blockers.append("patients.phone_number is not uniquely indexed as the migration expects.")
            if migrated and report["phone_index_unique"]:
                blockers.append(
                    "patients.phone_number is still uniquely indexed; household members cannot share a primary contact's phone."
                )

            if "patients" in tables:
                report["duplicate_phone_groups"] = scalar(
                    conn,
                    "SELECT count(*) FROM (SELECT phone_number FROM patients GROUP BY phone_number HAVING count(*) > 1) d",
                )
                report["phones_not_e164"] = sum(
                    1
                    for phone in conn.execute(text("SELECT phone_number FROM patients")).scalars()
                    if not _is_e164(phone)
                )
            else:
                report["duplicate_phone_groups"] = None
                report["phones_not_e164"] = None
            if not migrated and report["duplicate_phone_groups"]:
                blockers.append("Some phone numbers belong to more than one patient; the migration would fail.")

            counts = {name: _count_if_present(conn, tables, table, sql) for table, name, sql in COUNT_QUERIES}
            if "is_primary_contact" in columns and "source" in columns:
                counts["primary_contacts"] = scalar(conn, "SELECT count(*) FROM patients WHERE is_primary_contact")
                counts["household_contacts"] = scalar(
                    conn, "SELECT count(*) FROM patients WHERE source = 'household_contact'"
                )
                counts["phones_without_contact"] = scalar(
                    conn,
                    "SELECT count(*) FROM (SELECT phone_number FROM patients GROUP BY phone_number "
                    "HAVING sum(CASE WHEN is_primary_contact THEN 1 ELSE 0 END) = 0) d",
                )
            elif migrated:
                counts["primary_contacts"] = None
                counts["household_contacts"] = None
                counts["phones_without_contact"] = None
            elif "patients" in tables:
                # Before the column exists, each distinct phone's patient is that number's contact.
                counts["primary_contacts"] = scalar(conn, "SELECT count(DISTINCT phone_number) FROM patients")
                counts["household_contacts"] = 0
                counts["phones_without_contact"] = scalar(
                    conn,
                    "SELECT count(*) FROM patients WHERE phone_number IS NULL OR trim(phone_number) = ''",
                )
            else:
                counts["primary_contacts"] = None
                counts["household_contacts"] = None
                counts["phones_without_contact"] = None
            report["counts"] = counts
            conn.rollback()
        finally:
            # query_only sticks to a pooled SQLite connection; clear it before the pool reuses it.
            if engine.dialect.name == "sqlite":
                conn.execute(text("PRAGMA query_only = OFF"))

    report["blockers"] = blockers
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only patient-import readiness check.")
    parser.add_argument("--save", help="Write aggregate counts to this new file. Refuses to replace an existing file.")
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace an existing baseline file. Without this, --save leaves an existing file unchanged.",
    )
    parser.add_argument("--compare", help="Compare against counts saved earlier with --save.")
    args = parser.parse_args(argv)

    engine = create_engine(get_settings().database_url)
    try:
        report = evaluate(engine)
    finally:
        engine.dispose()

    if args.compare:
        compare_path = Path(args.compare)
        if not compare_path.is_file():
            print(f"Baseline file not found: {compare_path}", file=sys.stderr)
            return 1
        with compare_path.open(encoding="utf-8") as handle:
            before = json.load(handle)["counts"]
        report["changed_since_baseline"] = changed_counts(before, report["counts"])

    try:
        printable = public_report(report)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(printable, indent=2))

    if args.save:
        try:
            write_baseline(Path(args.save), report, overwrite=args.overwrite)
        except FileExistsError:
            print(
                f"Refusing to overwrite {args.save}. Pass --overwrite to replace an existing baseline.",
                file=sys.stderr,
            )
            return 1
    return 1 if report["blockers"] else 0


if __name__ == "__main__":
    sys.exit(main())
