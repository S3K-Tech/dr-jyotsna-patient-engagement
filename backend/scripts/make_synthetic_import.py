"""Write a small synthetic CSV in the clinic export's format for import rehearsals.

Usage: python scripts/make_synthetic_import.py synthetic-patients.csv

Every name and number is invented (numbers use the unallocated +91 90000 range). The file
exercises each import path: new patients, shared numbers, different birth dates, exact
duplicates, missing birth dates, and invalid or non-Indian numbers.
"""

import csv
import sys

HEADER = ["phone1", "givenname", "surname", "birthdate", "gender", "fulladdress", "email", "referredbyname"]


def row(phone, given, surname, birth="NULL", gender="NULL", email="NULL"):
    return [phone, given, surname, birth, gender, "NULL", email, "NULL"]


ROWS = [
    # Single patients on their own numbers.
    row("+91 9000010001", "Synthetic", "Alpha", "1980-01-01 00:00:00", "F"),
    row("+91 9000010002", "Synthetic", "Bravo", "1975-06-15 00:00:00", "M", "bravo@example.test"),
    row("+91 9000010003", "सिंथेटिक", "चार्ली", "1990-12-31 00:00:00", "F"),
    # A household of three on one number: needs an explicit WhatsApp contact.
    row("+91 9000010010", "Synthetic", "Delta", "1970-02-02 00:00:00", "F"),
    row("+91 9000010010", "Synthetic Jr", "Delta", "2001-03-03 00:00:00", "M"),
    row("+91 9000010010", "Synthetic Kid", "Delta", "2012-04-04 00:00:00", "F"),
    # Same name and number, different birth dates: possible separate family members.
    row("+91 9000010020", "Synthetic", "Echo", "1960-05-05 00:00:00", "M"),
    row("+91 9000010020", "Synthetic", "Echo", "1995-05-05 00:00:00", "M"),
    # ...and a third copy with no birth date, which cannot be matched to either.
    row("+91 9000010020", "Synthetic", "Echo", "NULL", "M"),
    # Exact duplicate: skipped.
    row("+91 9000010030", "Synthetic", "Foxtrot", "1985-07-07 00:00:00", "F"),
    row("+91 9000010030", "Synthetic", "Foxtrot", "1985-07-07 00:00:00", "F"),
    # Leading trunk zero after +91: accepted with a warning.
    row("+91 09000010040", "Synthetic", "Golf", "1999-08-08 00:00:00", "M"),
    # Invalid: left out and listed in the error report.
    row("NULL", "Synthetic", "Hotel"),
    row("+91 900001", "Synthetic", "India"),
    row("+1 9000010050", "Synthetic", "Juliet"),
    row("020-24450000", "Synthetic", "Kilo"),
    row("+91 9000010060", "NULL", "NULL"),
]


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else "synthetic-patients.csv"
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(HEADER)
        writer.writerows(ROWS)
    print(f"Wrote {len(ROWS)} synthetic rows to {path}")


if __name__ == "__main__":
    main()
