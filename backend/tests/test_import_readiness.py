"""Readiness checker against disposable SQLite databases and the real Alembic graph.

These tests never open the compose `engagement` database or a Railway URL. Revisions up
through a1b2c3d4e5f6 are built with Alembic. e2d7b4c9a610 adds a foreign key, which SQLite
cannot alter in place, so that revision and its descendants are schema fixtures stamped
with the real revision ids. The graph checks read the Alembic scripts and do not connect
to a database.
"""

import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

BACKEND = Path(__file__).resolve().parents[1]
INITIAL = "8ea4619fa379"
PREVIOUS = "a1b2c3d4e5f6"
IMPORT_MIGRATION = "e2d7b4c9a610"
FAQ_REVISION = "f8c2a91d4e77"
AGE_REVISION = "d5e1a7c3b920"
FAQ_SECTIONS = "c8f4a2e91b06"
CONSULTATION_REVISION = "b4e8c1d90a27"
AVAILABILITY_REVISION = "e7a1c4b92d08"
BOOKING_REVISION = "a9c3e1b74f20"
# Revisions Alembic can apply on SQLite, through the revision before the import migration.
# Later revisions are stamped from schema fixtures because SQLite cannot rebuild their foreign keys.
REAL_MIGRATIONS = [
    INITIAL,
    "b7c1e4a92f10",
    "c4d2f8a1e903",
    "f3a9c2e81b70",
    PREVIOUS,
]
# Descendants whose patient/import schema the readiness checker reads. Revisions after
# this point are still shipped and still count as migrated; they do not change that schema.
SCHEMA_DESCENDANTS = [
    IMPORT_MIGRATION,
    FAQ_REVISION,
    AGE_REVISION,
    FAQ_SECTIONS,
    CONSULTATION_REVISION,
    AVAILABILITY_REVISION,
    BOOKING_REVISION,
]
PHONE_A = "+919000000001"
PHONE_B = "+919000000002"
PHONE_C = "+919000000003"


