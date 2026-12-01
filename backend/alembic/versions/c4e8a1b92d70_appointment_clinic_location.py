"""appointment clinic location

Revision ID: c4e8a1b92d70
Revises: b3d9f1c82a44
Create Date: 2026-12-01 10:45:00.000000

Adds an optional clinic site on appointments. Existing rows stay blank and are
read as New Clinic. No appointment times or notes are rewritten.
"""

import sqlalchemy as sa
from alembic import op

revision = "c4e8a1b92d70"
down_revision = "b3d9f1c82a44"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "appointments",
        sa.Column("clinic_location", sa.String(length=32), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("appointments", "clinic_location")
