"""patient age and city

Revision ID: d5e1a7c3b920
Revises: f8c2a91d4e77
Create Date: 2026-10-23 19:30:00.000000

Adds nullable age (years, with the date it was recorded) and city to patients.
Existing rows are not changed; age is never derived into a date of birth.
"""

from alembic import op
import sqlalchemy as sa


revision = "d5e1a7c3b920"
down_revision = "f8c2a91d4e77"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("patients", sa.Column("age", sa.SmallInteger(), nullable=True))
    op.add_column("patients", sa.Column("age_recorded_on", sa.Date(), nullable=True))
    op.add_column("patients", sa.Column("city", sa.String(length=120), nullable=True))
    op.create_check_constraint(
        op.f("ck_patients_age_range"),
        "patients",
        "age IS NULL OR (age >= 0 AND age <= 130)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_patients_age_range"), "patients", type_="check")
    op.drop_column("patients", "city")
    op.drop_column("patients", "age_recorded_on")
    op.drop_column("patients", "age")