def load_checker():
    path = BACKEND / "scripts" / "check_import_readiness.py"
    spec = importlib.util.spec_from_file_location("check_import_readiness", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


checker = load_checker()


def revision_chain() -> list[str]:
    """Base-to-head order of the single shipped Alembic branch."""
    scripts = checker.alembic_scripts()
    heads = list(scripts.get_heads())
    if len(heads) != 1:
        raise RuntimeError(f"Expected one Alembic head, found {heads}.")
    ordered = [item.revision for item in scripts.iterate_revisions(heads[0], "base")]
    ordered.reverse()
    if ordered[-1] != heads[0]:
        raise RuntimeError(f"Revision walk ended at {ordered[-1]}, not head {heads[0]}.")
    return ordered


CHAIN = revision_chain()
HEAD = CHAIN[-1]
if CHAIN[: len(REAL_MIGRATIONS)] != REAL_MIGRATIONS:
    raise RuntimeError("Shipped revisions before the import migration do not match the Alembic chain.")
if CHAIN[len(REAL_MIGRATIONS) : len(REAL_MIGRATIONS) + len(SCHEMA_DESCENDANTS)] != SCHEMA_DESCENDANTS:
    raise RuntimeError("Import-schema revisions are not the next Alembic revisions after the pre-import chain.")
DESCENDANTS = CHAIN[len(REAL_MIGRATIONS) :]
REVISIONS = CHAIN
if HEAD == IMPORT_MIGRATION:
    raise RuntimeError("The current Alembic head must stay distinct from the import revision.")
if "c5d8a1e64b32" not in DESCENDANTS or "d7b2e4f81c09" not in DESCENDANTS:
    raise RuntimeError("Lifecycle and feedback revisions must be classified as import descendants.")


def disposable_url(path: Path) -> str:
    resolved = path.resolve()
    if "railway" in str(resolved).lower() or "rlwy.net" in str(resolved).lower():
        raise RuntimeError("Refusing to use a Railway path in a readiness test.")
    url = f"sqlite+pysqlite:///{resolved}"
    if not url.startswith("sqlite+pysqlite:///"):
        raise RuntimeError("Readiness tests only open disposable SQLite files.")
    return url


def upgrade(path: Path, revision: str) -> None:
    url = disposable_url(path)
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env["DATABASE_URL"] = url
    env["ENVIRONMENT"] = "local"
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", revision],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    version = sqlite3.connect(path).execute("SELECT version_num FROM alembic_version").fetchone()[0]
    assert version == revision


def apply_script(path: Path, sql: str, revision: str) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.executescript(sql)
        connection.execute("UPDATE alembic_version SET version_num = ?", (revision,))
        connection.commit()
    finally:
        connection.close()


IMPORT_SCHEMA = """
ALTER TABLE patients ADD COLUMN is_primary_contact BOOLEAN NOT NULL DEFAULT 1;
ALTER TABLE patients ADD COLUMN date_of_birth DATE;
ALTER TABLE patients ADD COLUMN gender VARCHAR(16);
ALTER TABLE patients ADD COLUMN address TEXT;
ALTER TABLE patients ADD COLUMN source VARCHAR(32);
ALTER TABLE patients ADD COLUMN review_reason VARCHAR(64);
ALTER TABLE patients ADD COLUMN import_batch_id VARCHAR(36);
DROP INDEX ix_patients_phone_number;
CREATE INDEX ix_patients_phone_number ON patients (phone_number);
CREATE UNIQUE INDEX uq_patients_primary_phone ON patients (phone_number) WHERE is_primary_contact = 1;
CREATE TABLE patient_import_batches (id VARCHAR(36) NOT NULL PRIMARY KEY);
CREATE TABLE patient_import_rows (id VARCHAR(36) NOT NULL PRIMARY KEY);
CREATE TABLE patient_consent_events (id VARCHAR(36) NOT NULL PRIMARY KEY);
"""

FAQ_SCHEMA = """
CREATE TABLE faq_reply_logs (
    id VARCHAR(36) NOT NULL PRIMARY KEY,
    conversation_id VARCHAR(36) NOT NULL,
    match_kind VARCHAR(32) NOT NULL,
    answer_sent BOOLEAN NOT NULL,
    created_at DATETIME NOT NULL
);
"""

AGE_SCHEMA = """
ALTER TABLE patients ADD COLUMN age SMALLINT;
ALTER TABLE patients ADD COLUMN age_recorded_on DATE;
ALTER TABLE patients ADD COLUMN city VARCHAR(120);
"""

FAQ_SECTIONS_SCHEMA = """
ALTER TABLE faqs ADD COLUMN summary TEXT NOT NULL DEFAULT '';
ALTER TABLE faqs ADD COLUMN read_more TEXT NOT NULL DEFAULT '';
ALTER TABLE faqs ADD COLUMN verification_required BOOLEAN NOT NULL DEFAULT 0;
ALTER TABLE faqs ADD COLUMN verification_resolved BOOLEAN NOT NULL DEFAULT 0;
"""

CONSULTATION_SCHEMA = """
CREATE TABLE consultation_requests (
    id VARCHAR(36) NOT NULL PRIMARY KEY,
    patient_id VARCHAR(36),
    name VARCHAR(255) NOT NULL,
    phone_number VARCHAR(20) NOT NULL,
    concern TEXT NOT NULL,
    source VARCHAR(32) NOT NULL,
    status VARCHAR(32) NOT NULL,
    notes TEXT NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
);
"""

AVAILABILITY_SCHEMA = """
CREATE TABLE appointment_type_settings (
    appointment_type VARCHAR(64) NOT NULL PRIMARY KEY,
    duration_minutes INTEGER NOT NULL,
    buffer_before_minutes INTEGER NOT NULL,
    buffer_after_minutes INTEGER NOT NULL
);
CREATE TABLE schedule_blocks (
    id VARCHAR(36) NOT NULL PRIMARY KEY,
    kind VARCHAR(32) NOT NULL,
    start_time DATETIME NOT NULL,
    end_time DATETIME NOT NULL,
    reason TEXT NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
);
CREATE TABLE schedule_guard (
    id INTEGER NOT NULL PRIMARY KEY,
    token INTEGER NOT NULL
);
"""

IDENTITY_SCHEMA = """
ALTER TABLE conversations ADD COLUMN booking_step VARCHAR(16);
ALTER TABLE conversations ADD COLUMN booking_concern TEXT;
ALTER TABLE patients ADD COLUMN name_key VARCHAR(255) NOT NULL DEFAULT '';
ALTER TABLE patients ADD COLUMN birth_key VARCHAR(10) NOT NULL DEFAULT '';
CREATE UNIQUE INDEX uq_patients_identity ON patients (phone_number, name_key, birth_key);
"""

# Only revisions that change the schema this checker reads. Later shipped revisions
# are stamped onto this schema so the current head is still recognized as migrated.
SCHEMA_STEPS = {
    IMPORT_MIGRATION: IMPORT_SCHEMA,
    FAQ_REVISION: FAQ_SCHEMA,
    AGE_REVISION: AGE_SCHEMA,
    FAQ_SECTIONS: FAQ_SECTIONS_SCHEMA,
    CONSULTATION_REVISION: CONSULTATION_SCHEMA,
    AVAILABILITY_REVISION: AVAILABILITY_SCHEMA,
    BOOKING_REVISION: IDENTITY_SCHEMA,
}


def build_revision_databases(directory: Path) -> dict[str, Path]:
    paths: dict[str, Path] = {}
    previous: Path | None = None
    for revision in REAL_MIGRATIONS:
        path = directory / f"{revision}.db"
        if previous is not None:
            shutil.copy(previous, path)
        upgrade(path, revision)
        previous = path
        paths[revision] = path

    previous = paths[PREVIOUS]
    for revision in DESCENDANTS:
        path = directory / f"{revision}.db"
        shutil.copy(previous, path)
        apply_script(path, SCHEMA_STEPS.get(revision, ""), revision)
        paths[revision] = path
        previous = path
    return paths


@pytest.fixture(scope="module")
def revision_databases(tmp_path_factory) -> dict[str, Path]:
    return build_revision_databases(tmp_path_factory.mktemp("readiness-revisions"))


def engine_for(path: Path):
    return create_engine(disposable_url(path))


def copy_database(source: Path, directory: Path, name: str) -> Path:
    destination = directory / name
    shutil.copy(source, destination)
    return destination


def row_counts(path: Path) -> dict[str, int]:
    connection = sqlite3.connect(path)
    try:
        tables = [
            name
            for (name,) in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        return {table: connection.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0] for table in tables}
    finally:
        connection.close()


def seed_before_import(conn) -> None:
    conn.execute(
        text(
            """
            INSERT INTO patients (id, name, phone_number, status, created_at, updated_at)
            VALUES
            ('p1', 'Synthetic One', :phone_a, 'active', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
            ('p2', 'Synthetic Two', :phone_b, 'inactive', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """
        ),
        {"phone_a": PHONE_A, "phone_b": PHONE_B},
    )


def seed_after_import(conn) -> None:
    columns = {row[1] for row in conn.execute(text("PRAGMA table_info(patients)")).fetchall()}
    identity = ""
    if "name_key" in columns:
        identity = ", name_key, birth_key"
        values = """
            ('p1', 'Synthetic One', :phone_a, 'active', 1, NULL, 'synthetic one', '', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
            ('p2', 'Synthetic Household', :phone_a, 'active', 0, 'household_contact', 'synthetic household', '', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
            ('p3', 'Synthetic Unassigned', :phone_c, 'active', 0, 'household_contact', 'synthetic unassigned', '', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """
    else:
        values = """
            ('p1', 'Synthetic One', :phone_a, 'active', 1, NULL, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
            ('p2', 'Synthetic Household', :phone_a, 'active', 0, 'household_contact', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
            ('p3', 'Synthetic Unassigned', :phone_c, 'active', 0, 'household_contact', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """
    conn.execute(
        text(
            f"""
            INSERT INTO patients (
                id, name, phone_number, status, is_primary_contact, source{identity}, created_at, updated_at
            )
            VALUES
            {values}
            """
        ),
        {"phone_a": PHONE_A, "phone_c": PHONE_C},
    )


@pytest.mark.parametrize("revision", REVISIONS)
def test_revision_graph_follows_descendants_not_exact_equality(revision):
    scripts = checker.alembic_scripts()
    applied = checker.revision_includes(scripts, revision, checker.IMPORT_MIGRATION)
    assert applied is (revision in DESCENDANTS)


def test_every_shipped_revision_is_classified():
    scripts = checker.alembic_scripts()
    found = {revision.revision for revision in scripts.walk_revisions()}
    assert found == set(REVISIONS)
    assert len(REVISIONS) == len(found)
    assert REVISIONS[-1] == HEAD
    for revision in REVISIONS:
        migrated = checker.revision_includes(scripts, revision, checker.IMPORT_MIGRATION)
        assert migrated is (revision in DESCENDANTS)
    assert checker.revision_includes(scripts, "c5d8a1e64b32", checker.IMPORT_MIGRATION)
    assert checker.revision_includes(scripts, "d7b2e4f81c09", checker.IMPORT_MIGRATION)


def test_head_counts_as_migrated_without_equaling_the_import_revision():
    scripts = checker.alembic_scripts()
    heads = list(scripts.get_heads())
    assert heads == [HEAD]
    assert len(heads) == 1
    assert HEAD != checker.IMPORT_MIGRATION
    assert HEAD in DESCENDANTS
    assert checker.migration_applied(scripts, heads)
    assert checker.migration_applied(scripts, [HEAD])
    assert checker.migration_applied(scripts, [FAQ_REVISION])
    assert checker.migration_applied(scripts, ["c5d8a1e64b32"])
    assert checker.migration_applied(scripts, ["d7b2e4f81c09"])
    assert not checker.migration_applied(scripts, [INITIAL])
    assert not checker.migration_applied(scripts, [PREVIOUS])
    assert not checker.migration_applied(scripts, [])
    assert not checker.migration_applied(scripts, ["not-a-revision"])
    assert not checker.revision_includes(scripts, "not-a-revision", checker.IMPORT_MIGRATION)
    assert not checker.revision_includes(scripts, "", checker.IMPORT_MIGRATION)


def test_future_descendant_counts_as_migrated(tmp_path):
    alembic_dir = tmp_path / "alembic"
    shutil.copytree(BACKEND / "alembic", alembic_dir, ignore=shutil.ignore_patterns("__pycache__"))
    future = "aa11bb22cc33"
    (alembic_dir / "versions" / f"{future}_future.py").write_text(
        f'revision = "{future}"\n'
        f'down_revision = "{HEAD}"\n'
        "def upgrade():\n"
        "    pass\n"
        "def downgrade():\n"
        "    pass\n",
        encoding="utf-8",
    )
    config = Config()
    config.set_main_option("script_location", str(alembic_dir))
    scripts = ScriptDirectory.from_config(config)
    assert future not in {IMPORT_MIGRATION, FAQ_REVISION, HEAD}
    assert checker.revision_includes(scripts, future, IMPORT_MIGRATION)
    assert checker.migration_applied(scripts, [future])


@pytest.mark.parametrize("revision", REVISIONS)
def test_report_at_each_revision(revision, revision_databases, tmp_path):
    database = copy_database(revision_databases[revision], tmp_path, f"{revision}.db")
    engine = engine_for(database)
    migrated = revision in DESCENDANTS
    with engine.begin() as conn:
        if migrated:
            seed_after_import(conn)
        else:
            seed_before_import(conn)
    before = row_counts(database)
    report = checker.evaluate(engine)
    engine.dispose()

    assert row_counts(database) == before
    assert report["dialect"] == "sqlite"
    assert report["alembic_version"] == [revision]
    assert report["import_migration_applied"] is migrated
    assert report["duplicate_phone_groups"] == (1 if migrated else 0)
    assert report["counts"]["primary_contacts"] == (1 if migrated else 2)
    assert report["counts"]["phones_without_contact"] == (1 if migrated else 0)
    assert PHONE_A not in json.dumps(checker.public_report(report))
    assert "Synthetic" not in json.dumps(report)

    if migrated:
        assert report["blockers"] == []
        assert report["counts"]["patients"] == 3
        assert report["counts"]["household_contacts"] == 2
        assert report["phone_index_unique"] is False
        assert report["primary_phone_index_present"] is True
        assert report["missing_schema_objects"] == []
        assert set(report["migration_tables_present"]) == {
            "patient_import_batches",
            "patient_import_rows",
            "patient_consent_events",
        }
        assert all("expected" not in blocker for blocker in report["blockers"])
        assert all("drifted" not in blocker for blocker in report["blockers"])
        assert all("more than one patient" not in blocker for blocker in report["blockers"])
    else:
        assert report["counts"]["patients"] == 2
        assert report["counts"]["patients_inactive"] == 1
        assert report["counts"]["household_contacts"] == 0
        assert report["phone_index_unique"] is True
        assert report["migration_columns_present"] == []
        assert report["migration_tables_present"] == []
        assert report["primary_phone_index_present"] is False
        if revision == PREVIOUS:
            assert report["blockers"] == []
            assert report["counts"]["appointments"] == 0
            assert report["counts"]["reminders_scheduled"] == 0
        else:
            assert any(PREVIOUS in blocker and "expected" in blocker for blocker in report["blockers"])
            assert all("drifted" not in blocker for blocker in report["blockers"])
            assert all("more than one patient" not in blocker for blocker in report["blockers"])
    if revision == INITIAL:
        assert report["counts"]["appointments"] is None
        assert report["counts"]["reminders_scheduled"] is None
        assert report["counts"]["reminders_sent"] is None


def test_missing_schema_objects_at_a_descendant_revision(revision_databases, tmp_path):
    database = copy_database(revision_databases[HEAD], tmp_path, "missing.db")
    connection = sqlite3.connect(database)
    connection.execute("DROP TABLE patient_import_rows")
    connection.execute("DROP INDEX uq_patients_primary_phone")
    connection.commit()
    connection.close()

    engine = engine_for(database)
    report = checker.evaluate(engine)
    engine.dispose()

    assert report["import_migration_applied"] is True
    assert report["alembic_version"] == [HEAD]
    assert "table patient_import_rows" in report["missing_schema_objects"]
    assert "index uq_patients_primary_phone" in report["missing_schema_objects"]
    assert any("schema objects are missing" in blocker for blocker in report["blockers"])
    assert report["counts"]["primary_contacts"] == 0
    assert report["counts"]["phones_without_contact"] == 0
    assert report["duplicate_phone_groups"] == 0


def test_descendant_stamp_without_import_columns_does_not_query_them(revision_databases, tmp_path):
    database = copy_database(revision_databases[PREVIOUS], tmp_path, "stamped-too-early.db")
    connection = sqlite3.connect(database)
    connection.execute("UPDATE alembic_version SET version_num = ?", (FAQ_REVISION,))
    connection.commit()
    connection.close()

    engine = engine_for(database)
    report = checker.evaluate(engine)
    engine.dispose()

    assert report["import_migration_applied"] is True
    assert report["counts"]["primary_contacts"] is None
    assert report["counts"]["phones_without_contact"] is None
    assert "column patients.is_primary_contact" in report["missing_schema_objects"]
    assert "table patient_import_batches" in report["missing_schema_objects"]
    assert any("schema objects are missing" in blocker for blocker in report["blockers"])
    assert all("expected" not in blocker for blocker in report["blockers"])


def test_pre_migration_drift_and_duplicate_phones_are_blockers(revision_databases, tmp_path):
    drifted = copy_database(revision_databases[PREVIOUS], tmp_path, "drift.db")
    connection = sqlite3.connect(drifted)
    connection.execute("ALTER TABLE patients ADD COLUMN date_of_birth DATE")
    connection.commit()
    connection.close()
    drift_report = checker.evaluate(engine_for(drifted))
    assert drift_report["import_migration_applied"] is False
    assert any("drifted" in blocker for blocker in drift_report["blockers"])

    duplicated = copy_database(revision_databases[PREVIOUS], tmp_path, "duplicates.db")
    connection = sqlite3.connect(duplicated)
    connection.execute("DROP INDEX ix_patients_phone_number")
    connection.execute("CREATE INDEX ix_patients_phone_number ON patients (phone_number)")
    connection.execute(
        """
        INSERT INTO patients (id, name, phone_number, status, created_at, updated_at)
        VALUES
        ('d1', 'Synthetic One', ?, 'active', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
        ('d2', 'Synthetic Two', ?, 'active', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """,
        (PHONE_A, PHONE_A),
    )
    connection.commit()
    connection.close()
    before = row_counts(duplicated)
    duplicate_report = checker.evaluate(engine_for(duplicated))
    assert row_counts(duplicated) == before
    assert duplicate_report["duplicate_phone_groups"] == 1
    assert duplicate_report["phone_index_unique"] is False
    assert any("more than one patient" in blocker for blocker in duplicate_report["blockers"])
    assert any("not uniquely indexed" in blocker for blocker in duplicate_report["blockers"])


def test_read_only_connection_rejects_writes(revision_databases, tmp_path):
    database = copy_database(revision_databases[PREVIOUS], tmp_path, "readonly.db")
    engine = engine_for(database)
    with engine.connect() as conn:
        checker.begin_read_only(conn, engine.dialect.name)
        with pytest.raises(Exception):
            conn.execute(
                text(
                    """
                    INSERT INTO patients (id, name, phone_number, status, created_at, updated_at)
                    VALUES ('x', 'Synthetic', :phone, 'active', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                    """
                ),
                {"phone": "+919000000009"},
            )
        conn.rollback()
    engine.dispose()
    assert row_counts(database)["patients"] == 0


def test_save_is_read_only_and_refuses_to_overwrite(revision_databases, tmp_path):
    database = copy_database(revision_databases[HEAD], tmp_path, "save.db")
    engine = engine_for(database)
    with engine.begin() as conn:
        seed_after_import(conn)
    before = row_counts(database)
    report = checker.evaluate(engine)
    engine.dispose()
    assert row_counts(database) == before

    baseline = tmp_path / "baseline.json"
    checker.write_baseline(baseline, report, overwrite=False)
    original = baseline.read_text(encoding="utf-8")
    saved = json.loads(original)
    assert saved["counts"]["primary_contacts"] == 1
    assert saved["counts"]["phones_without_contact"] == 1
    assert saved["duplicate_phone_groups"] == 1
    assert PHONE_A not in original
    assert "Synthetic" not in original
    assert row_counts(database) == before

    with pytest.raises(FileExistsError):
        checker.write_baseline(baseline, report, overwrite=False)
    assert baseline.read_text(encoding="utf-8") == original

    report["counts"]["patients"] = 99
    checker.write_baseline(baseline, report, overwrite=True)
    assert json.loads(baseline.read_text(encoding="utf-8"))["counts"]["patients"] == 99
    assert row_counts(database) == before


def test_baseline_refuses_patient_phone_numbers():
    with pytest.raises(RuntimeError, match="phone number"):
        checker.public_report({"blockers": [PHONE_A], "counts": {"patients": 1}})
    published = checker.public_report({"counts": {"patients": 1}, "leak": PHONE_A})
    assert "leak" not in published
    assert PHONE_A not in json.dumps(published)


def test_compare_detects_count_changes_without_writing(revision_databases, tmp_path):
    database = copy_database(revision_databases[PREVIOUS], tmp_path, "compare.db")
    engine = engine_for(database)
    with engine.begin() as conn:
        seed_before_import(conn)
    first = checker.evaluate(engine)
    baseline = tmp_path / "baseline.json"
    checker.write_baseline(baseline, first, overwrite=False)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO patients (id, name, phone_number, status, created_at, updated_at)
                VALUES ('p3', 'Synthetic Three', :phone, 'active', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                """
            ),
            {"phone": PHONE_C},
        )
    before = row_counts(database)
    second = checker.evaluate(engine)
    engine.dispose()
    assert row_counts(database) == before
    changed = checker.changed_counts(json.loads(baseline.read_text(encoding="utf-8"))["counts"], second["counts"])
    assert changed["patients"] == {"before": 2, "after": 3}
    assert "conversations" not in changed


def test_docker_invocation_without_pythonpath(revision_databases, tmp_path):
    """Reproduce `docker compose exec backend python scripts/check_import_readiness.py`.

    The container's working directory is the backend root and PYTHONPATH is unset, so
    Python puts scripts/ on sys.path instead of the directory that contains the app package.
    """

    database = copy_database(revision_databases[HEAD], tmp_path, "docker.db")
    engine = engine_for(database)
    with engine.begin() as conn:
        seed_after_import(conn)
    engine.dispose()
    before = row_counts(database)
    baseline = tmp_path / "baseline.json"
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env["DATABASE_URL"] = disposable_url(database)
    env["ENVIRONMENT"] = "local"

    result = subprocess.run(
        [sys.executable, "scripts/check_import_readiness.py", "--save", str(baseline)],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "No module named 'app'" not in result.stderr
    assert "No module named 'app'" not in result.stdout
    printed = json.loads(result.stdout)
    assert printed["dialect"] == "sqlite"
    assert printed["alembic_version"] == [HEAD]
    assert printed["import_migration_applied"] is True
    assert printed["counts"]["primary_contacts"] == 1
    assert printed["counts"]["phones_without_contact"] == 1
    assert printed["duplicate_phone_groups"] == 1
    assert printed["blockers"] == []
    assert PHONE_A not in result.stdout
    assert "Synthetic" not in result.stdout
    assert row_counts(database) == before

    original = baseline.read_text(encoding="utf-8")
    refused = subprocess.run(
        [sys.executable, "scripts/check_import_readiness.py", "--save", str(baseline)],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert refused.returncode == 1
    assert "Refusing to overwrite" in refused.stderr
    assert baseline.read_text(encoding="utf-8") == original
    assert row_counts(database) == before

    replaced = subprocess.run(
        [sys.executable, "scripts/check_import_readiness.py", "--save", str(baseline), "--overwrite"],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert replaced.returncode == 0, replaced.stderr
    assert json.loads(baseline.read_text(encoding="utf-8"))["import_migration_applied"] is True
    assert row_counts(database) == before
