"""consultation booking steps and one person per phone and name

Revision ID: a9c3e1b74f20
Revises: e7a1c4b92d08
Create Date: 2026-11-06 12:40:00.000000

Adds the WhatsApp booking questions onto conversations, and stops a second
patient row for the same person. A person is the same phone, the same folded
name, and the same birth date. A missing birth date is its own value, so two
undated copies cannot both be stored. A different name, or the same name with
a different birth date, remains a separate record. Existing rows are not merged
or overwritten. If two identical identities already exist, this migration stops.
"""

from alembic import op
import sqlalchemy as sa

from app.services.patient_import.parsing import name_key

revision = "a9c3e1b74f20"
down_revision = "e7a1c4b92d08"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("booking_step", sa.String(length=16), nullable=True))
    op.add_column("conversations", sa.Column("booking_concern", sa.Text(), nullable=True))
    op.add_column("patients", sa.Column("name_key", sa.String(length=255), nullable=True))
    op.add_column("patients", sa.Column("birth_key", sa.String(length=10), nullable=True))

    connection = op.get_bind()
    rows = connection.execute(sa.text("SELECT id, name, date_of_birth FROM patients")).fetchall()
    for row in rows:
        born = row.date_of_birth
        if born is None or born == "":
            birth_key = ""
        elif hasattr(born, "isoformat"):
            birth_key = born.isoformat()[:10]
        else:
            birth_key = str(born)[:10]
        connection.execute(
            sa.text("UPDATE patients SET name_key = :name_key, birth_key = :birth_key WHERE id = :id"),
            {"name_key": name_key(row.name or ""), "birth_key": birth_key, "id": row.id},
        )
    duplicates = connection.execute(
        sa.text(
            "SELECT phone_number, name_key, birth_key, COUNT(*) AS copies FROM patients "
            "GROUP BY phone_number, name_key, birth_key HAVING COUNT(*) > 1"
        )
    ).fetchall()
    if duplicates:
        raise RuntimeError(
            "Cannot enforce one patient identity per phone because duplicate records already exist. "
            "Resolve those records first. This migration does not merge or delete them."
        )

    with op.batch_alter_table("patients") as batch:
        batch.alter_column("name_key", existing_type=sa.String(length=255), nullable=False)
        batch.alter_column("birth_key", existing_type=sa.String(length=10), nullable=False)
        batch.create_unique_constraint("uq_patients_identity", ["phone_number", "name_key", "birth_key"])


def downgrade() -> None:
    with op.batch_alter_table("patients") as batch:
        batch.drop_constraint("uq_patients_identity", type_="unique")
        batch.drop_column("birth_key")
        batch.drop_column("name_key")
    op.drop_column("conversations", "booking_concern")
    op.drop_column("conversations", "booking_step")
