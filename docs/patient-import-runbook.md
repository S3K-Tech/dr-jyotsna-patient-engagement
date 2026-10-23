# Historical patient import runbook

How to rehearse the patient import with synthetic data, then run it once in production. Nothing
here sends WhatsApp messages: the import never calls the WhatsApp API and never records consent.

## What the import does

- Upload (CSV in UTF-8, or `.xlsx`) and the dry run write only to the staging tables
  (`patient_import_batches`, `patient_import_rows`). Patients change only after an admin confirms.
- Invalid rows (missing or malformed phone, non-Indian code, landline, missing name, shifted cells)
  are left out and listed in the downloadable reports. Values are never corrected by guesswork; the
  only phone change is removing a single trunk `0` written after `+91`, which is flagged.
- Ambiguous dates (for example `03/04/1990` with date order "Unclear") are dropped and flagged.
- Rows repeating the same name, phone and date of birth (or no date of birth) are skipped and cannot
  be imported as new.
- Rows with the same name and phone but different dates of birth wait for a decision. The bulk
  "separate patients" decision imports them as separate, flagged patients after a count preview.
  Rows on a number that already belongs to an existing patient, and rows with no date of birth, are
  held for manual review.
- Every new phone number shared by several imported patients needs an explicit WhatsApp contact
  before the import can be committed: either a family member the admin chooses, or a separate
  "Household WhatsApp contact" record that is not any family member. Numbers that already belong to
  an existing patient keep that patient as the contact; existing conversations are not moved.
- Consent columns are refused (`PATIENT_IMPORT_CONSENT_ENABLED=false`, the default). Imported
  patients have no WhatsApp consent, existing consent and opt-outs are untouched, and campaigns
  cannot reach imported patients until consent is recorded.

- Age is stored as whole years (`age`) with the date it was imported (`age_recorded_on`). It is
  never turned into a date of birth; mapping an age column to "Date of birth" is refused. City is
  stored in its own field. Ages that are not whole numbers from 0 to 130 are left blank and flagged.

### Age and city for imports committed before migration `d5e1a7c3b920`

Earlier imports could not store age or city. After `alembic upgrade head`, fill them from the
staged rows (only while "Remove copied file values" has not been used):

1. Dry run, from the repository root with Docker Compose:
   `docker compose exec backend python scripts/backfill_import_demographics.py`
   (or from `backend/` on the host: `.venv/bin/python scripts/backfill_import_demographics.py`)
2. Check the counts, then run the same command with `--apply`. Only blank fields on patients created by that import are
   filled; nothing is created, deleted or overwritten, `updated_at` is kept so "Undo import" still
   works, and consent is untouched. Running it again changes nothing.

## 1. Synthetic rehearsal (local or staging, never production)

1. Create a disposable database whose name contains `test`, for example:
   `createdb -h localhost -O engagement engagement_rehearsal_test`
2. From `backend/`, point the app at it and migrate:
   `export DATABASE_URL=postgresql+psycopg2://<user>:<password>@localhost:5432/engagement_rehearsal_test`
   `.venv/bin/alembic upgrade head`
3. Generate the synthetic file: `.venv/bin/python scripts/make_synthetic_import.py /tmp/synthetic-patients.csv`
4. Start the API and admin frontend against that database, sign in as an admin, open
   Patients → Import patients and upload the synthetic file.
5. Run the dry run with the suggested mapping. Expect 17 rows: 8 new, 5 invalid, 1 duplicate,
   3 awaiting a decision, 1 shared number needing a contact.
6. Download the three reports and check them.
7. Preview the different-birth-date decision (2 rows, 1 held for missing birth date) and apply it.
8. Note that "Import patients" stays disabled until shared numbers have a contact. Choose a member
   for one number or preview and create household contacts for all remaining numbers.
9. Confirm with `IMPORT`. Expect 10 created and 7 left out; 2 household contacts; 2 flagged patients.
10. Open a flagged patient and a household contact to see the notices. Optionally run "Undo import"
    (type `UNDO`) and check everything created is removed.
11. Drop the database: `dropdb -h localhost engagement_rehearsal_test`.

The automated suite can also run against Postgres:
`TEST_DATABASE_URL=postgresql+psycopg2://...:5432/engagement_pytest_test .venv/bin/python -m pytest -q`
(the fixture drops all tables, so the database name must contain `test`).

## 2. Before deploying to production

