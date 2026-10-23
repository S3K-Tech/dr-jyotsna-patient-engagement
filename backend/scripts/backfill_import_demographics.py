"""Fill blank patient age and city from the staged rows of committed imports.

Usage, after `alembic upgrade head`. Without --apply this is a dry run and changes nothing.
    From the repository root, in Docker Compose:
        docker compose exec backend python scripts/backfill_import_demographics.py
        docker compose exec backend python scripts/backfill_import_demographics.py --apply
    From backend/ on the host:
        DATABASE_URL=... .venv/bin/python scripts/backfill_import_demographics.py [--apply]

Prints aggregate counts only. Never creates, deletes or re-imports patients, never overwrites a
value that is already set, and never changes consent. Refuses to write to a production
environment unless --production-backup-taken is also given.
"""

import argparse
import json
import sys
from pathlib import Path

# Run as a file, Python puts scripts/ on the path rather than backend/, so `app` would not import.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.services.patient_import.backfill import backfill_age_and_city  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fill blank patient age and city from staged import rows. Dry run unless --apply is given."
    )
    parser.add_argument("--apply", action="store_true", help="Write the values. Without this nothing is changed.")
    parser.add_argument(
        "--production-backup-taken",
        action="store_true",
        help="Required with --apply when ENVIRONMENT=production.",
    )
    args = parser.parse_args()

    settings = get_settings()
    if args.apply and settings.environment.lower() == "production" and not args.production_backup_taken:
        print("Refusing to write in production without --production-backup-taken.", file=sys.stderr)
        return 1
    with SessionLocal() as db:
        report = backfill_age_and_city(db, apply=args.apply)
    print(json.dumps({"applied": args.apply, **report.as_dict()}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