1. **Back up.** Take a Railway Postgres backup (or `pg_dump --format=custom --no-owner
   "$PRODUCTION_DATABASE_URL" > pre-import.dump` from a trusted machine). Confirm the backup
   restores into a disposable database: `pg_restore --no-owner -d <scratch_test_db> pre-import.dump`.
   Store the dump encrypted; it contains patient data.
2. **Check the schema read-only, before migrating.** From `backend/`, with `DATABASE_URL`
   set to the database you are checking (a restored disposable copy, or production with a
   read-only role). `PYTHONPATH` is not required:
   `.venv/bin/python scripts/check_import_readiness.py --save baseline.json`
   The same launch inside the backend container is:
   `docker compose exec backend python scripts/check_import_readiness.py --save baseline.json`
   That uses the container's `DATABASE_URL`. Pass `-e DATABASE_URL=...` only for a database
   you mean to read. `--save` writes aggregate counts to a new file, does not write to the
   database, and refuses to replace an existing `baseline.json` unless `--overwrite` is given.

   Before the import migration it must report `"alembic_version": ["a1b2c3d4e5f6"]`,
   `"import_migration_applied": false`, `"phone_index_unique": true`, `"duplicate_phone_groups": 0`,
   `"phones_without_contact": 0`, `primary_contacts` equal to the patient count, no migration
   columns or tables, and `"blockers": []`. Note `phones_not_e164`; non-E.164 numbers on
   existing patients will not match imported numbers.
3. **Rehearse on a restored copy.** Restore the backup into a disposable database whose name
   contains `test`. From `backend/`, before migrating that copy:
   `export DATABASE_URL=postgresql+psycopg2://<user>:<password>@localhost:5432/engagement_rehearsal_test`
   `.venv/bin/python scripts/check_import_readiness.py --save baseline.json`
   Then migrate and compare:
   `.venv/bin/alembic upgrade head`
   `.venv/bin/python scripts/check_import_readiness.py --compare baseline.json`
   Head is `d5e1a7c3b920`, after `e2d7b4c9a610`. The checker treats that revision and any later
   descendant, including `f8c2a91d4e77`, as migrated. Expect `"import_migration_applied": true`,
   `"changed_since_baseline": {}`, `phones_without_contact` 0, `duplicate_phone_groups` 0, and
   `primary_contacts` equal to the patient count. Downgrade and upgrade once to confirm the
   round trip. Do not point these commands at Railway production.

## 3. Production migration (after review and approval)

1. Deploy the code with `PATIENT_IMPORT_CONSENT_ENABLED` unset (false).
2. `alembic upgrade head`.
3. From `backend/`: `.venv/bin/python scripts/check_import_readiness.py --compare baseline.json`
   (or `docker compose exec backend python scripts/check_import_readiness.py --compare baseline.json`
   against that same database). No baseline counts changed, `"import_migration_applied": true`
   at `d5e1a7c3b920` or any later descendant, every existing patient is a primary contact,
   `phones_without_contact` is 0.
4. Spot-check: an existing conversation still opens, an opted-out patient still shows as opted out,
   an upcoming reminder is still scheduled, campaign audience counts are unchanged.

Rolling back the migration: `alembic downgrade a1b2c3d4e5f6` refuses while any phone number is shared
or while import batches or consent history exist. Roll back imports in the app first; deleting import
history requires the explicit `-x allow_import_data_loss=true` flag after a backup.

## 4. Production import

1. Patients → Import patients. Upload the export (the original file is only read, never changed).
2. Keep the suggested mapping (address is not mapped by default). Date order: "Unclear".
3. Run the dry run. Compare the counts with the last approved dry run of the same file.
4. Download all three reports and review them with the clinic.
5. Apply the different-birth-date decision only after reading its preview; resolve held rows one by one.
6. Choose WhatsApp contacts for shared numbers (individually, or household contacts in bulk after preview).
7. Tick the review box, type `IMPORT`, and start. Watch progress; a failure stops cleanly and
   "Resume import" continues without repeating rows.
8. From `backend/`: `.venv/bin/python scripts/check_import_readiness.py --compare baseline.json`.
   Patients rise by the created count plus household contacts; consent, conversations, messages,
   campaigns and reminders are unchanged.
9. Once the result is checked, click "Remove copied file values". Rows imported as separate,
   flagged patients keep their source values for review.
10. If something is wrong, "Undo import" removes what the import created unless it has since been
    used (appointments, messages, campaigns, preferences, consent changes or edits).
